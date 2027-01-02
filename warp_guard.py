"""Bound Nodal's WARP SOCKS streams. No generic forwarder, direct path or payload logs."""
import asyncio
from collections import deque
from concurrent.futures import Future, TimeoutError as FutureTimeout
import math
import secrets
import socket
import threading
import time

import warp

_QUEUE_SECONDS = 4
_MAX_WAITING = 128  # Bound pending sockets independently of the active stream ceiling.
_HALF_CLOSE_IDLE = 120
_GROW_INTERVAL = .25
_HANDSHAKE = 6
_CHUNK = 65536
_FAILURE = b'\x05\x01\x00\x01' + bytes(6)


async def _address(reader):
    kind = await reader.readexactly(1)
    if kind == b'\x03':
        length = await reader.readexactly(1)
        if not length[0]:
            raise ValueError
        kind += length
        size = length[0]
    elif kind in (b'\x01', b'\x04'):
        size = 4 if kind == b'\x01' else 16
    else:
        raise ValueError
    return kind + await reader.readexactly(size + 2)


async def _copy(reader, writer, progress):
    while data := await reader.read(_CHUNK):
        writer.write(data)
        await writer.drain()
        progress[0] = time.monotonic()
    writer.write_eof()


async def _relay(local, remote):
    a, b = local
    c, d = remote
    progress = [time.monotonic()]
    pumps = [asyncio.create_task(_copy(a,d,progress)), asyncio.create_task(_copy(c,b,progress))]
    try:
        done, pending = await asyncio.wait(pumps,return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
        # Preserve TCP half-close semantics, but don't strand a slot forever.
        progress[0] = time.monotonic()
        while pending:
            remaining = progress[0] + _HALF_CLOSE_IDLE - time.monotonic()
            if remaining <= 0:
                break
            done, pending = await asyncio.wait(pending,timeout=remaining)
            for task in done:
                task.result()
    finally:
        for task in pumps:
            task.cancel()
        await asyncio.gather(*pumps,return_exceptions=True)


class WarpGuard:
    """One event loop per active WARP outbound. All mutable counters belong to it."""
    def __init__(self, settings, reserved=()):
        self.settings = settings.copy()
        self.limit = self.effective = settings['limit']
        self.recovery = settings['recovery']
        self.burst = settings.get('burstLimit',48 if self.limit==32 else self.limit)
        self.active = self.peak = self.rejected = self.retries = self.rescued = 0
        self.waiters = deque()
        self.recent = deque()
        self.ceiling = self.burst
        self.cooldown = self.shrink_at = self.grow_at = 0
        self.opening = 0
        self.disconnects = self.recoveries = self.failures = 0
        self.state = 'checking'
        self.reason = ''
        self.checked = self.latency = None
        self.retry = self.next_check = 0
        self.interrupted = []
        self._auth = secrets.token_hex(24)
        self._ready = threading.Event()
        self._reserved = set(reserved) | {warp.PORT}
        self._thread = threading.Thread(target=self._run, name='nodal-warp', daemon=True)
        self._publish()
        self._thread.start()
        self._ready.wait()
        if not hasattr(self,'port'):
            raise OSError('Cannot start the local WARP stream guard.')

    def _run(self):
        try:
            asyncio.run(self._serve())
        except OSError:
            self.state = 'offline'
            self.reason = 'Local stream guard failed'
            self._publish()
        finally:
            self._ready.set()

    async def _serve(self):
        self.loop = asyncio.get_running_loop()
        self.stop = asyncio.Event()
        self.wake = asyncio.Event()
        self.clients = set()
        for _ in range(16):
            srv = await asyncio.start_server(self._handle,warp.HOST,0,family=socket.AF_INET,
                                             backlog=128,limit=_CHUNK, start_serving=False)
            port = srv.sockets[0].getsockname()[1]
            if port not in self._reserved:
                break
            srv.close()
        else:
            raise OSError('No free port')
        async with srv:
            await srv.start_serving()
            self.port = port
            self._ready.set()
            monitor = asyncio.create_task(self._monitor())
            await self.stop.wait()
            srv.close()
            monitor.cancel()
            for task in list(self.clients):
                task.cancel()
            await asyncio.gather(monitor,*self.clients,return_exceptions=True)

    def close(self):
        if self._thread.is_alive():
            self.loop.call_soon_threadsafe(self.stop.set)
            self._thread.join(timeout=3)

    def endpoint(self):
        return dict(address=warp.HOST, port=self.port, users=[{'user':'nodal','pass':self._auth}])

    def reconfigure(self, settings):
        result = Future()

        def tune():
            if not result.set_running_or_notify_cancel():
                return
            self.settings = settings.copy()
            self.limit = self.effective = settings['limit']
            self.burst = self.ceiling = settings['burstLimit']
            self.recovery = settings['recovery']
            self.cooldown = self.grow_at = 0
            if not self.recovery:
                self.retry = 0
                if self.failures:
                    self.state = 'offline'
            self._notify()
            self._publish()
            result.set_result(None)

        try:
            self.loop.call_soon_threadsafe(tune)
            result.result(timeout=2)
        except (RuntimeError, FutureTimeout) as error:
            if result.cancel():
                raise OSError('WARP guard did not respond.') from error
            result.result()

    def _reject(self):
        self.rejected += 1
        second = int(time.monotonic())
        if not self.recent or self.recent[-1][0]!=second:
            self.recent.append([second,0])
        self.recent[-1][1] += 1
        self._publish()

    def _publish(self):
        cutoff = int(time.monotonic())-60
        while self.recent and self.recent[0][0]<=cutoff:
            self.recent.popleft()
        state = self.state
        if self.active >= self.effective and state=='ready':
            state='busy'
        self._view = dict(self.settings, state=state, active=self.active, effectiveLimit=self.effective,
                          queued=len(self.waiters), peak=self.peak, rejected=self.rejected,
                          burstLimit=self.burst, retries=self.retries, rescued=self.rescued,
                          rejectedLastMinute=sum(count for _,count in self.recent),
                          disconnects=self.disconnects, recoveries=self.recoveries,
                          lastReason=self.reason, latencyMs=self.latency, checkedAt=self.checked,
                          retryIn=max(0,math.ceil(self.retry-time.monotonic())))

    def snapshot(self):
        return self._view.copy()

    def _failed(self, reason):
        # Only one monitor probes during an outage, regardless of demand.
        now = time.monotonic()
        if now < self.retry:
            return
        if not self.failures:
            self.disconnects += 1
            if self.recovery and self.peak >= 4:
                # If an outage coincides with a burst, avoid repeating that
                # load after recovery. Never evict an established stream.
                if self.effective > self.limit:
                    self.ceiling = max(self.limit,self.effective-4)
                    self.effective = self.limit
                else:
                    self.effective = max(2,self.effective//2)
        self.failures += 1
        self.checked = int(time.time()*1000)
        self.latency = None
        self.interrupted.clear()
        self.reason = reason
        self.state = 'recovering' if self.recovery else 'offline'
        self.retry = now + min(1,.15*2**min(self.failures-1,3)) if self.recovery else 0
        self.cooldown = now + 30
        self._notify()
        self._publish()

    def _healthy(self):
        if self.failures:
            self.recoveries += 1
            self.grow_at = time.monotonic()+.5
            self.cooldown = time.monotonic()+30
        self.state = 'ready'
        self.checked = int(time.time()*1000)
        self.retry = self.failures = 0
        self.next_check = time.monotonic()+15
        self._notify()
        self._publish()

    async def _open(self):
        reader, writer = await asyncio.open_connection(warp.HOST,warp.PORT,limit=_CHUNK)
        try:
            writer.write(b'\x05\x01\x00')
            if await reader.readexactly(2)!=b'\x05\x00':
                raise ValueError
            return reader, writer
        except BaseException:
            writer.close()
            raise

    def _notify(self):
        if self.waiters and not self.retry and self.active < self.effective:
            self.waiters[0].set()
        self.wake.set()

    def _adjust(self, now):
        if self.state!='ready' or self.failures:
            return
        if self.active > self.limit or self.waiters:
            self.shrink_at = now+10
        elif self.effective > self.limit and now>=self.shrink_at:
            self.effective = self.limit
        if not self.waiters or self.active < self.effective or self.opening>=4 or now < self.grow_at:
            return
        # Avoid stacking another wave on top of pending handshakes.
        maximum = self.limit if now < self.cooldown else self.ceiling
        if self.effective < maximum:
            self.effective = min(maximum,self.effective+4)
            self.grow_at = now+_GROW_INTERVAL
            self._notify()

    async def _monitor(self):
        # Only a SOCKS greeting. Never send a probe to a public destination.
        while not self.stop.is_set():
            self.wake.clear()
            now = time.monotonic()
            self._adjust(now)
            if (self.state=='checking' or self.recovery and self.failures and now>=self.retry
                    or self.recovery and self.state=='ready' and now>=self.next_check
                    and self.active < self.effective and not self.waiters):
                self.next_check = now + 15
                generation = self.disconnects
                try:
                    _, writer = await asyncio.wait_for(self._open(),1)
                except (OSError,EOFError,ValueError,asyncio.TimeoutError):
                    self._failed('Local WARP proxy unavailable')
                else:
                    writer.close()
                    if generation==self.disconnects:
                        self._healthy()
            self._publish()
            delay = .05 if self.waiters else 1
            if self.retry:
                delay = max(.01,self.retry-time.monotonic())
            try:
                await asyncio.wait_for(self.wake.wait(),delay)
            except asyncio.TimeoutError:
                pass

    async def _request(self, reader, writer):
        ver, n = await reader.readexactly(2)
        if ver!=5 or 2 not in await reader.readexactly(n):
            raise ValueError
        writer.write(b'\x05\x02')
        ver, n = await reader.readexactly(2)
        user = await reader.readexactly(n)
        password = await reader.readexactly((await reader.readexactly(1))[0])
        if ver!=1 or user!=b'nodal' or not secrets.compare_digest(password,self._auth.encode()):
            raise ValueError
        writer.write(b'\x01\x00')
        if await reader.readexactly(3)!=b'\x05\x01\x00':
            raise ValueError
        return b'\x05\x01\x00' + await _address(reader)

    async def _admit(self, reader, deadline):
        if len(self.waiters)>=min(self.burst,_MAX_WAITING):
            return False
        ticket = asyncio.Event()
        self.waiters.append(ticket)
        self._notify()
        try:
            while time.monotonic() < deadline and not self.stop.is_set():
                if reader.at_eof() or reader.exception():
                    return False
                if self.waiters[0] is ticket and not self.retry and self.active < self.effective:
                    self.active += 1
                    self.peak = max(self.peak,self.active)
                    return True
                self._publish()
                ticket.clear()
                try:
                    await asyncio.wait_for(ticket.wait(),min(.25,deadline-time.monotonic()))
                except asyncio.TimeoutError:
                    pass
            return False
        finally:
            self.waiters.remove(ticket)
            self._notify()
            self._publish()

    def _release(self):
        self.active -= 1
        self._notify()

    async def _reply(self, reader, writer, request):
        writer.write(request)
        header = await reader.readexactly(3)
        if header[0]!=5 or header[2]!=0:
            raise ValueError
        return header + await _address(reader)

    async def _handle(self, reader, writer):
        task = asyncio.current_task()
        if len(self.clients)>=self.burst+min(self.burst,_MAX_WAITING)+8:
            self._reject()
            writer.close()
            return
        self.clients.add(task)
        admitted = False
        remote = None
        try:
            request = await asyncio.wait_for(self._request(reader,writer),_HANDSHAKE)
            deadline = time.monotonic()+_QUEUE_SECONDS
            waited = bool(self.retry or self.waiters or self.active>=self.effective)
            while True:
                admitted = await self._admit(reader,deadline)
                if not admitted:
                    if not reader.at_eof() and not reader.exception():
                        self._reject()
                        writer.write(_FAILURE)
                    return
                start = time.monotonic()
                self.opening += 1
                try:
                    remote = await asyncio.wait_for(self._open(),min(2,deadline-start))
                except (OSError,EOFError,ValueError,asyncio.TimeoutError):
                    self._release()
                    admitted = False
                    self._failed('Local WARP SOCKS handshake failed')
                    if not self.recovery or time.monotonic()>=deadline:
                        self._reject()
                        writer.write(_FAILURE)
                        return
                    self.retries += 1
                    waited = True
                    continue
                finally:
                    self.opening -= 1
                break
            # Never retry after writing CONNECT, even if its reply is lost.
            self.opening += 1
            try:
                reply = await asyncio.wait_for(self._reply(*remote,request),_HANDSHAKE)
            except (OSError,EOFError,ValueError,asyncio.TimeoutError):
                # A single destination timeout does not prove the tunnel dropped.
                # Repeated dropped CONNECT replies can precede a listener restart.
                now = time.monotonic()
                self.cooldown = now+30
                self.interrupted = [t for t in self.interrupted if now-t<5][-2:] + [now]
                if self.recovery and len(self.interrupted)>=3:
                    self._failed('Repeated WARP upstream handshake interruptions')
                elif not self.failures:
                    self.reason = 'WARP upstream handshake interrupted'
                    self.next_check = 0
                writer.write(_FAILURE)
                return
            finally:
                self.opening -= 1
            writer.write(reply)
            if reply[1]!=0:
                return
            if waited:
                self.rescued += 1
            self.latency = round((time.monotonic()-start)*1000,1)
            if not self.retry:
                self._healthy()
            await _relay((reader,writer),remote)
        except (OSError,EOFError,ValueError,asyncio.TimeoutError):
            pass
        finally:
            if remote:
                remote[1].close()
            writer.close()
            if admitted:
                self._release()
            self.clients.discard(task)
            self._publish()

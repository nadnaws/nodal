"""Bound Nodal's WARP SOCKS streams. No generic forwarder, direct path or payload logs."""
import asyncio
import math
import secrets
import socket
import threading
import time

import warp

_QUEUE_SECONDS = 1.5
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


async def _copy(reader, writer):
    while data := await reader.read(_CHUNK):
        writer.write(data)
        await writer.drain()
    writer.write_eof()


async def _relay(local, remote):
    a, b = local
    c, d = remote
    pumps = [asyncio.create_task(_copy(a,d)), asyncio.create_task(_copy(c,b))]
    try:
        done, pending = await asyncio.wait(pumps,return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
        # Preserve TCP half-close semantics, but don't strand a slot forever.
        if pending:
            await asyncio.wait_for(asyncio.gather(*pending),120)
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
        self.active = self.queued = self.peak = self.rejected = 0
        self.disconnects = self.recoveries = self.failures = 0
        self.state = 'checking'
        self.reason = ''
        self.checked = self.latency = None
        self.retry = self.raise_at = self.next_check = 0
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
        self.space = asyncio.Event()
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

    def _publish(self):
        state = self.state
        if self.active >= self.effective and state=='ready':
            state='busy'
        self._view = dict(self.settings, state=state, active=self.active, effectiveLimit=self.effective,
                          queued=self.queued, peak=self.peak, rejected=self.rejected,
                          disconnects=self.disconnects, recoveries=self.recoveries,
                          lastReason=self.reason, latencyMs=self.latency, checkedAt=self.checked,
                          retryIn=max(0,math.ceil(self.retry-time.monotonic())))

    def snapshot(self):
        return self._view.copy()

    def _failed(self, reason):
        # Coalesce failures from the same outage. Back off at most 30s.
        now = time.monotonic()
        if now < self.retry:
            return
        if not self.failures:
            self.disconnects += 1
            if self.recovery and self.peak >= 4:
                self.effective = max(2,self.effective//2)
        self.failures += 1
        self.checked = int(time.time()*1000)
        self.latency = None
        self.interrupted.clear()
        self.reason = reason
        self.state = 'recovering' if self.recovery else 'offline'
        self.retry = now + min(30,2**min(self.failures-1,5)) if self.recovery else 0
        self.raise_at = now + 30
        self.space.set()
        self._publish()

    def _healthy(self):
        if self.failures:
            self.recoveries += 1
        self.state = 'ready'
        self.checked = int(time.time()*1000)
        self.retry = self.failures = 0
        self.next_check = time.monotonic()+15
        self.space.set()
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

    async def _monitor(self):
        # SOCKS greeting only. No Internet destinations, credentials or root operations.
        while True:
            now = time.monotonic()
            if self.effective < self.limit and not self.failures and now >= self.raise_at:
                self.effective += 1
                self.raise_at = now + 30
                self.space.set()
            if (self.state=='checking' or self.recovery and self.failures and now>=self.retry
                    or self.recovery and self.state=='ready' and now>=self.next_check):
                self.next_check = now + 15
                if self.active < self.effective:
                    generation = self.disconnects
                    try:
                        _, writer = await asyncio.wait_for(self._open(),2)
                    except (OSError,EOFError,ValueError,asyncio.TimeoutError):
                        self._failed('Local WARP proxy unavailable')
                    else:
                        writer.close()
                        if generation==self.disconnects:
                            self._healthy()
            self._publish()
            await asyncio.sleep(.25 if self.failures else 1)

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

    async def _admit(self):
        if self.retry or self.queued>=self.limit:
            return False
        deadline = time.monotonic()+_QUEUE_SECONDS
        self.queued += 1
        try:
            while self.active>=self.effective:
                self._publish()
                self.space.clear()
                try:
                    await asyncio.wait_for(self.space.wait(),deadline-time.monotonic())
                except asyncio.TimeoutError:
                    return False
                if self.retry:
                    return False
            self.active += 1
            self.peak = max(self.peak,self.active)
            return True
        finally:
            self.queued -= 1
            self._publish()

    async def _reply(self, reader, writer, request):
        writer.write(request)
        header = await reader.readexactly(3)
        if header[0]!=5 or header[2]!=0:
            raise ValueError
        return header + await _address(reader)

    async def _handle(self, reader, writer):
        task = asyncio.current_task()
        if len(self.clients)>=2*self.limit+8:
            self.rejected += 1
            self._publish()
            writer.close()
            return
        self.clients.add(task)
        admitted = False
        remote = None
        try:
            request = await asyncio.wait_for(self._request(reader,writer),_HANDSHAKE)
            admitted = await self._admit()
            if not admitted or reader.at_eof() or self.retry:
                self.rejected += 1
                self._publish()  # Make the rejection visible before replying to Xray.
                writer.write(_FAILURE)
                return
            start = time.monotonic()
            try:
                remote = await asyncio.wait_for(self._open(),2)
            except (OSError,EOFError,ValueError,asyncio.TimeoutError):
                self._failed('Local WARP SOCKS handshake failed')
                writer.write(_FAILURE)
                return
            try:
                reply = await asyncio.wait_for(self._reply(*remote,request),_HANDSHAKE)
            except (OSError,EOFError,ValueError,asyncio.TimeoutError):
                # A single destination timeout does not prove the tunnel dropped.
                # Repeated dropped CONNECT replies can precede a listener restart.
                now = time.monotonic()
                self.interrupted = [t for t in self.interrupted if now-t<5][-2:] + [now]
                if self.recovery and len(self.interrupted)>=3:
                    self._failed('Repeated WARP upstream handshake interruptions')
                elif not self.failures:
                    self.reason = 'WARP upstream handshake interrupted'
                    self.next_check = 0
                writer.write(_FAILURE)
                return
            writer.write(reply)
            if reply[1]!=0:
                return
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
                self.active -= 1
                self.space.set()
            self.clients.discard(task)
            self._publish()

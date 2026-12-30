"""Bounded, in-memory diagnostics for saved resolvers and direct HTTPS paths."""
import concurrent.futures
import http.client
import ipaddress
import math
import struct
import subprocess
import threading
import time
from urllib.parse import urlsplit

import diagnostics
from engine import Invalid
from routing import HTTPS_DNS, address

PATHS = ('1.1.1.1', '2606:4700:4700::1111')
DEADLINE = 14
FAILED = (None, None, None)


def _resolvers(cfg):
    servers = {}
    for server in [*cfg.get('dns', []), *(r['server'] for r in cfg.get('dnsRules', []))]:
        key = server
        if server not in HTTPS_DNS:
            try:
                address(server, public=True)
            except Invalid:
                continue
            key = ipaddress.ip_address(server)
        servers.setdefault(key, server)
        if len(servers) == 48:
            break
    return tuple(servers.values())


def _name(data, start):
    """Read a DNS name, bounding expanded length and backward compression pointers."""
    labels = []
    pos, limit, end, length = start, start, None, 1
    for _ in range(256):
        size = data[pos]
        if not size:
            return tuple(labels), end or pos + 1
        if size >= 192:
            target = ((size & 63) << 8) | data[pos + 1]
            if not 12 <= target < limit:
                raise ValueError
            end = end or pos + 2
            pos = limit = target
            continue
        length += size + 1
        if size > 63 or length > 255:
            raise ValueError
        labels.append(data[pos+1:pos+1+size].lower())
        pos += size + 1
    raise ValueError


def _verify_answer(data):
    # _dns_check already checks the transaction ID and echoed question. Require a
    # complete answer for that exact name, including any in-packet CNAME chain.
    flags, questions, answers, authority, extra = struct.unpack_from('!5H', data, 2)
    name, pos = _name(data, 12)
    if (flags & 0xfa4f != 0x8000 or questions != 1 or name != (b'example', b'org')
            or data[pos:pos+4] != b'\0\1\0\1'):
        raise ValueError
    pos += 4
    aliases, hosts = {}, set()
    for index in range(answers + authority + extra):
        owner, pos = _name(data, pos)
        kind, cls, _, size = struct.unpack_from('!HHIH', data, pos)
        pos += 10
        end = pos + size
        if end > len(data):
            raise ValueError
        if index < answers and cls == 1:
            if kind == 1:
                ip = ipaddress.IPv4Address(data[pos:end])
                if not ip.is_global or ip.is_multicast:
                    raise ValueError
                hosts.add(owner)
            elif kind == 5:
                target, after = _name(data, pos)
                if after != end or owner in aliases:
                    raise ValueError
                aliases[owner] = target
        pos = end
    if pos != len(data) or hosts.intersection(aliases):
        raise ValueError
    while name in aliases:
        name = aliases.pop(name)
    if name not in hosts:
        raise ValueError


def _path(server):
    if server not in PATHS:
        raise ValueError
    ipv6 = ':' in server
    dest = '[' + server + ']' if ipv6 else server
    result = subprocess.run([*diagnostics.CURL, '--ipv6' if ipv6 else '--ipv4',
                             '--resolve', 'one.one.one.one:443:' + dest,
                             '--head', '--output', '/dev/null', '--write-out',
                             '%{http_code} %{time_namelookup} %{time_connect} %{time_appconnect} %{time_total}',
                             'https://one.one.one.one/'], capture_output=True, timeout=5, check=True)
    code, lookup, connect, handshake, total = map(float, result.stdout.split())
    if not (200 <= code < 400 and 0 <= lookup <= connect <= handshake <= total and math.isfinite(total)):
        raise ValueError
    return tuple(round(seconds * 1000, 1) for seconds in (total, connect-lookup, handshake-connect))


def _measure(kind, server):
    try:
        if kind == 'dns':
            start = time.monotonic()
            data = diagnostics._dns_check(server)
            latency = time.monotonic() - start
            _verify_answer(data)
            return round(1000 * latency, 1), None, None
        return _path(server)
    except (Invalid, OSError, http.client.HTTPException, subprocess.SubprocessError,
            IndexError, ValueError, struct.error):
        return FAILED


def _row(server, measurement, history):
    latency, tcp, tls = measurement
    history = [*history[-11:], latency]
    values = [v for v in history if v is not None]
    differences = [abs(b-a) for a, b in zip(history, history[1:]) if a is not None and b is not None]
    success = 100 * len(values) / len(history)
    unhealthy = history[-2:] == [None, None] or (len(history) >= 5 and success < 80)
    host = urlsplit(server).hostname if server in HTTPS_DNS else server
    return dict(server=server, family='IPv6' if ':' in host else 'IPv4',
                alive=latency is not None, unhealthy=unhealthy, latencyMs=latency,
                meanMs=round(sum(values)/len(values), 1) if values else None,
                jitterMs=round(sum(differences)/len(differences), 1) if differences else None,
                successPct=round(success, 1), tcpMs=tcp, tlsMs=tls, history=history)


class Health:
    """Publish a complete round atomically. Readers never wait for network I/O."""
    def __init__(self):
        self._lock = threading.Lock()
        self._pool = concurrent.futures.ThreadPoolExecutor(max_workers=18)
        self._started = -math.inf
        self._checked = 0
        self._running = False
        self._dns = ()
        self._rows = {}

    def _sync(self, servers):
        self._dns = servers
        self._rows = {k: v for k, v in self._rows.items() if k[0] != 'dns' or k[1] in servers}

    def _snapshot(self):
        def rows(kind, targets):
            return [dict(row, history=row['history'][:]) for server in targets
                    if (row := self._rows.get((kind, server)))]
        return dict(checkedAt=self._checked, running=self._running,
                    dns=rows('dns', self._dns), paths=rows('paths', PATHS))

    def view(self, cfg=None):
        with self._lock:
            if cfg is not None:
                self._sync(_resolvers(cfg))
            return self._snapshot()

    def tick(self, cfg):
        return self._run(cfg, auto=True)

    def run(self, cfg):
        return self._run(cfg, auto=False)

    def _run(self, cfg, auto):
        with self._lock:
            now = time.monotonic()
            if not auto and (self._running or now - self._started < 5):
                raise Invalid('A health check is running or was started within the last five seconds.', 429)
            self._sync(_resolvers(cfg))
            if auto and (cfg.get('autoBenchmark') is not True or self._running or now - self._started < 300):
                return
            self._running = True
            self._started = now
            targets = [('paths', ip) for ip in PATHS] + [('dns', server) for server in self._dns]

        try:
            results = self._probe(targets, now + DEADLINE)
        except BaseException:
            with self._lock:
                self._running = False
            raise
        with self._lock:
            self._running = False
            for key, result in results.items():
                # A save may have removed a resolver while its probe was running.
                if key[0] == 'dns' and key[1] not in self._dns:
                    continue
                previous = self._rows.get(key, {}).get('history', [])
                self._rows[key] = _row(key[1], result, previous)
            self._checked = int(time.time())
            return self._snapshot()

    def _probe(self, targets, deadline):
        jobs = {key: self._pool.submit(_measure, *key) for key in targets}
        done, pending = concurrent.futures.wait(jobs.values(), timeout=max(0, deadline - time.monotonic()))
        for job in pending:
            job.cancel()
        return {key: job.result() if job in done and job.exception() is None else FAILED
                for key, job in jobs.items()}

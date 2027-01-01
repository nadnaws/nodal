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
DNS_WINDOW = 15 * 60
DNS_MARGIN_MS = 10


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


def _adaptive_dns(defaults, fallback, rows, rounds):
    """Suggest only permutations of the saved defaults, never a runtime override."""
    order = list(defaults)

    def result(reason):
        return dict(current=list(defaults), order=order, reason=reason)

    if not fallback:
        return result('Fallback is off. The first default resolver stays pinned.')
    if len(defaults) < 2 or len(_resolvers(dict(dns=defaults))) != len(defaults):
        return result('Save at least two distinct default resolvers without duplicates.')
    groups = {True: [], False: []}
    for index, server in enumerate(defaults):
        groups[server in HTTPS_DNS].append(index)
    if all(len(slots) < 2 for slots in groups.values()):
        return result('Keep the current order. HTTPS and UDP resolvers are ranked separately.')
    now = time.monotonic()
    recent = {row['server']: row['history'][-3:] for row in rows}
    if (len(rounds) < 3 or any(not 0 <= now - t <= DNS_WINDOW for t in rounds)
            or any(len(recent.get(s, ())) < 3 for s in defaults)):
        return result('Run three health checks within 15 minutes for all saved defaults.')

    # Require three consecutive successes to promote a resolver. Hold through
    # one isolated miss. Repeated failures override the normal speed margin.
    unhealthy = {row['server'] for row in rows if row['unhealthy']}
    scores = {}
    for server in defaults:
        samples = recent[server]
        if samples.count(None) >= 2:
            unhealthy.add(server)
        if server not in unhealthy and None not in samples:
            a, b, c = samples
            scores[server] = (a + b + c) / 3 + (abs(b - a) + abs(c - b)) / 2
    if not scores:
        return result('No healthy default resolver has passed three checks in a row.')

    # Preserve every transport slot. A fast plaintext resolver must never
    # displace encrypted DNS, even in a mixed list with fallback enabled.
    for slots in groups.values():
        remaining = [defaults[i] for i in slots]
        for slot in slots:
            first = remaining[0]
            choices = [s for s in remaining if s in scores]
            if first in scores:
                choices = [s for s in choices if scores[first] - scores[s] >= DNS_MARGIN_MS
                           and sum(x < y for x, y in zip(recent[s], recent[first])) >= 2]
            if choices and (first in unhealthy or first in scores):
                first = min(choices, key=scores.get)
            order[slot] = first
            remaining.remove(first)
    if order == list(defaults):
        return result('Keep the current order. No sustained improvement was measured.')
    return result('The suggested order favors healthy resolvers with lower latency and jitter.')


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
        self._rounds = []
        self._adaptive = None

    def _sync(self, cfg):
        self._dns = _resolvers(cfg)
        self._adaptive = ((tuple(cfg.get('dns', [])), cfg.get('dnsFallback', True))
                          if cfg.get('adaptiveDns') is True else None)
        self._rows = {k: v for k, v in self._rows.items() if k[0] != 'dns' or k[1] in self._dns}

    def _snapshot(self):
        def rows(kind, targets):
            return [dict(row, history=row['history'][:]) for server in targets
                    if (row := self._rows.get((kind, server)))]
        result = dict(checkedAt=self._checked, running=self._running,
                      dns=rows('dns', self._dns), paths=rows('paths', PATHS))
        if self._adaptive is not None:
            result['adaptiveDns'] = _adaptive_dns(*self._adaptive, result['dns'], self._rounds)
        return result

    def view(self, cfg=None):
        with self._lock:
            if cfg is not None:
                self._sync(cfg)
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
            self._sync(cfg)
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
            self._rounds = [*self._rounds[-2:], time.monotonic()]
            return self._snapshot()

    def _probe(self, targets, deadline):
        jobs = {key: self._pool.submit(_measure, *key) for key in targets}
        done, pending = concurrent.futures.wait(jobs.values(), timeout=max(0, deadline - time.monotonic()))
        for job in pending:
            job.cancel()
        return {key: job.result() if job in done and job.exception() is None else FAILED
                for key, job in jobs.items()}

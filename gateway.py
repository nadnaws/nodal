"""WireGuard to WARP gateway. Run only in the dedicated Linux container."""
import base64
from collections import deque
from contextlib import suppress
import ipaddress
import json
import os
from pathlib import Path
import re
import signal
import socket
import subprocess
import tempfile
import threading
import time


PEER = Path('/etc/nodal-peer')
STATUS = Path('/run/nodal-status')
WARP = 'CloudflareWARP'
WG = 'ndwg0'
PEERS = (('-4', '10.197.0.2/32'), ('-6', 'fd71:7a::2/128'))
TABLE = '51920'
MARK = '0x4e44'
TRACE = 'https://www.cloudflare.com/cdn-cgi/trace'
POLL = 10
RETRY = (10, 20, 40, 80, 160)

# Replace only our own table, in a single nft transaction. The empty set
# closes BOTH directions, including established traffic. A replacement TUN
# with the same name must pass a fresh check to authorize its interface index.
FIREWALL = f"""
add table inet nodal
delete table inet nodal
table inet nodal {{
    set healthy {{ type iface_index; flags timeout; timeout 30s; }}
    chain local_input {{
        type filter hook input priority -10; policy accept;
        iifname "{WG}" drop
    }}
    chain outbound {{
        ip daddr {{ 0.0.0.0/8, 10.0.0.0/8, 100.64.0.0/10, 127.0.0.0/8,
                    169.254.0.0/16, 172.16.0.0/12, 192.0.0.0/24, 192.0.2.0/24,
                    192.88.99.0/24, 192.168.0.0/16, 198.18.0.0/15,
                    198.51.100.0/24, 203.0.113.0/24, 224.0.0.0/4, 240.0.0.0/4 }} drop
        ip6 daddr != 2000::/3 drop
        ip6 daddr {{ 2001::/23, 2001:db8::/32, 2002::/16, 3fff::/20 }} drop
        ip saddr 10.197.0.2 accept
        ip6 saddr fd71:7a::2 accept
    }}
    chain replies {{
        ip daddr 10.197.0.2 accept
        ip6 daddr fd71:7a::2 accept
    }}
    chain transit {{
        type filter hook forward priority -10; policy drop;
        iifname "{WG}" oifname "{WARP}" meta oif @healthy ct direction original ct state {{ new, established }} jump outbound
        iifname "{WARP}" oifname "{WG}" meta iif @healthy ct direction reply ct state {{ established, related }} jump replies
    }}
    chain translate {{
        type nat hook postrouting priority srcnat; policy accept;
        oifname "{WARP}" ip saddr 10.197.0.2 masquerade
        oifname "{WARP}" ip6 saddr fd71:7a::2 masquerade
    }}
}}
"""


def in_container():
    if (os.geteuid() != 0 or os.uname().sysname != 'Linux'
            or not (Path('/run/.containerenv').is_file() or Path('/.dockerenv').is_file())):
        return False
    # A marker also exists with --network=host. Compare the namespace inode
    # captured by the host launcher before changing any network settings.
    host = os.environ.get('NODAL_HOST_NETNS')
    if host is None:
        return True
    try:
        return bool(re.fullmatch('[1-9][0-9]{0,19}', host)) and int(host) != Path('/proc/self/ns/net').stat().st_ino
    except OSError:
        return False


def _require_container():
    if not in_container():
        raise PermissionError('Nodal gateway requires a dedicated Linux container.')


def _run(*args, data=None, timeout=4):
    _require_container()
    # No shell, inherited proxies, TLS overrides, account output or command
    # diagnostics. The WireGuard private key never passes through Python.
    try:
        result = subprocess.run(args, check=True, timeout=timeout, input=data,
                                stdin=subprocess.DEVNULL if data is None else None,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                env={'PATH': '/usr/sbin:/usr/bin:/sbin:/bin',
                                     'LC_ALL': 'C', 'HOME': '/root'})
    except (OSError, subprocess.SubprocessError):
        raise OSError(f'Gateway command failed ({args[0]}).') from None
    return result.stdout


def _enable_forwarding():
    # Container engines may pre-set these and mount /proc/sys read-only.
    _require_container()
    for name in ('ipv4/ip_forward', 'ipv6/conf/all/forwarding'):
        path = Path('/proc/sys/net') / name
        if path.read_text().strip() != '1':
            path.write_text('1\n')


def setup():
    """Initialize a fresh namespace. Only set_forwarding can open the gate."""
    _require_container()
    _run('nft', '-f', '-', data=FIREWALL.encode())
    with (PEER / 'client.pub').open('rb') as f:
        key = f.read(48)
    if len(key) >= 48:
        raise ValueError('Invalid WireGuard peer key.')
    key = key.strip()
    raw = base64.b64decode(key, validate=True)
    if len(raw) != 32 or not any(raw) or base64.b64encode(raw) != key:
        raise ValueError('Invalid WireGuard peer key.')
    _run('ip', 'link', 'add', WG, 'type', 'wireguard')
    _run('wg', 'set', WG, 'listen-port', '51820', 'fwmark', MARK,
         'private-key', str(PEER / 'server.key'), 'peer', key.decode('ascii'),
         'allowed-ips', ','.join(peer for _, peer in PEERS))
    _run('ip', '-4', 'addr', 'add', '10.197.0.1/30', 'dev', WG)
    _run('ip', '-6', 'addr', 'add', 'fd71:7a::1/126', 'dev', WG, 'nodad')
    for family, peer in PEERS:
        # Send encrypted WireGuard transport and peer replies to connected
        # bridge/peer routes. Peer payloads get their own table.
        _run('ip', family, 'rule', 'add', 'pref', '99', 'fwmark', MARK, 'lookup', 'main')
        _run('ip', family, 'rule', 'add', 'pref', '100', 'to', peer, 'lookup', 'main')
        _run('ip', family, 'rule', 'add', 'pref', '101', 'iif', WG, 'lookup', TABLE)
        _run('ip', family, 'rule', 'add', 'pref', '102', 'iif', WG, 'unreachable')
    _enable_forwarding()
    _run('ip', 'link', 'set', WG, 'mtu', '1280', 'up')


def set_forwarding(enabled, expected_index=None):
    """Close immediately, or atomically renew a 30-second kernel lease."""
    _require_container()
    rules = 'flush set inet nodal healthy\n'
    if enabled:
        index = socket.if_nametoindex(WARP)
        if expected_index is not None and index != expected_index:
            raise OSError('WARP interface changed during verification.')
        for family, _ in PEERS:
            _run('ip', family, 'route', 'replace', 'default', 'dev', WARP, 'table', TABLE)
        rules += f'add element inet nodal healthy {{ {index} }}\n'
    _run('nft', '-f', '-', data=rules.encode())


def probe():
    """Return total verified HTTPS latency in ms, never the trace or exit IP."""
    data = _run('/usr/bin/curl', '-q', '--silent', '--fail', '--proto', '=https',
                '--interface', 'if!' + WARP, '--proxy', '', '--max-redirs', '0',
                '--connect-timeout', '3', '--max-time', '5', '--max-filesize', '4096',
                '--write-out', '\n%{http_code} %{time_total}', TRACE, timeout=6)
    body, _, status = data.rpartition(b'\n')
    if len(body) > 4096 or not re.fullmatch(rb'200 [0-5]\.[0-9]{6}', status):
        raise ValueError('Invalid trace response.')
    fields = {}
    for line in body.decode('ascii').replace('\r\n', '\n').removesuffix('\n').split('\n'):
        key, sep, value = line.partition('=')
        if (not sep or key in fields or not re.fullmatch('[a-z][a-z0-9_]*', key)
                or not value.isprintable()):
            raise ValueError('Malformed trace response.')
        fields[key] = value
    if fields.get('warp') not in ('on', 'plus') or '%' in fields.get('ip', ''):
        raise ValueError('Unverified WARP exit.')
    ipaddress.ip_address(fields.get('ip', ''))
    return round(float(status[4:]) * 1000)


def _read_upload():
    try:
        with (PEER / 'upload').open('rb') as f:
            raw = f.read(16)
    except FileNotFoundError:
        return 0
    if not re.fullmatch(rb'(?:0|[1-9][0-9]{0,3}|10000)\r?\n?', raw):
        raise ValueError('Invalid upload limit.')
    return int(raw)


def apply_upload(rate):
    """Only touch this gateway's CAKE qdisc on the WARP egress."""
    _require_container()
    if type(rate) is not int or not 0 <= rate <= 10000:
        raise ValueError('Invalid upload limit.')
    if rate:
        _run('tc', 'qdisc', 'replace', 'dev', WARP, 'root', 'handle', '4e44:',
             'cake', 'bandwidth', f'{rate}mbit', 'besteffort', 'nat', 'dual-srchost')
    else:
        entries = json.loads(_run('tc', '-j', 'qdisc', 'show', 'dev', WARP))
        if any(q.get('kind') == 'cake' and q.get('handle') == '4e44:' and q.get('root')
               for q in entries):
            _run('tc', 'qdisc', 'del', 'dev', WARP, 'root', 'handle', '4e44:')


class Monitor:
    def __init__(self):
        self.history = deque(maxlen=60)
        self.recoveries = self.attempts = self.retry_at = 0
        self.upload = 0
        self.applied = None
        self.shaping_error = self.ready = False

    def _shape(self, index):
        self.shaping_error = False
        try:
            self.upload = _read_upload()
        except (OSError, ValueError):
            self.upload = 0
            self.shaping_error = True
        if index is None:
            self.shaping_error |= bool(self.upload)
            return
        if (index, self.upload) != self.applied:
            try:
                if self.upload or self.applied and self.applied[1]:
                    apply_upload(self.upload)
                self.applied = (index, self.upload)
            except (OSError, ValueError):
                self.shaping_error = True

    def sample(self):
        _require_container()
        index = None
        try:
            index = socket.if_nametoindex(WARP)
            latency = probe()
            set_forwarding(True, index)
        except (OSError, ValueError):
            # Close before touching tc, the status volume or warp-cli.
            set_forwarding(False)
            latency = None
        self._shape(index)
        self.ready = latency is not None
        self.history.append(dict(at=int(time.time() * 1000), latencyMs=latency))
        now = time.monotonic()
        if self.ready:
            if self.retry_at:
                self.recoveries += 1
            self.attempts = self.retry_at = 0
        elif not self.retry_at:
            self.retry_at = now + RETRY[0]
        self.publish()
        if not self.ready and self.attempts < len(RETRY) and now >= self.retry_at:
            self.attempts += 1
            self.retry_at = now + RETRY[min(self.attempts, len(RETRY)-1)]
            with suppress(OSError):
                _run('warp-cli', '--accept-tos', 'connect', timeout=6)

    def snapshot(self):
        samples = [entry['latencyMs'] for entry in self.history]
        changes = [abs(a-b) for a, b in zip(samples, samples[1:]) if a is not None and b is not None]
        return dict(ready=self.ready, uploadMbps=self.upload, shapingError=self.shaping_error,
                    latencyMs=samples[-1] if self.ready else None,
                    jitterMs=round(sum(changes)/len(changes), 1) if changes else None,
                    lossPct=round(100*samples.count(None)/len(samples), 1) if samples else None,
                    checkedAt=self.history[-1]['at'] if samples else int(time.time() * 1000),
                    history=list(self.history), recoveries=self.recoveries)

    def publish(self):
        _require_container()
        STATUS.mkdir(exist_ok=True)
        with tempfile.NamedTemporaryFile('w', dir=STATUS, delete=False) as f:
            path = Path(f.name)
            try:
                json.dump(self.snapshot(), f, allow_nan=False, separators=(',', ':'))
                f.flush()
                os.fchmod(f.fileno(), 0o644)
                os.replace(path, STATUS / 'health.json')
            finally:
                path.unlink(missing_ok=True)


def main():
    _require_container()
    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    monitor = Monitor()
    monitor.publish()
    setup()
    try:
        while not stop.is_set():
            deadline = time.monotonic() + POLL
            monitor.sample()
            stop.wait(max(0, deadline - time.monotonic()))
    finally:
        try:
            set_forwarding(False)
        except OSError:
            # An nft error cannot turn a shutdown into an open relay.
            _run('ip', 'link', 'set', WG, 'down')
        finally:
            monitor.ready = False
            monitor.publish()


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError):
        raise SystemExit('Nodal gateway stopped. Check container isolation, keys and networking.') from None

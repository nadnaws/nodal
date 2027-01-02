"""Packaged Xray → Linux WireGuard gateway → isolated dual-stack origin.

Only the Cloudflare device is simulated. The gateway and Xray each have an
independent, working cleartext route to the origin to expose any fallback.
All three processes start in empty network namespaces. No host veth, named
namespace, real WARP enrollment, DNS lookup or external connection is needed.
"""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import select
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# The gateway rejects private and documentation destinations. These addresses
# exist on the isolated origin's loopback only. None of the namespaces has an
# interface reaching the host or the Internet.
TARGETS = ('8.8.8.8', '2606:4700:4700::1111')
DIRECT = ('198.51.100.1', '2001:db8:1::1')
WAN = ('203.0.113.1', '2001:db8:2::1')
WARP = ('10.51.0.1', '2001:db8:3::1')
PROTECTED, OTHER = 18181, 18182
ORIGIN_MAC = '02:00:00:00:00:03'


def run(*args, data=None):
    return subprocess.run(list(map(str, args)), text=True, input=data, check=True,
                          stdout=subprocess.PIPE, timeout=10).stdout.strip()


def isolated(role, path):
    return ['unshare', '--net', sys.executable, '-Bu', str(Path(__file__).resolve()), role, str(path)]


def require_isolation():
    if (os.path.samefile('/proc/self/ns/net', '/proc/1/ns/net')
            or os.path.samefile('/proc/self/ns/net', '/proc/%d/ns/net' % os.getppid())
            or socket.if_nameindex() != [(1, 'lo')]):
        raise SystemExit('Expected a fresh, empty, private network namespace.')
    run('sysctl', '-qw', 'net.ipv6.conf.all.disable_ipv6=0', 'net.ipv6.conf.default.disable_ipv6=0')
    run('ip', 'link', 'set', 'lo', 'up')


class Worker:
    """Use inherited pipes for control so even coordination needs no network."""
    def __init__(self, stack, role, path):
        self.proc = stack.enter_context(subprocess.Popen(
            isolated(role, path), text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE))
        stack.callback(self.proc.terminate)
        self.sync()

    def sync(self, command=None):
        if command:
            print(command, file=self.proc.stdin, flush=True)
        if (not select.select([self.proc.stdout], [], [], 20)[0]
                or self.proc.stdout.readline().strip() != 'ready'):
            raise AssertionError((self.proc.args[-2], command, self.proc.poll()))


def commands():
    while True:
        print('ready', flush=True)
        command = sys.stdin.readline().strip()
        if not command:
            return
        yield command


def link(left, right, receiver, sender=None):
    # Both ends are created inside Xray's private namespace, then moved
    # directly into the destination processes' namespaces by PID.
    run('ip', 'link', 'add', left, 'type', 'veth', 'peer', 'name', right)
    run('ip', 'link', 'set', right, 'netns', receiver.proc.pid)
    if sender:
        run('ip', 'link', 'set', left, 'netns', sender.proc.pid)


def interface(name, v4, v6=None):
    run('ip', 'link', 'set', name, 'up')
    run('ip', 'addr', 'add', v4 + '/30', 'dev', name)
    if v6:
        run('ip', '-6', 'addr', 'add', v6 + '/64', 'dev', name, 'nodad')


class Echo(socketserver.BaseRequestHandler):
    def handle(self):
        reply = (self.client_address[0] + '\n').encode()
        if isinstance(self.request, tuple):
            data, sock = self.request
            if data == b'?':
                sock.sendto(reply, self.client_address)
        else:
            self.request.settimeout(3)
            if self.request.recv(1) == b'?':
                self.request.sendall(reply)


def origin(stack):
    for command in commands():
        if command == 'start':
            interface('from-xray', '198.51.100.2', '2001:db8:1::2')
            interface('from-wan', '203.0.113.2', '2001:db8:2::2')
            run('ip', 'addr', 'add', TARGETS[0] + '/32', 'dev', 'lo')
            run('ip', '-6', 'addr', 'add', TARGETS[1] + '/128', 'dev', 'lo', 'nodad')
            # Catch even a single misrouted SYN/datagram, including leaks for
            # which the origin has no return route and no reply can arrive.
            run('nft', '-f', '-', data=f"""table inet fixture {{
                chain observe {{
                    type filter hook prerouting priority raw; policy accept;
                    iifname != "from-warp" tcp dport {PROTECTED} counter
                    iifname != "from-warp" udp dport {PROTECTED} counter
                }}
            }}
            """)
            for address in TARGETS:
                for base in (socketserver.ThreadingTCPServer, socketserver.ThreadingUDPServer):
                    class Server(base):
                        address_family = socket.AF_INET6 if ':' in address else socket.AF_INET
                        daemon_threads = True
                    for port in (PROTECTED, OTHER):
                        server = stack.enter_context(Server((address, port), Echo))
                        threading.Thread(target=server.serve_forever, daemon=True).start()
        elif command == 'attach':
            run('ip', 'link', 'set', 'from-warp', 'address', ORIGIN_MAC)
            interface('from-warp', '10.51.0.2', '2001:db8:3::2')
        elif command == 'check':
            rules = json.loads(run('nft', '-j', 'list', 'chain', 'inet', 'fixture', 'observe'))
            packets = [expr['counter']['packets'] for row in rules['nftables']
                       for expr in row.get('rule', {}).get('expr', []) if 'counter' in expr]
            assert packets == [0, 0], ('Protected packets on a cleartext link', packets)
        else:
            raise AssertionError(command)


def request(host, port, kind, timeout=5):
    with socket.socket(socket.AF_INET6 if ':' in host else socket.AF_INET, kind) as sock:
        sock.settimeout(timeout)
        sock.connect((host, port))
        try:
            sock.sendall(b'?')
            if kind == socket.SOCK_DGRAM:
                return sock.recv(100).decode().strip()
            with sock.makefile('rb') as reply:
                return reply.readline(100).decode().strip()
        except (TimeoutError, ConnectionResetError, BrokenPipeError):
            return ''


def gateway_worker(folder):
    import gateway
    # Only the container boundary and credential directories are substituted.
    # require_isolation() has already verified this worker's empty namespace.
    gateway.PEER = folder
    gateway.STATUS = folder / 'status'
    gateway.STATUS.mkdir()
    namespace = os.readlink('/proc/self/ns/net')
    gateway.in_container = lambda: (os.readlink('/proc/self/ns/net') == namespace
                                    and namespace != os.readlink('/proc/1/ns/net'))
    previous = None
    for command in commands():
        if command in ('start', 'replace'):
            if command == 'start':
                interface('underlay', '192.0.2.2')
                interface('wan', *WAN)
                run('ip', 'route', 'add', 'default', 'via', '203.0.113.2')
                run('ip', '-6', 'route', 'add', 'default', 'via', '2001:db8:2::2')
            interface('CloudflareWARP', *WARP)
            # The simulated tunnel has Ethernet framing. Supply the adjacent
            # origin's MAC for both on-link targets, including its IPv6 /128.
            for target in TARGETS:
                run('ip', 'neigh', 'replace', target, 'lladdr', ORIGIN_MAC,
                    'nud', 'permanent', 'dev', 'CloudflareWARP')
            # The peer has an asymmetric return path in this fixture.
            if command == 'start':
                gateway.setup()
            run('sysctl', '-qw', 'net.ipv4.conf.all.rp_filter=2')
            if command == 'start':
                gateway.set_forwarding(True)
            else:
                # Reinstall routes as a device manager might. The new link
                # must not inherit authorization from its predecessor.
                assert socket.if_nametoindex(gateway.WARP) != previous
                for family in ('-4', '-6'):
                    run('ip', family, 'route', 'replace', 'default', 'dev', gateway.WARP,
                        'table', gateway.TABLE)
        elif command == 'disconnect':
            assert int(run('wg', 'show', 'ndwg0', 'latest-handshakes').split()[-1]) > 0
            # Delete the device without notifying the health loop. The
            # forwarding lease is still active and the WAN still works.
            previous = socket.if_nametoindex(gateway.WARP)
            gateway.set_forwarding(True, previous)
            run('ip', 'link', 'del', 'CloudflareWARP')
            for target, expected in zip(TARGETS, WAN):
                assert request(target, OTHER, socket.SOCK_STREAM) == expected, target
        elif command == 'close':
            gateway.set_forwarding(False)
        elif command == 'open':
            gateway.set_forwarding(True)
        else:
            raise AssertionError(command)


def client(binary, stack):
    import tunnel
    from engine import Core, Store

    folder = Path(stack.enter_context(tempfile.TemporaryDirectory()))
    peer = folder / 'gateway'
    peer.mkdir()
    tunnel.PEER = folder / 'client'
    tunnel.PEER.mkdir()
    tunnel.ENDPOINT = '192.0.2.2:51820'
    for name, owner, remote in [('server', peer, tunnel.PEER), ('client', tunnel.PEER, peer)]:
        key = run('wg', 'genkey') + '\n'
        (owner / (name + '.key')).write_text(key)
        (remote / (name + '.pub')).write_text(run('wg', 'pubkey', data=key) + '\n')

    gateway = Worker(stack, 'gateway', peer)
    server = Worker(stack, 'origin', folder)
    link('to-peer', 'underlay', gateway)
    link('direct', 'from-xray', server)
    link('wan', 'from-wan', server, gateway)
    interface('to-peer', '192.0.2.1')
    interface('direct', *DIRECT)
    server.sync('start')
    run('ip', 'route', 'add', TARGETS[0] + '/32', 'via', '198.51.100.2')
    run('ip', '-6', 'route', 'add', TARGETS[1] + '/128', 'via', '2001:db8:1::2')

    def attach(command):
        link('CloudflareWARP', 'from-warp', server, gateway)
        server.sync('attach')
        gateway.sync(command)

    attach('start')
    core = Core(binary, folder)
    stack.callback(core.stop)
    store = Store(folder, core)
    store.data['routing'] = dict(
        outbounds=[dict(tag='warp', protocol='warp')], warpSettings=dict(mode='tunnel'),
        rules=[dict(network=network, port=str(PROTECTED), outboundTag='warp')
               for network in ('tcp', 'udp')])
    config = store.config(store.data)
    assert config['_nodalTunnel'] and '_nodalWarp' not in config
    assert next(o for o in config['outbounds'] if o['tag'] == 'warp')['protocol'] == 'blackhole'
    # Only supply local test inbounds. Leave routing, privacy guards, Direct
    # and the runtime's WireGuard settings intact.
    for family, address in enumerate(TARGETS):
        for port in (PROTECTED, OTHER):
            local = port + 100 * family
            config['inbounds'].append(dict(
                tag=f'test-{local}', listen='127.0.0.1', port=local, protocol='tunnel',
                settings=dict(address=address, port=port, network='tcp,udp')))
    core.apply(config)
    pid = core.child.pid
    runtime = json.loads(core.file.read_bytes())
    assert next(o for o in runtime['outbounds'] if o['tag'] == 'warp')['protocol'] == 'wireguard'
    assert core.warp_guard is None

    def verify(connected):
        for family, address in enumerate(TARGETS):
            for kind in (socket.SOCK_STREAM, socket.SOCK_DGRAM):
                for port in (PROTECTED, OTHER):
                    expected = DIRECT[family] if port == OTHER else WARP[family] if connected else ''
                    actual = request('127.0.0.1', port + 100 * family, kind, 5 if expected else .75)
                    assert actual == expected, (address, kind, port, expected, actual)
        assert core.running() and core.child.pid == pid
        server.sync('check')

    verify(True)
    print('PASS: IPv4 and IPv6 TCP/UDP via Xray, kernel WireGuard and the simulated WARP interface')
    gateway.sync('disconnect')
    verify(False)
    print('PASS: no protected packets leaked after interface removal, WAN and Direct stayed live')
    attach('replace')
    verify(False)
    gateway.sync('open')
    verify(True)
    print('PASS: a same-name replacement needs fresh authorization before traffic resumes')
    gateway.sync('close')
    verify(False)
    gateway.sync('open')
    verify(True)
    print('PASS: fresh interface, explicit forwarding shutdown and recovery on the original Xray PID')


if __name__ == '__main__':
    if (not __debug__ or sys.platform != 'linux' or os.geteuid() != 0
            or os.getenv('GITHUB_ACTIONS') != 'true' or os.getenv('NODAL_TEST_RUNNER') != 'github-hosted'):
        raise SystemExit('Only run under sudo on a GitHub-hosted Linux runner with assertions enabled.')
    os.umask(0o077)
    if len(sys.argv) == 2:
        os.execvp('unshare', isolated('client', Path(sys.argv[1]).resolve()))
    _, role, path = sys.argv
    require_isolation()
    with ExitStack() as stack:
        if role == 'client':
            client(path, stack)
        elif role == 'gateway':
            gateway_worker(Path(path))
        elif role == 'origin':
            origin(stack)
        else:
            raise SystemExit('Unknown test role')

"""Check WARP routing through the packaged Xray and a loopback-only SOCKS5 relay."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import http.client
import http.server
from pathlib import Path
import shutil
import socket
import socketserver
import sys
import tempfile
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from diagnostics import observe
from engine import Core, Store
from real_core import free
from routing_core import LOCAL

WARP = (LOCAL, 40000)
RELAY_IP = '127.0.0.2'


class Origin(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/health':
            self.send_response(204)
            self.end_headers()
            return
        peer = self.client_address[0]
        self.server.hits.append(peer)
        if self.path == '/hold' and not self.server.release.wait(15):
            return
        self.send_response(200)
        self.send_header('Content-Length', str(len(peer)))
        self.end_headers()
        self.wfile.write(peer.encode())

    def log_message(self, *args):
        pass


class Relay(socketserver.StreamRequestHandler):
    """Accept unauthenticated SOCKS5 CONNECT only to the disposable HTTP servers."""
    timeout = 5

    def handle(self):
        version, count = self.rfile.read(2)
        if version != 5 or 0 not in self.rfile.read(count):
            self.wfile.write(b'\x05\xff')
            return
        self.wfile.write(b'\x05\x00')
        if self.rfile.read(3) != b'\x05\x01\x00':
            return
        kind = self.rfile.read(1)
        if kind == b'\x01':
            address = socket.inet_ntoa(self.rfile.read(4))
        elif kind == b'\x03':
            address = self.rfile.read(self.rfile.read(1)[0]).decode('ascii')
        else:
            return
        port = int.from_bytes(self.rfile.read(2), 'big')
        if address != LOCAL or port not in self.server.ports or self.server.down.is_set():
            self.server.refused.append((address, port))
            self.wfile.write(b'\x05\x05\x00\x01' + bytes(6))
            return
        # Linux routes 127/8 locally. The origin can identify the real path
        # from the peer address without relying on Xray's logs or counters.
        with socket.create_connection((LOCAL, port), timeout=4, source_address=(RELAY_IP, 0)) as upstream:
            upstream.settimeout(18)
            self.wfile.write(b'\x05\x00\x00\x01' + bytes(6))
            # Each fixture connection carries one bodyless request and an HTTP/1.0 response.
            while line := self.rfile.readline(8192):
                upstream.sendall(line)
                if line == b'\r\n':
                    break
            with upstream.makefile('rb') as response:
                shutil.copyfileobj(response, self.wfile)


class Proxy(socketserver.ThreadingTCPServer):
    request_queue_size = 128
    allow_reuse_address = True
    daemon_threads = True


class OriginServer(http.server.ThreadingHTTPServer):
    request_queue_size = 128


def live(binary, stack):
    def start(server, **attrs):
        stack.enter_context(server)
        vars(server).update(attrs)
        threading.Thread(target=server.serve_forever, args=(.05,), daemon=True).start()
        stack.callback(server.shutdown)
        return server

    def start_proxy(ports):
        return start(Proxy(WARP, Relay), down=threading.Event(), ports=ports, refused=[])

    proxy = start_proxy(set())
    selected, pooled, other = [start(OriginServer((LOCAL, 0), Origin), hits=[])
                               for _ in range(3)]
    proxy.ports.update(s.server_port for s in (selected, pooled, other))
    directory = stack.enter_context(tempfile.TemporaryDirectory())
    core = Core(binary, directory, free())
    stack.callback(core.stop)
    store = Store(directory, core)
    port = free()

    def apply(config):
        # Exempt only the isolated origins from the private-address guard.
        # Keep the generated default, route order, pool and SOCKS settings.
        guard = config['routing']['rules'][0]
        assert guard['outboundTag'] == 'deny' and '127.0.0.0/8' in guard['ip']
        guard['ip'] = [network for network in guard['ip'] if network != '127.0.0.0/8']
        direct = config['outbounds'][0]
        assert (direct['tag'], direct['protocol']) == ('internet', 'freedom')
        direct['settings']['finalRules'] = [
            dict(action='allow', ip=[LOCAL], network='tcp', port=','.join(map(str, proxy.ports))),
            dict(action='block', ip=['0.0.0.0/0', '::/0'])]
        config['inbounds'] = [dict(tag='fixture', protocol='http', port=port, listen=LOCAL, settings={})]
        return core.apply(config)

    def request(target, path='/traffic'):
        conn = http.client.HTTPConnection(LOCAL, port, timeout=20)
        conn.set_tunnel(LOCAL, target.server_port)
        try:
            conn.request('GET', path)
            response = conn.getresponse()
            assert response.status == 200, response.status
            return response.read().decode()
        except (http.client.RemoteDisconnected, ConnectionResetError):
            return None
        finally:
            conn.close()

    def check(target, expected):
        before = len(target.hits)
        peer = request(target)
        assert peer == expected, (target.server_port, expected, peer)
        assert target.hits[before:] == ([] if expected is None else [expected]), target.hits

    def wait_health(alive):
        deadline = time.monotonic() + 6
        while True:
            report = list(observe(core.socket_path))
            if [(row[0], row[2]) for row in report] == [('warp', alive)]:
                return
            assert time.monotonic() < deadline, (alive, report, proxy.refused)
            time.sleep(.05)

    apply(store.config(store.data))
    check(selected, LOCAL)
    store.data['routing'] = dict(
        outbounds=[dict(tag='warp', protocol='warp')],
        balancers=[dict(tag='pool', selector=['warp'], strategy='roundRobin', fallbackTag='internet')],
        rules=[dict(network='tcp', port=str(selected.server_port), outboundTag='warp'),
               dict(network='tcp', port=str(pooled.server_port), balancerTag='pool')])
    config = store.config(store.data)
    warp = next(item for item in config['outbounds'] if item['tag'] == 'warp')
    assert warp['protocol'] == 'socks' and warp['settings']['servers'] == [dict(address=LOCAL, port=40000)]
    config['observatory'].update(probeURL=f'http://{LOCAL}:{pooled.server_port}/health',
                                 probeInterval='200ms')
    apply(config)
    wait_health(True)
    check(selected, RELAY_IP)
    check(pooled, RELAY_IP)
    check(other, LOCAL)
    print('PASS: default direct, selected TCP through WARP SOCKS5 and unmatched direct traffic')

    proxy.down.set()
    wait_health(False)
    check(selected, None)
    assert (LOCAL, selected.server_port) in proxy.refused, proxy.refused
    check(pooled, LOCAL)
    check(other, LOCAL)
    proxy.down.clear()
    wait_health(True)
    check(selected, RELAY_IP)
    check(pooled, RELAY_IP)
    print('PASS: WARP refusal fails closed, explicit direct fallback and monitored recovery')

    # Start with fresh guard counters and no pool or background observatory probes.
    core.stop()
    store.data['routing'] = dict(
        outbounds=[dict(tag='warp', protocol='warp')],
        warpSettings=dict(limit=4, privacy=True, recovery=True),
        rules=[dict(network='tcp', port=str(selected.server_port), outboundTag='warp')])
    apply(store.config(store.data))
    guard = core.warp_guard
    from json import loads
    live_endpoint=loads(core.file.read_bytes())['outbounds'][-1]['settings']['servers'][0]
    assert live_endpoint == guard.endpoint() and live_endpoint['port']!=40000
    assert store.routes.view(store)['warpGuard']['limit']==4
    selected.hits.clear()
    selected.release = threading.Event()

    def wait_guard(ready):
        deadline = time.monotonic() + 6
        while True:
            stats = guard.snapshot()
            if ready(stats):
                return stats
            assert time.monotonic() < deadline, (stats, selected.hits)
            time.sleep(.01)

    # Hold four real responses open. The fifth request must reach the guard
    # without reaching the origin, while an unrelated request can still finish.
    with ThreadPoolExecutor(max_workers=5) as clients:
        try:
            held = [clients.submit(request, selected, '/hold') for _ in range(4)]
            wait_guard(lambda s: s['active'] == 4 and len(selected.hits) == 4)
            excess = clients.submit(request, selected)
            stats = wait_guard(lambda s: s['queued'] or s['rejected'])
            assert stats['limit'] == stats['active'] == stats['peak'] == 4, stats
            check(other, LOCAL)
            assert selected.hits == [RELAY_IP] * 4, selected.hits
        finally:
            selected.release.set()
        assert [f.result() for f in held] == [RELAY_IP] * 4
        # Xray can retry a rejected connection after a slot becomes available.
        peer = excess.result()
        assert peer in (None, RELAY_IP), peer
        assert selected.hits == [RELAY_IP] * (4 if peer is None else 5), selected.hits
    stats = wait_guard(lambda s: not s['active'] and not s['queued'])
    assert stats['peak'] == 4, stats
    assert peer == RELAY_IP or stats['rejected'], stats
    print('PASS: four concurrent WARP tunnels, bounded overflow and independent direct traffic')

    # Migrate the stock cap, then retune while 48 HTTP responses are open.
    selected.release.clear()
    selected.hits.clear()
    settings = store.data['routing']['warpSettings']
    settings['limit'] = 32
    pid = core.child.pid
    assert apply(store.config(store.data)) == 'live'
    assert core.warp_guard is guard and core.child.pid == pid
    assert guard.snapshot()['burstLimit'] == 48
    before = guard.snapshot()['rejected']
    with ThreadPoolExecutor(max_workers=48) as clients:
        try:
            held = [clients.submit(request, selected, '/hold') for _ in range(32)]
            wait_guard(lambda s: s['active']==32 and len(selected.hits)==32)
            held.extend(clients.submit(request, selected, '/hold') for _ in range(16))
            stats = wait_guard(lambda s: s['active']==48 and len(selected.hits)==48)
            assert stats['rejected']==before and stats['peak']==48, stats
            settings['burstLimit'] = 40
            assert apply(store.config(store.data)) == 'live'
            assert core.warp_guard is guard and core.child.pid == pid
            assert guard.snapshot()['active']==48 and guard.snapshot()['burstLimit']==40
            check(other, LOCAL)
        finally:
            selected.release.set()
        assert [future.result() for future in held]==[RELAY_IP]*48
    stats = wait_guard(lambda s: not s['active'] and not s['queued'])
    assert stats['rejected']==before and selected.hits==[RELAY_IP]*48
    print('PASS: 32 to 48 WARP streams, zero new rejections, live tuning, all 48 completed on one Xray PID')

    # A single pending client recovers across an actual loopback listener loss.
    proxy.shutdown()
    proxy.server_close()
    with ThreadPoolExecutor(max_workers=1) as clients:
        pending = clients.submit(request, selected)
        wait_guard(lambda s: s['disconnects']>stats['disconnects'] and s['queued'])
        proxy = start_proxy(proxy.ports)
        assert pending.result(timeout=5)==RELAY_IP
    stats = wait_guard(lambda s: not s['active'] and not s['queued'])
    assert stats['rejected']==before and stats['recoveries'] and stats['retries'], stats
    assert selected.hits==[RELAY_IP]*49
    print('PASS: pending Xray request survives proxy restart without a direct exit')

    # Disappear at the TCP layer, unlike the per-destination SOCKS refusal above.
    proxy.shutdown()
    proxy.server_close()
    check(selected, None)
    check(other, LOCAL)
    assert guard.snapshot()['disconnects'] > stats['disconnects'], guard.snapshot()
    start_proxy(proxy.ports)
    deadline = time.monotonic() + 5
    while (peer := request(selected)) is None:
        assert time.monotonic() < deadline, guard.snapshot()
        time.sleep(.1)
    assert peer == RELAY_IP and set(selected.hits) == {RELAY_IP}, selected.hits
    print('PASS: WARP listener loss and automatic recovery without direct leakage')


if __name__ == '__main__':
    with ExitStack() as stack:
        live(sys.argv[1], stack)

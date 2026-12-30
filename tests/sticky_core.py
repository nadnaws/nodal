"""Exercise sticky overrides and real traffic with the packaged Xray, offline."""
from contextlib import ExitStack
import http.client
import http.server
from pathlib import Path
import sys
import tempfile
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from diagnostics import observe
from engine import Core, Store
from real_core import free
from routing_core import LOCAL, Origin
from sticky import StickyRouter


class Probe(Origin):
    def do_GET(self):
        if self.path == '/health':
            time.sleep(self.server.delay)
        super().do_GET()


def live(binary, stack):
    def endpoint(tag, delay):
        server = stack.enter_context(http.server.ThreadingHTTPServer((LOCAL, 0), Probe))
        server.name = tag.encode()
        server.delay = delay
        server.healthy = threading.Event()
        server.healthy.set()
        threading.Thread(target=server.serve_forever, args=(.05,), daemon=True).start()
        stack.callback(server.shutdown)
        return server

    north, south = endpoint('north', .005), endpoint('south', .09)
    targets = {'north': north, 'south': south}
    directory = stack.enter_context(tempfile.TemporaryDirectory())
    core = Core(binary, directory, free())
    stack.callback(core.stop)
    store = Store(directory, core)
    store.data['routing'] = dict(
        outbounds=[dict(protocol='freedom', tag=tag) for tag in targets],
        balancers=[dict(tag='pool', strategy='sticky', selector=list(targets))],
        rules=[dict(network='tcp', balancerTag='pool')])
    config = store.config(store.data)
    config['observatory'].update(probeURL=f'http://{LOCAL}:{north.server_port}/health',
                                 probeInterval='200ms')
    # Only these isolated fixtures can dial loopback. Keep the compiled pool,
    # route and private RPC listener. No DNS queries or external destinations.
    config['routing']['rules'].pop(0)
    for outbound in config['outbounds']:
        if outbound['tag'] in targets:
            port = targets[outbound['tag']].server_port
            outbound['settings'].update(redirect=f'{LOCAL}:{port}', finalRules=[
                dict(action='allow', ip=[LOCAL], network='tcp', port=str(port)),
                dict(action='block', ip=['0.0.0.0/0', '::/0'])])
    port = free()
    config['inbounds'] = [dict(tag='fixture', protocol='tunnel', port=port, listen=LOCAL,
                               settings=dict(address=LOCAL, port=north.server_port, network='tcp'))]
    core.apply(config)
    router = StickyRouter()

    def report(first, both=True):
        deadline = time.monotonic() + 6
        while True:
            events = list(observe(core.socket_path))
            up = {tag: ms for tag, stamp, alive, ms in events if alive}
            if len(events) == 2 and len(up) == (2 if both else 1) and min(up, key=up.get) == first:
                return events
            assert time.monotonic() < deadline, (first, both, events)
            time.sleep(.05)

    def check(events, selected, expected):
        router.update(store, core.child, config, events)
        assert router.view(store)[0]['selected'] == selected, (router.view(store), events)
        conn = http.client.HTTPConnection(LOCAL, port, timeout=3)
        try:
            conn.request('GET', '/traffic')
            answer = conn.getresponse().read()
            assert answer == expected.encode(), (events, selected, answer)
        finally:
            conn.close()

    check(report('north'), 'north', 'north')
    north.delay, south.delay = .09, .005
    check(report('south'), 'north', 'north')
    north.healthy.clear()
    check(report('south', False), 'south', 'south')
    north.delay, south.delay = .005, .09
    north.healthy.set()
    check(report('north'), 'south', 'south')
    check(None, '', 'north')
    assert not list(Path(directory).glob('.????????'))
    print('PASS: sticky selection, cooldown, failover, recovery and release to native leastPing')


if __name__ == '__main__':
    with ExitStack() as stack:
        live(sys.argv[1], stack)

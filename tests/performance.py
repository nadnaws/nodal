"""Linux loopback smoke test. Use --baseline with the 0.5.1 checkout.

Rates describe a synthetic, warmed VLESS/TCP/TLS connection on this machine.
Only correctness is gated. CPU and RSS refer to the server Xray process alone.
"""
import argparse
import json
import os
from pathlib import Path
import select
import socket
import ssl
import statistics
import subprocess
import sys
import tempfile
from contextlib import ExitStack
from time import perf_counter
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import Core, Invalid, Store
from real_core import free

HOST = '127.0.0.1'
TIMEOUT = 6


class LoopbackStore(Store):
    """Keep the same restricted test destination for every Store.change()."""
    def config(self, state):
        cfg = super().config(state)
        cfg['routing']['rules'] = []
        cfg['outbounds'] = [dict(protocol='freedom', tag='fixture', settings=dict(finalRules=[
            dict(action='allow', ip=[HOST + '/32'], port=self.destination),
            dict(action='block', ip=['0.0.0.0/0', '::/0'])]))]
        return cfg


def receive(sock, expected):
    data = bytearray()
    while len(data) < len(expected):
        chunk = sock.recv(len(expected) - len(data))
        if not chunk:
            raise EOFError('Stream closed before the complete payload arrived')
        data.extend(chunk)
    assert data == expected, 'Corrupt loopback payload'


def exchange(stream, payload):
    source, dest = stream
    source.sendall(payload)
    receive(dest, payload)
    dest.sendall(payload)
    receive(source, payload)


def cpu_seconds(pid):
    # /proc/<pid>/stat fields 14 and 15, including all server threads.
    fields = Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()
    return (int(fields[11]) + int(fields[12])) / os.sysconf('SC_CLK_TCK')


def measure(stream, pid):
    source, dest = stream
    rtts = []
    for i in range(32):
        start = perf_counter()
        exchange(stream, bytes([i]) * 32)
        rtts.append((perf_counter() - start) * 1000)

    # Fixed-size one-way upload. Drain each block before advancing to bound memory.
    block = bytes(range(256)) * 128
    count = 1024
    cpu = cpu_seconds(pid)
    start = perf_counter()
    for _ in range(count):
        source.sendall(block)
        receive(dest, block)
    elapsed = perf_counter() - start
    used = cpu_seconds(pid) - cpu
    status = Path(f'/proc/{pid}/status').read_text().splitlines()
    rss = next(int(line.split()[1]) for line in status if line.startswith('VmRSS:'))
    size = count * len(block)
    return dict(upload_bytes=size, upload_ms=round(1000 * elapsed, 2),
                upload_mbps=round(size * 8 / elapsed / 1e6, 2),
                median_rtt_ms=round(statistics.median(rtts), 3),
                server_cpu_ms=round(used * 1000), server_cpu_pct=round(100 * used / elapsed, 1),
                server_rss_mib=round(rss / 1024, 2))


def session_reused(port, certificate):
    # Python 3.10's SSLSession API targets TLS 1.2. Constrain only this probe.
    # Native Xray clients below still negotiate their normal TLS version.
    ctx = ssl.create_default_context(cafile=str(certificate))
    ctx.minimum_version = ctx.maximum_version = ssl.TLSVersion.TLSv1_2
    ctx.set_alpn_protocols(['http/1.1'])
    with ExitStack() as sockets:
        def handshake(session=None):
            raw = sockets.enter_context(socket.create_connection((HOST, port), timeout=TIMEOUT))
            return sockets.enter_context(ctx.wrap_socket(raw, server_hostname='localhost', session=session))

        first = handshake()
        assert first.version() == 'TLSv1.2' and not first.session_reused
        return handshake(first.session).session_reused


def xray_client_reuse(core, local, folder):
    # Use a disposable TLS endpoint to observe the real client's second handshake.
    # Only the remote port changes. The VLESS payload is discarded, never logged.
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_3
    context.load_cert_chain(folder / 'fullchain.pem', folder / 'privkey.pem')
    context.set_alpn_protocols(['http/1.1'])
    observations = []
    with socket.socket() as listener:
        listener.bind((HOST, 0))
        listener.listen()
        listener.settimeout(TIMEOUT)
        config = json.loads(json.dumps(core.applied))
        config['outbounds'][0]['settings']['port'] = listener.getsockname()[1]
        core.apply(config)
        for _ in range(2):
            with socket.create_connection((HOST, local), timeout=TIMEOUT) as src:
                src.sendall(b'probe')
                with listener.accept()[0] as conn:
                    conn.settimeout(TIMEOUT)
                    with context.wrap_socket(conn, server_side=True) as tls:
                        observations.append(tls.session_reused)
                        assert tls.recv(65536), 'Expected a request after verified TLS'
                # Wait until Xray reads the ticket and sees the fixture close.
                try:
                    assert not src.recv(1)
                except ConnectionResetError:
                    pass
        # The Go TLS selection must still fail closed on an SNI mismatch.
        if observations[1]:
            wrong = json.loads(json.dumps(config))
            wrong['outbounds'][0]['streamSettings']['tlsSettings']['serverName'] = 'wrong.invalid'
            core.apply(wrong)
            with socket.create_connection((HOST, local), timeout=TIMEOUT) as src:
                src.sendall(b'probe')
                with listener.accept()[0] as conn:
                    conn.settimeout(TIMEOUT)
                    try:
                        with context.wrap_socket(conn, server_side=True):
                            raise AssertionError('Client accepted the wrong TLS identity')
                    except ssl.SSLError as error:
                        assert 'CERTIFICATE' in str(error).upper(), str(error)
    assert observations[0] is False
    return observations[1]


def compare_open_times(connect, normal, enabled):
    # Alternate the order within each pair. Time through the first verified
    # reply over a fresh VLESS connection, excluding process startup and close.
    samples = {'default': [], 'opt_in': []}
    modes = [('default', normal), ('opt_in', enabled)]
    count = 16
    for i in range(count + 2):
        for name, local in modes:
            with ExitStack() as sockets:
                started = perf_counter()
                connect(local, sockets)
                elapsed = (perf_counter() - started) * 1000
            if i >= 2:
                samples[name].append(elapsed)
        modes.reverse()
    return dict(vless_open_count_per_mode=count,
                vless_open_default_median_ms=round(statistics.median(samples['default']), 3),
                vless_open_opt_in_median_ms=round(statistics.median(samples['opt_in']), 3))


def run(binary, folder, baseline, stack):
    subprocess.run(['openssl', 'req', '-new', '-x509', '-newkey', 'rsa:2048', '-nodes',
                    '-days', '1', '-subj', '/CN=localhost', '-addext', 'subjectAltName=DNS:localhost',
                    '-keyout', str(folder / 'privkey.pem'), '-out', str(folder / 'fullchain.pem')],
                   capture_output=True, check=True, timeout=15)
    stack.enter_context(patch.dict(os.environ, SSL_CERT_FILE=str(folder / 'fullchain.pem')))
    sink = stack.enter_context(socket.socket())
    sink.bind((HOST, 0))
    sink.listen()
    sink.settimeout(TIMEOUT)
    used = {8765, 18765, sink.getsockname()[1]}

    def port():
        while True:
            p = free()
            if p not in used:
                used.add(p)
                return p

    server = Core(binary, folder, port())
    stack.callback(server.stop)
    store = LoopbackStore(folder, server, 'localhost', folder, port())
    store.destination = sink.getsockname()[1]

    def change(action, **params):
        return store.change(dict(action=action, confirmed=True, revision=store.data['revision'], **params))

    def client(user, resumption=False):
        config = json.loads(store.subscription(user['token'], 'xray'))
        outbound = config['outbounds'][0]
        assert outbound['protocol'] == 'vless'
        outbound['settings']['address'] = HOST
        settings = outbound['streamSettings']
        assert settings['network'] == 'tcp' and settings['security'] == 'tls'
        tls = settings['tlsSettings']
        assert tls['serverName'] == 'localhost' and not tls.get('allowInsecure')
        assert tls.get('enableSessionResumption', False) is resumption
        tls['useSystemCA'] = True
        path = folder / user['id']
        path.mkdir(mode=0o700)
        core = Core(binary, path, port())
        stack.callback(core.stop)
        local = port()
        config.update(api=dict(tag='metrics', listen=getattr(core, 'api_listen', core.addr),
                               services=['StatsService']), stats={},
                      inbounds=[dict(listen=HOST, port=local, protocol='tunnel',
                                     settings=dict(address=HOST, port=store.destination, network='tcp'))])
        core.apply(config)
        return core, local

    def connect(local, sockets=stack):
        source = sockets.enter_context(socket.create_connection((HOST, local), timeout=TIMEOUT))
        source.sendall(b'open')
        dest = sockets.enter_context(sink.accept()[0])
        dest.settimeout(TIMEOUT)
        receive(dest, b'open')
        dest.sendall(b'ready')
        receive(source, b'ready')
        return source, dest

    row = change('quick-create', name='Loopback', clientName='Persistent', port=port())
    first, local = client(store.data['items'][0]['clients'][0])
    stream = connect(local)
    pids = [server.child.pid]
    result = measure(stream, pids[0])
    # Include the parent + reaped processes to capture CLI spawn overhead.
    import resource
    def cpu():
        return sum(sum(resource.getrusage(who)[:2]) for who in
                   (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN))
    store.collect()
    started, used_cpu = perf_counter(), cpu()
    for _ in range(20):
        store.collect()
    result.update(sample_cpu_ms=round((cpu()-used_cpu)*1000, 2),
                  sample_wall_ms=round((perf_counter()-started)*1000, 2),
                  sample_count=20, backend='cli' if baseline else server.counters.backend)
    if not baseline:
        import telemetry
        if telemetry.grpc is not None:
            assert result['backend']=='grpc', 'gRPC telemetry is installed but unavailable'

    def update(label, action, **params):
        nonlocal stream
        start = perf_counter()
        saved = change(action, **params)
        result[label + '_ms'] = round(1000 * (perf_counter() - start), 2)
        assert server.running() and first.running()
        pids.append(server.child.pid)
        assert (pids[-1] != pids[-2]) == baseline, f'Unexpected PID change during {label}: {pids}'
        if not baseline:
            assert saved.get('activation') == 'live', f'Missing live activation during {label}'
        try:
            exchange(stream, label.encode())
            result[label + '_continuous'] = True
        except (EOFError, OSError):
            if not baseline:
                raise
            result[label + '_continuous'] = False
            for sock in stream:
                sock.close()
            stream = connect(local)
        return saved

    update('add', 'new-client', id=row['id'], name='Temporary', enabled=True, expiry=0, limit=0)
    guest = store.data['items'][0]['clients'][-1]
    second, other = client(guest)
    guest_stream = connect(other)
    exchange(guest_stream, b'added')
    for sock in guest_stream:
        sock.close()
    update('remove', 'delete-client', id=row['id'], client=guest['id'])

    # The unchanged guest process must still accept local TCP while its stale
    # credentials fail to open a fresh connection to the destination.
    with socket.create_connection((HOST, other), timeout=TIMEOUT) as stale:
        stale.sendall(b'revoked')
        ready, _, _ = select.select([sink, stale], [], [], TIMEOUT)
        assert sink not in ready, 'Removed client reached the destination'
        assert stale in ready, 'Revocation check timed out without a rejection'
        try:
            assert not stale.recv(1), 'Removed client received a response'
        except ConnectionResetError:
            pass
    assert second.running() and first.running() and server.running()
    exchange(stream, b'still active')
    result.update(baseline=baseline, server_pids=pids, added_client=True, revoked_client=True)
    if not baseline:
        # A busy port must leave the running listener and saved configuration alone.
        new_port = port()
        with socket.socket() as busy:
            busy.bind((HOST, new_port))
            busy.listen()
            revision = store.data['revision']
            runtime = server.file.read_bytes()
            try:
                change('quick-create', name='Busy', port=new_port)
                raise AssertionError('Accepted an occupied port')
            except Invalid as error:
                assert error.code == 503
            assert store.data['revision'] == revision and len(store.data['items']) == 1
            assert json.loads(store.path.read_bytes())['revision'] == revision
            assert server.file.read_bytes() == runtime and len(server.applied['inbounds']) == 1
            assert server.running() and server.child.pid == pids[-1]
            exchange(stream, b'busy port rejected')
            result['busy_port_continuous'] = True

        opt = update('listener', 'quick-create', name='Resumption', clientName='Opt-in', port=new_port,
                     protocol='vless', network='tcp', sessionResumption=True)
        assert json.loads(server.file.read_bytes()) == server.applied
        enabled_row = next(item for item in store.data['items'] if item['id'] == opt['id'])
        enabled_core, enabled_port = client(enabled_row['clients'][0], resumption=True)
        with ExitStack() as sockets:
            exchange(connect(enabled_port, sockets), b'new listener')
            exchange(stream, b'original listener')
        for sock in stream:
            sock.close()
        result['tls_probe_version'] = 'TLSv1.2'
        for name, listener, expected in [('default', row, False), ('opt_in', opt, True)]:
            inbound = next(item for item in server.applied['inbounds'] if item['tag'] == listener['id'])
            tls = inbound['streamSettings']['tlsSettings']
            assert tls.get('enableSessionResumption', False) is expected
            reused = session_reused(listener['port'], folder / 'fullchain.pem')
            assert reused is expected, f'Unexpected TLS session reuse for {name}: {reused}'
            result['tls_reused_' + name] = reused
        result.update(compare_open_times(connect, local, enabled_port))
        for name, core, entry, expected in [('default', first, local, False),
                                            ('opt_in', enabled_core, enabled_port, True)]:
            reused = xray_client_reuse(core, entry, folder)
            assert reused is expected, f'Unexpected Xray TLS 1.3 reuse for {name}: {reused}'
            result['xray_tls13_reused_' + name] = reused
        assert first.running() and enabled_core.running() and server.running()
    print(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary')
    parser.add_argument('--baseline', action='store_true', help='expect 0.5.1 server restarts')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp, ExitStack() as resources:
        run(args.binary, Path(tmp), args.baseline, resources)

"""Offline health checks. All real network traffic stays on loopback."""
import http.client
import http.server
import socket
import socketserver
import ssl
import struct
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import diagnostics
import health
from engine import Invalid


def record(payload=b'\x5d\xb8\xd8\x22', owner=b'\xc0\x0c', kind=1):
    return owner + struct.pack('!HHIH', kind, 1, 60, len(payload)) + payload


def answer(query, records):
    return query[:2] + struct.pack('!5H', 0x8180, 1, len(records), 0, 0) + query[12:] + b''.join(records)


class Resolver(socketserver.BaseRequestHandler):
    def handle(self):
        data, sock = self.request
        sock.sendto(answer(data, self.server.records), self.client_address)


class SecureEndpoint(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_HEAD(self):
        self.server.seen.append((self.command, self.headers['Host'], self.path))
        self.send_response(204)
        self.end_headers()

    def do_POST(self):
        self.server.seen.append((self.command, self.headers['Host'], self.path))
        query = self.rfile.read(int(self.headers['Content-Length']))
        self.send_response(200)
        self.send_header('Content-Type', 'application/dns-message')
        self.end_headers()
        self.wfile.write(answer(query, [record()]))


class WireTests(unittest.TestCase):
    def serve(self, server):
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, args=(.01,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 1)
        self.addCleanup(server.shutdown)

    def test_udp_and_invalid_answers(self):
        server = socketserver.UDPServer(('127.0.0.1', 0), Resolver)
        self.serve(server)
        connect = socket.socket.connect

        def local(sock, address):
            self.assertEqual(address, ('9.9.9.9', 53))
            connect(sock, server.server_address)

        with patch.object(socket.socket, 'connect', local):
            alias = b'\x03www\xc0\x0c'
            for valid in ([record()], [record(alias, kind=5), record(owner=alias)]):
                server.records = valid
                latency, tcp, tls = health._measure('dns', '9.9.9.9')
                self.assertGreaterEqual(latency, 0)
                self.assertEqual((tcp, tls), (None, None))
            for bad in ([b'answer'], [record()[:-1]], [record(owner=b'\xc0\x1d')],
                        [record(kind=28)], [record(owner=alias)], [record(b'\0'*4)],
                        [record(b'\x7f\0\0\1')], [record(b'\xe0\0\0\1')],
                        [record(), record(b'\x0a\0\0\1')], [record(), b'broken']):
                server.records = bad
                self.assertEqual(health._measure('dns', '9.9.9.9'), health.FAILED, bad)

    def test_verified_tls_head_and_doh(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        cert, key = (str(Path(temp.name)/name) for name in ('cert.pem', 'key.pem'))
        subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '1',
                        '-subj', '/CN=one.one.one.one', '-addext', 'subjectAltName=DNS:one.one.one.one,IP:1.1.1.1',
                        '-keyout', key, '-out', cert], capture_output=True, check=True)
        server = http.server.HTTPServer(('127.0.0.1', 0), SecureEndpoint)
        server.seen = []
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, key)
        server.socket = context.wrap_socket(server.socket, server_side=True)
        self.serve(server)
        # Override only curl's destination socket. Host, SNI and certificate checks stay intact.
        local = [*diagnostics.CURL, '--connect-to', '::127.0.0.1:' + str(server.server_port)]
        with patch.object(diagnostics, 'CURL', local):
            self.assertEqual(health._measure('paths', '1.1.1.1'), health.FAILED)
        with patch.object(diagnostics, 'CURL', [*local, '--cacert', cert]):
            latency, tcp, tls = health._measure('paths', '1.1.1.1')
            self.assertGreaterEqual(latency, tcp)
            self.assertGreater(tls, 0)

        create = socket.create_connection
        def redirect(address, *args, **kwargs):
            self.assertEqual(address, ('1.1.1.1', 443))
            return create(server.server_address, *args, **kwargs)

        trust = ssl.create_default_context(cafile=cert)
        with patch.object(socket, 'create_connection', redirect), patch.object(ssl, '_create_default_https_context', return_value=trust):
            self.assertIsNotNone(health._measure('dns', health.HTTPS_DNS[0])[0])
        self.assertEqual(server.seen, [('HEAD', 'one.one.one.one', '/'), ('POST', '1.1.1.1', '/dns-query')])

        class IPv6Server(http.server.HTTPServer):
            address_family = socket.AF_INET6

        with self.subTest(family='IPv6'):
            try:
                v6 = IPv6Server(('::1', 0), SecureEndpoint)
            except OSError:
                self.skipTest('IPv6 loopback unavailable')
            v6.seen = []
            v6.socket = context.wrap_socket(v6.socket, server_side=True)
            self.serve(v6)
            local = [*diagnostics.CURL, '--connect-to', '::[::1]:' + str(v6.server_port), '--cacert', cert]
            with patch.object(diagnostics, 'CURL', local):
                self.assertIsNotNone(health._measure('paths', health.PATHS[1])[0])
            self.assertEqual(v6.seen, [('HEAD', 'one.one.one.one', '/')])

    def test_pinned_ipv6_and_incremental_timings(self):
        with patch.object(subprocess, 'run', return_value=Mock(stdout=b'301 0.001 0.005 0.013 0.020')) as run:
            self.assertEqual(health._measure('paths', health.PATHS[1]), (20, 4, 8))
            args = run.call_args.args[0]
            self.assertIn('--ipv6', args)
            self.assertIn('one.one.one.one:443:[2606:4700:4700::1111]', args)
            self.assertNotIn('--insecure', args)
            self.assertNotIn('--location', args)
            self.assertTrue(run.call_args.kwargs['check'])
            for bad in (b'403 0 1 2 3', b'200 0 1 0 2', b'200 0 1 2 nan', b'200'):
                run.return_value.stdout = bad
                self.assertEqual(health._measure('paths', health.PATHS[1]), health.FAILED)


class AdaptiveDnsTests(unittest.TestCase):
    def setUp(self):
        self.health = health.Health()
        self.addCleanup(self.health._pool.shutdown)
        self.a, self.b, self.c = '1.1.1.1', '8.8.8.8', '9.9.9.9'
        self.cfg = dict(dns=[self.a, self.b], adaptiveDns=True)
        clock = patch('health.time.monotonic', return_value=100)
        self.now = clock.start()
        self.addCleanup(clock.stop)
        self.health._probe = Mock(side_effect=lambda targets, deadline: {
            key: (self.values.get(key[1]), None, None) for key in targets})

    def sample(self, *latencies):
        self.now.return_value += 5
        self.values = dict(zip(self.cfg['dns'], latencies))
        self.values[self.c] = 0.1  # Domain-only resolver must never enter the defaults.
        return self.health.run(self.cfg).get('adaptiveDns')

    def test_opt_in_freshness_and_immutable_proposal(self):
        self.health.tick(self.cfg)
        self.health._probe.assert_not_called()
        self.cfg.pop('adaptiveDns')
        self.assertIsNone(self.sample(90, 10))
        self.cfg['adaptiveDns'] = True
        self.assertEqual(self.sample(90, 10)['order'], [self.a, self.b])
        suggestion = self.sample(90, 10)
        self.assertEqual(suggestion['current'], [self.a, self.b])
        self.assertEqual(suggestion['order'], [self.b, self.a])
        suggestion['current'].clear()
        suggestion['order'].clear()
        self.assertEqual(self.cfg['dns'], [self.a, self.b])
        self.assertEqual(self.health.view()['adaptiveDns']['order'], [self.b, self.a])
        self.now.return_value += 901
        self.assertEqual(self.health.view()['adaptiveDns']['order'], [self.a, self.b])
        self.assertEqual(self.sample(90, 10)['order'], [self.a, self.b])
        self.assertNotIn('adaptiveDns', self.health.view(dict(self.cfg, adaptiveDns=False)))

    def test_margin_jitter_and_single_outlier(self):
        def compare(a, b):
            for pair in zip(a, b):
                proposal = self.sample(*pair)
            return proposal['order']
        self.assertEqual(compare([20]*3, [11]*3), [self.a, self.b])
        self.assertEqual(compare([20]*3, [10]*3), [self.b, self.a])
        self.assertEqual(compare([40]*3, [5, 40, 5]), [self.a, self.b])
        self.assertEqual(compare([5, 300, 5], [20]*3), [self.a, self.b])
        self.assertEqual(compare([40, 41, 40], [10, 11, 10]), [self.b, self.a])

    def test_failed_and_recovering_resolvers(self):
        self.sample(3, 50)
        self.sample(3, 50)
        self.assertEqual(self.sample(None, 50)['order'], [self.a, self.b])
        self.assertEqual(self.sample(None, 50)['order'], [self.b, self.a])
        self.assertEqual(self.sample(3, None)['order'], [self.a, self.b])
        self.assertEqual(self.sample(None, None)['order'], [self.a, self.b])
        self.assertEqual(self.sample(None, 50)['order'], [self.a, self.b])

    def test_only_defaults_and_unchanged_transport_priority(self):
        first, second, _ = health.HTTPS_DNS
        self.cfg.update(dns=[first, self.a, second, self.b], dnsRules=[dict(server=self.c)])
        for _ in range(3):
            proposal = self.sample(95, 40, 50, 5)
        self.assertEqual(proposal['order'], [second, self.b, first, self.a])
        for settings in (dict(dnsFallback=False), dict(dns=[first, self.a]),
                         dict(dns=[self.a, self.b, self.a]), dict(dns=[]),
                         dict(dns=[first, second, health.HTTPS_DNS[2]])):
            cfg = dict(self.cfg, **settings)
            with self.subTest(settings=settings):
                self.assertEqual(self.health.view(cfg)['adaptiveDns']['order'], cfg['dns'])


class HealthTests(unittest.TestCase):
    def setUp(self):
        self.health = health.Health()
        self.addCleanup(self.health._pool.shutdown)
        self.cfg = dict(dns=['9.9.9.9', '9.9.9.9'], dnsRules=[dict(server='9.9.9.9'),
                                                               dict(server=health.HTTPS_DNS[0])])

    @patch('health._measure', return_value=(10, None, None))
    def test_targets_cooldown_and_opt_in(self, measure):
        self.assertEqual(self.health.view(), dict(checkedAt=0, running=False, dns=[], paths=[]))
        with patch('health.time.monotonic', return_value=0) as clock:
            self.health.tick(self.cfg)
            self.health.tick(dict(self.cfg, autoBenchmark=1))
            measure.assert_not_called()
            result = self.health.run(self.cfg)
            self.assertEqual(measure.call_count, 4)
            self.assertGreater(result['checkedAt'], 0)
            self.assertEqual([x['family'] for x in result['paths']], ['IPv4', 'IPv6'])
            self.assertEqual([x['server'] for x in result['dns']], ['9.9.9.9', health.HTTPS_DNS[0]])
            clock.return_value = 4.99
            with self.assertRaises(Invalid) as error:
                self.health.run({})
            self.assertEqual(error.exception.code, 429)
            self.assertEqual(self.health.view(), result)
            self.cfg['autoBenchmark'] = True
            clock.return_value = 299.99
            self.health.tick(self.cfg)
            self.assertEqual(measure.call_count, 4)
            clock.return_value = 300
            self.health.tick(self.cfg)
            self.assertEqual(measure.call_count, 8)
            self.assertFalse(self.health.view({})['dns'])
            self.assertFalse(self.health.view(self.cfg)['dns'])

    @patch('health._measure', return_value=health.FAILED)
    def test_only_saved_public_targets_and_bound(self, measure):
        servers = ['127.0.0.1', '::1', 'https://bad.invalid/', '224.0.0.1', '2606:4700::1',
                   '2606:4700:0::1', *('8.8.8.' + str(i) for i in range(1, 60))]
        rows = self.health.run(dict(dns=servers))['dns']
        self.assertEqual(len(rows), 48)
        self.assertEqual(rows[0]['family'], 'IPv6')
        self.assertEqual(rows[-1]['server'], '8.8.8.47')
        self.assertEqual(measure.call_count, 50)

    def test_history_thresholds_and_recovery(self):
        with patch('health.time.monotonic') as clock, patch('health._measure') as measure:
            def sample(latency):
                clock.return_value += 5
                measure.return_value = (latency, None, None)
                return self.health.run({})['paths'][0]
            clock.return_value = 0
            self.assertFalse(sample(None)['unhealthy'])
            self.assertTrue(sample(None)['unhealthy'])
            self.assertFalse(sample(10)['unhealthy'])
            sample(20)
            row = sample(15)
            self.assertTrue(row['alive'])
            self.assertTrue(row['unhealthy'])
            self.assertEqual((row['meanMs'], row['jitterMs'], row['successPct']), (15, 7.5, 60))
            for _ in range(5):
                row = sample(15)
            self.assertEqual(row['successPct'], 80)
            self.assertFalse(row['unhealthy'])
            for _ in range(4):
                row = sample(15)
            self.assertEqual(row['successPct'], 100)
            self.assertEqual(len(row['history']), 12)
            row['history'].clear()
            self.assertEqual(len(self.health.view()['paths'][0]['history']), 12)
            sample(None)
            self.assertEqual(sample(70)['jitterMs'], 0)

    def test_overlap_deadline_and_removal_during_run(self):
        start, release = threading.Event(), threading.Event()
        def probe(kind, server):
            if kind == 'dns':
                start.set()
                release.wait(3)
            return (15, None, None)
        with patch('health._measure', probe), patch.object(health, 'DEADLINE', .3):
            thread = threading.Thread(target=self.health.run, args=(self.cfg,))
            thread.start()
            try:
                self.assertTrue(start.wait(1))
                self.assertTrue(self.health.view()['running'])
                with self.assertRaises(Invalid) as error:
                    self.health.run(self.cfg)
                self.assertEqual(error.exception.code, 429)
                self.health.view(dict(dns=['9.9.9.9']))
                thread.join(1)
                self.assertFalse(thread.is_alive())
            finally:
                release.set()
            result = self.health.view()
            self.assertFalse(result['running'])
            self.assertEqual(len(result['dns']), 1)
            self.assertEqual(result['dns'][0]['history'], [None])
            self.assertEqual(result['paths'][0]['history'], [15])

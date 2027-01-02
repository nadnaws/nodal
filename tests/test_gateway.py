"""Offline gateway checks. All networking and namespace writes are mocked."""
import base64
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import call, patch

import gateway as g


PUBLIC = base64.b64encode(bytes(range(32)))
TRACE = b'h=www.cloudflare.com\r\nip=2001:db8::3\r\nloc=NL\r\nwarp=plus\r\n\n200 0.037654'


class Isolation(unittest.TestCase):
    def test_marker_linux_and_root_are_required(self):
        with patch.dict(os.environ, {}, clear=True), \
                patch.object(g.os, 'geteuid', return_value=0) as uid, \
                patch.object(g.os, 'uname', return_value=SimpleNamespace(sysname='Linux')) as uname, \
                patch.object(Path, 'is_file', autospec=True) as marker:
            marker.return_value = False
            self.assertFalse(g.in_container())
            for name in ('/.dockerenv', '/run/.containerenv'):
                marker.side_effect = lambda path: str(path) == name
                self.assertTrue(g.in_container())
            uid.return_value = 101
            self.assertFalse(g.in_container())
            uid.return_value = 0
            uname.return_value = SimpleNamespace(sysname='Darwin')
            self.assertFalse(g.in_container())

    def test_reject_shared_or_unverifiable_network_namespace_even_with_marker(self):
        with patch.dict(os.environ, {'NODAL_HOST_NETNS': '12345'}), \
                patch.object(g.os, 'geteuid', return_value=0), \
                patch.object(g.os, 'uname', return_value=SimpleNamespace(sysname='Linux')), \
                patch.object(Path, 'is_file', return_value=True), \
                patch.object(Path, 'stat', autospec=True, return_value=SimpleNamespace(st_ino=12345)) as ns, \
                patch.object(subprocess, 'run') as run:
            with self.assertRaises(PermissionError):
                g.setup()
            ns.assert_called_once_with(Path('/proc/self/ns/net'))
            run.assert_not_called()
            ns.return_value = SimpleNamespace(st_ino=90000)
            self.assertTrue(g.in_container())
            ns.side_effect = OSError('namespace inaccessible')
            self.assertFalse(g.in_container())
            ns.side_effect = None
            for value in ('', '0', 'abc', '0x12345', '012345'):
                os.environ['NODAL_HOST_NETNS'] = value
                self.assertFalse(g.in_container())

    def test_no_subprocess_or_write_off_container(self):
        with patch.object(g, 'in_container', return_value=False), \
                patch.object(subprocess, 'run') as run, patch.object(Path, 'mkdir') as mkdir, \
                patch.object(Path, 'write_text') as write:
            for fn in (g.main, g.setup, g.probe, g._enable_forwarding,
                       lambda: g.set_forwarding(False), lambda: g.set_forwarding(True),
                       lambda: g.apply_upload(12), g.Monitor().publish, g.Monitor().sample):
                with self.assertRaises(PermissionError):
                    fn()
            run.assert_not_called()
            mkdir.assert_not_called()
            write.assert_not_called()


class Gateway(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.peer = Path(directory.name)
        self.status = self.peer / 'status'
        self.health = self.status / 'health.json'
        (self.peer / 'client.pub').write_bytes(PUBLIC + b'\n')
        # There deliberately is no readable server.key in these fixtures.
        self.mock(g, 'PEER', self.peer)
        self.mock(g, 'STATUS', self.status)
        self.mock(g, 'in_container', return_value=True)
        self.forward = self.mock(g, '_enable_forwarding')
        self.index = self.mock(g.socket, 'if_nametoindex', return_value=17)
        self.run = self.mock(subprocess, 'run', return_value=SimpleNamespace(stdout=TRACE))
        self.monitor = g.Monitor()

    def mock(self, *args, **kwargs):
        item = patch.object(*args, **kwargs)
        self.addCleanup(item.stop)
        return item.start()

    @property
    def commands(self):
        return [entry.args[0] for entry in self.run.call_args_list]

    @property
    def firewall(self):
        return [entry.kwargs['input'].decode() for entry in self.run.call_args_list
                if entry.args[0][0] == 'nft']

    def test_closed_firewall_first_keys_routes_and_addresses(self):
        self.forward.side_effect = lambda: self.assertEqual(self.firewall, [g.FIREWALL])
        g.setup()
        self.forward.assert_called_once_with()
        self.assertEqual(self.commands[0], ('nft', '-f', '-'))
        self.assertEqual(self.commands[1], ('ip', 'link', 'add', 'ndwg0', 'type', 'wireguard'))
        self.assertEqual(self.commands[2], ('wg', 'set', 'ndwg0', 'listen-port', '51820', 'fwmark',
                                            '0x4e44', 'private-key', str(self.peer / 'server.key'),
                                            'peer', PUBLIC.decode(), 'allowed-ips',
                                            '10.197.0.2/32,fd71:7a::2/128'))
        self.assertIn(('ip', '-4', 'addr', 'add', '10.197.0.1/30', 'dev', 'ndwg0'), self.commands)
        self.assertIn(('ip', '-6', 'addr', 'add', 'fd71:7a::1/126', 'dev', 'ndwg0', 'nodad'), self.commands)
        for family in ('-4', '-6'):
            self.assertIn(('ip', family, 'rule', 'add', 'pref', '101', 'iif', 'ndwg0', 'lookup', '51920'),
                          self.commands)
            self.assertIn(('ip', family, 'rule', 'add', 'pref', '102', 'iif', 'ndwg0', 'unreachable'),
                          self.commands)
        self.assertEqual(self.commands[-1], ('ip', 'link', 'set', 'ndwg0', 'mtu', '1280', 'up'))
        self.assertNotIn('add element', g.FIREWALL)
        self.assertNotIn('flush ruleset', g.FIREWALL)
        self.assertNotIn('hook output', g.FIREWALL)
        for clause in ('policy drop', 'iifname "ndwg0" drop', 'timeout 30s',
                       'iifname "ndwg0" oifname "CloudflareWARP" meta oif @healthy',
                       'iifname "CloudflareWARP" oifname "ndwg0" meta iif @healthy',
                       'ct direction reply ct state { established, related }',
                       '127.0.0.0/8', '169.254.0.0/16', '100.64.0.0/10', '172.16.0.0/12',
                       '10.0.0.0/8', '192.168.0.0/16', '224.0.0.0/4', 'ip6 daddr != 2000::/3',
                       '2001:db8::/32', '2002::/16', 'ip saddr 10.197.0.2 masquerade',
                       'ip6 saddr fd71:7a::2 masquerade'):
            self.assertIn(clause, g.FIREWALL)

    def test_invalid_keys_and_firewall_errors_never_enable_forwarding(self):
        for key in (b'', b'secret', base64.b64encode(bytes(32)), PUBLIC + b'\n--inject', PUBLIC + b' '*128):
            with self.subTest(key=key):
                self.run.reset_mock()
                (self.peer / 'client.pub').write_bytes(key)
                with self.assertRaises(ValueError):
                    g.setup()
                self.assertEqual(self.commands, [('nft', '-f', '-')])
        self.run.side_effect = subprocess.CalledProcessError(1, ['nft', 'secret'])
        with self.assertRaisesRegex(OSError, '^Gateway command failed \\(nft\\)\\.$'):
            g.setup()
        self.forward.assert_not_called()

    def test_atomic_lease_refresh_and_explicit_revoke(self):
        g.set_forwarding(True)
        g.set_forwarding(False)
        self.assertEqual(self.commands[:2], [
            ('ip', family, 'route', 'replace', 'default', 'dev', 'CloudflareWARP', 'table', '51920')
            for family in ('-4', '-6')])
        self.assertEqual(self.firewall, ['flush set inet nodal healthy\nadd element inet nodal healthy { 17 }\n',
                                         'flush set inet nodal healthy\n'])

    def test_verified_interface_bound_trace_and_rejection(self):
        with patch.dict(os.environ, {'https_proxy': 'http://untrusted', 'CURL_CA_BUNDLE': '/bad',
                                     'SSLKEYLOGFILE': '/bad', 'HOME': '/bad'}):
            for marker in (b'plus', b'on'):
                self.run.return_value.stdout = TRACE.replace(b'plus', marker)
                self.assertEqual(g.probe(), 38)
        args = self.commands[0]
        opts = self.run.call_args.kwargs
        self.assertEqual(args[:2], ('/usr/bin/curl', '-q'))
        self.assertEqual(args[-1], 'https://www.cloudflare.com/cdn-cgi/trace')
        self.assertFalse({'-L', '--location', '-k', '--insecure'} & set(args))
        for flag, value in (('--proto', '=https'), ('--interface', 'if!CloudflareWARP'),
                            ('--proxy', ''), ('--max-time', '5'), ('--max-redirs', '0'),
                            ('--max-filesize', '4096')):
            self.assertEqual(args[args.index(flag)+1], value)
        self.assertEqual(set(opts['env']), {'LC_ALL', 'PATH', 'HOME'})
        self.assertEqual(opts['env']['HOME'], '/root')
        self.assertEqual(opts['timeout'], 6)
        self.assertEqual(opts['stderr'], subprocess.DEVNULL)
        self.assertTrue(opts['check'])
        for old, bad in ((b'warp=plus', b'warp=off'), (b'plus', b'on '), (b'plus', b'on\nwarp=on'),
                         (b'warp=plus', b'xwarp=on'), (b'2001:db8::3', b'not-ip'),
                         (b'loc=NL', b'x=' + b'z'*4096), (b'200 ', b'302 '), (b'0.037654', b'nan'),
                         (b'loc=NL', b'invalid'), (b'loc=NL', b'loc=\xff')):
            with self.subTest(old=old):
                self.run.return_value.stdout = TRACE.replace(old, bad)
                with self.assertRaises(ValueError):
                    g.probe()

    def test_tunnel_disappears_or_changes_during_probe(self):
        self.index.side_effect = [17, 21, OSError('Gone')]
        self.monitor.sample()
        self.monitor.sample()
        self.assertEqual(self.firewall, ['flush set inet nodal healthy\n']*2)
        self.assertFalse(self.monitor.ready)
        self.assertEqual(self.monitor.snapshot()['lossPct'], 100)
        self.assertEqual(len([cmd for cmd in self.commands if cmd[0] == '/usr/bin/curl']), 1)
        self.assertEqual(self.index.call_args_list, [call('CloudflareWARP')]*3)

    def test_timeout_revoke_before_recovery_and_bounded_backoff(self):
        def fail_probe_or_client(args, **kwargs):
            if args[0] in ('/usr/bin/curl', 'warp-cli'):
                raise subprocess.TimeoutExpired(['secret'], 6)
            return SimpleNamespace(stdout=b'')

        self.run.side_effect = fail_probe_or_client
        clock = self.mock(g.time, 'monotonic')
        for now, retries in ((0, 0), (9, 0), (10, 1), (29, 1), (30, 2),
                             (70, 3), (149, 3), (150, 4), (310, 5), (990, 5)):
            clock.return_value = now
            self.monitor.sample()
            self.assertEqual(self.monitor.attempts, retries)
            self.assertFalse(self.monitor.ready)
        self.assertTrue(all('add element' not in rules for rules in self.firewall))
        attempts = [i for i, cmd in enumerate(self.commands) if cmd[0] == 'warp-cli']
        self.assertEqual(len(attempts), 5)
        for i in attempts:
            self.assertEqual(self.commands[i-1], ('nft', '-f', '-'))
            self.assertEqual(self.commands[i], ('warp-cli', '--accept-tos', 'connect'))
            self.assertEqual(self.run.call_args_list[i].kwargs['timeout'], 6)
        self.run.side_effect = None
        self.monitor.sample()
        self.monitor.sample()
        self.assertEqual(self.monitor.recoveries, 1)
        self.assertEqual(self.monitor.attempts, 0)
        self.assertNotIn('secret', self.health.read_text())

    def test_bounded_history_jitter_loss_and_atomic_private_data_redaction(self):
        self.monitor.publish()
        before = self.monitor.snapshot()
        self.assertIsNone(before['lossPct'])
        self.assertIsNone(before['jitterMs'])
        self.assertFalse(before['ready'])
        with patch.object(g.time, 'time', return_value=1700000000.1), \
                patch.object(g, 'probe', side_effect=[10, 20, ValueError('secret'), 55, 70]):
            for _ in range(5):
                self.monitor.sample()
        data = json.loads(self.health.read_bytes())
        self.assertEqual(data, dict(ready=True, uploadMbps=0, shapingError=False, latencyMs=70,
                                    jitterMs=12.5, lossPct=20, recoveries=1, checkedAt=1700000000100,
                                    history=[dict(at=1700000000100, latencyMs=latency)
                                             for latency in (10, 20, None, 55, 70)]))
        self.assertEqual(stat.S_IMODE(self.health.stat().st_mode), 0o644)
        with patch.object(g.os, 'replace', side_effect=OSError('failed')):
            with self.assertRaises(OSError):
                self.monitor.sample()
        self.assertEqual(json.loads(self.health.read_bytes()), data)
        self.assertEqual(list(self.status.iterdir()), [self.health])
        for _ in range(60):
            self.monitor.sample()
        data = json.loads(self.health.read_bytes())
        self.assertEqual(len(data['history']), 60)
        self.assertEqual((data['lossPct'], data['jitterMs']), (0, 0))
        self.assertNotIn('2001:db8', self.health.read_text())
        self.assertNotIn('NL', self.health.read_text())
        self.assertNotIn('plus', self.health.read_text())
        self.assertFalse(any(cmd[0] == 'tc' for cmd in self.commands))

    def test_shaping_opt_in_validation_replacement_and_disable(self):
        upload = self.peer / 'upload'
        for invalid in (b'', b'00', b'-1', b'1.5', b'10001', b'2;cmd', b'4\n8', b'1'*60):
            upload.write_bytes(invalid)
            self.monitor.sample()
            self.assertTrue(self.monitor.shaping_error)
            self.assertEqual(self.monitor.upload, 0)
        self.assertFalse(any(cmd[0] == 'tc' for cmd in self.commands))
        for invalid in (-1, True, '2', 1.5, 10001):
            with self.assertRaises(ValueError):
                g.apply_upload(invalid)
        upload.write_text('10000\n')
        self.monitor.sample()
        self.monitor.sample()
        self.index.return_value = 19
        self.monitor.sample()
        self.assertFalse(self.monitor.shaping_error)
        shaping = [cmd for cmd in self.commands if cmd[0] == 'tc']
        self.assertEqual(shaping, [('tc', 'qdisc', 'replace', 'dev', 'CloudflareWARP', 'root', 'handle',
                                    '4e44:', 'cake', 'bandwidth', '10000mbit', 'besteffort', 'nat',
                                    'dual-srchost')]*2)
        upload.write_text('0')
        with patch.object(g, 'probe', return_value=12):
            self.run.return_value.stdout = b'[{"kind":"cake","root":true,"handle":"4e44:"}]'
            self.monitor.sample()
            self.assertEqual(self.commands[-1], ('tc', 'qdisc', 'del', 'dev', 'CloudflareWARP', 'root',
                                                 'handle', '4e44:'))
        self.run.return_value.stdout = b'[{"kind":"cake","root":true,"handle":"1:"}]'
        g.apply_upload(0)
        self.assertEqual(self.commands[-1], ('tc', '-j', 'qdisc', 'show', 'dev', 'CloudflareWARP'))

    def test_optional_cake_failure_is_reported_and_retried(self):
        (self.peer / 'upload').write_text('42')
        shape = self.mock(g, 'apply_upload', side_effect=[OSError('private'), None])
        self.monitor.sample()
        first = json.loads(self.health.read_bytes())
        self.assertTrue(first['ready'])
        self.assertTrue(first['shapingError'])
        self.assertEqual(first['uploadMbps'], 42)
        self.assertNotIn('private', self.health.read_text())
        self.monitor.sample()
        self.assertFalse(json.loads(self.health.read_bytes())['shapingError'])
        self.assertEqual(shape.call_args_list, [call(42), call(42)])

    def test_shutdown_revokes_and_marks_status_unready_even_on_nft_failure(self):
        stop = self.mock(g.threading, 'Event').return_value
        stop.is_set.side_effect = [False, True]
        self.mock(g.signal, 'signal')
        self.mock(g, 'setup')
        switch = self.mock(g, 'set_forwarding', side_effect=[None, OSError('nft unavailable')])
        g.main()
        self.assertEqual(switch.call_args_list, [call(True, 17), call(False)])
        self.assertEqual(self.commands[-1], ('ip', 'link', 'set', 'ndwg0', 'down'))
        self.assertFalse(json.loads(self.health.read_bytes())['ready'])

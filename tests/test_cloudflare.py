"""No DNS or external network access in these diagnostics tests."""
import contextlib
import io
import ssl
import subprocess
import unittest
from unittest.mock import Mock, patch

import cli


class CloudflareCheck(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.settings = dict(cli.DEFAULTS, PANEL_DOMAIN='panel.example.org', PANEL_PORT='54321',
                             PANEL_PATH='sensitive-path', DOMAIN='client.example.org')
        stack.enter_context(patch.object(cli, 'current', return_value=self.settings))
        self.output = stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        self.dns = stack.enter_context(patch.object(cli.subprocess, 'run'))
        self.dns.return_value = Mock(returncode=0, stdout=b'8.8.8.8 STREAM panel.example.org\n')
        self.socket = stack.enter_context(patch.object(cli.socket, 'socket'))
        self.raw = self.socket.return_value.__enter__.return_value
        self.ctx = stack.enter_context(patch.object(cli.ssl, 'create_default_context')).return_value
        self.conn = self.ctx.wrap_socket.return_value.__enter__.return_value
        self.conn.recv.return_value = b'HTTP/1.1 404 Not Found\r\n\r\n'
        self.parser = cli.parser()

    def diagnostic(self):
        cli.run(self.parser.parse_args(['cloudflare-check']))
        return self.output.getvalue()

    def test_challenge_is_only_reported(self):
        self.conn.recv.side_effect = [b'HTTP/1.1 403 Forbidden\r\nCf-Mitigated: chall',
            b'enge\r\nCF-Ray: 1234567890abcdef-AMS\r\nSet-Cookie: private\r\n\r\nsecret-body']
        output = self.diagnostic()
        self.assertIn('challenge', output)
        self.assertIn('1234567890abcdef-AMS', output)
        self.assertIn('HTTP 403', output)
        self.assertIn('orange-cloud', output)
        self.assertIn('DNS-01', output)
        self.assertNotIn('sensitive-path', output)
        self.assertNotIn('private', output)
        self.assertNotIn('secret-body', output)
        self.dns.assert_called_once_with(['getent', 'ahosts', 'panel.example.org.'], capture_output=True, timeout=3)
        self.raw.connect.assert_called_once_with(('8.8.8.8', 54321))
        self.ctx.wrap_socket.assert_called_once_with(self.raw, server_hostname='panel.example.org')
        self.conn.sendall.assert_called_once_with(
            b'GET / HTTP/1.1\r\nHost: panel.example.org:54321\r\nConnection: close\r\n\r\n')

    def test_redirect_and_unsafe_headers_are_ignored(self):
        self.settings['PANEL_PORT'] = '8443'
        self.conn.recv.return_value = (b'HTTP/1.1 302 Found\r\nLocation: https://other.invalid/\r\n'
                                       b'CF-Ray: 1234567890abcdef-AMS\x1b[2J\r\n\r\n')
        output = self.diagnostic()
        self.assertIn('HTTP 302', output)
        self.assertIn('DNS-only', output)
        self.assertNotIn('orange-cloud', output)
        self.assertNotIn('other.invalid', output)
        self.assertNotIn('\x1b', output)
        self.conn.sendall.assert_called_once()

    def test_off_and_invalid_domain_do_not_resolve(self):
        self.settings['PANEL_PORT'] = '0'
        self.assertIn('off', self.diagnostic())
        self.settings.update(PANEL_PORT='8443', PANEL_DOMAIN='127.0.0.1')
        with self.assertRaises(ValueError):
            self.diagnostic()
        self.dns.assert_not_called()
        self.socket.assert_not_called()

    def test_mixed_private_and_special_addresses_rejected(self):
        for ip in ('127.0.0.1', '10.2.3.4', '169.254.169.254', '100.64.0.1', '224.0.0.1',
                   '::1', '::ffff:8.8.8.8', '2002:0808:0808::1', 'ff02::1', 'fe80::1', 'fc00::1'):
            self.dns.return_value.stdout = f'8.8.8.8 STREAM\n{ip} STREAM\n'.encode()
            with self.subTest(ip=ip), self.assertRaisesRegex(ValueError, 'non-public'):
                self.diagnostic()
        self.socket.assert_not_called()

    def test_timeout_and_bad_certificate(self):
        self.dns.side_effect = subprocess.TimeoutExpired([], 3)
        with self.assertRaisesRegex(ValueError, 'DNS'):
            self.diagnostic()
        self.dns.side_effect = None
        self.ctx.wrap_socket.side_effect = ssl.SSLCertVerificationError('untrusted')
        with self.assertRaisesRegex(ValueError, 'verification failed'):
            self.diagnostic()
        self.conn.sendall.assert_not_called()

    def test_bounds_headers(self):
        self.conn.recv.return_value = b'X'*4096
        with self.assertRaisesRegex(ValueError, 'oversized'):
            self.diagnostic()
        self.assertEqual(self.conn.recv.call_count, 9)

    def test_last_option_in_both_menus(self):
        for ui, number in ((None, 10), (Mock(), 11)):
            with patch.object(cli, 'describe'), patch.object(cli, 'submenu', return_value='cloudflare-check') as choose, \
                    patch.object(cli, 'confirm', side_effect=AssertionError), patch.object(cli, 'run') as run:
                cli.menu_action(self.parser, *cli.MENU[10], ui=ui)
                items = choose.call_args.args[1]
                self.assertEqual(len(items), number)
                self.assertEqual(items[-2][1], 'cloudflare-check')
                self.assertEqual(items[-1][1], 'warp')
                self.assertEqual(items[7][1], 'restore')
                self.assertEqual(run.call_args.args[0].command, 'cloudflare-check')

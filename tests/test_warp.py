"""Offline Cloudflare trace fixtures. Never start curl or contact a proxy."""
import os
import subprocess
import sys
import unittest
from unittest.mock import patch

import warp


DIRECT = b'h=www.cloudflare.com\nip=192.0.2.10\nloc=DE\nwarp=off\ngateway=on\n\n200 0.037654'
PROXIED = b'ip=2001:db8::2\r\nloc=NL\r\nwarp=on\r\ngateway=off\r\n\n200 0.123000'
FAILED = dict(ok=False, ms=None, ip='', country='', warp=False)


class WarpTests(unittest.TestCase):
    def test_fixed_verified_paths_even_with_inherited_proxy_and_tls_settings(self):
        launch = subprocess.Popen

        def fixture(command, **kwargs):
            data = PROXIED if command[command.index('--proxy') + 1] else DIRECT
            return launch([sys.executable, '-IBS', '-c', f'import os; os.write(1, {data!r})'], **kwargs)

        env = dict(HTTP_PROXY='http://bad.test', https_proxy='http://bad.test',
                   ALL_PROXY='http://bad.test', NO_PROXY='*', no_proxy='*',
                   CURL_CA_BUNDLE='/bad', SSL_CERT_FILE='/bad', SSLKEYLOGFILE='/bad')
        with patch.dict(os.environ, env), patch.object(subprocess, 'Popen', side_effect=fixture) as start:
            result = warp.compare()
        self.assertEqual(result, dict(
            direct=dict(ok=True, ms=38, ip='192.0.2.10', country='DE', warp=False),
            warp=dict(ok=True, ms=123, ip='2001:db8::2', country='NL', warp=True)))
        self.assertEqual((warp.HOST, warp.PORT), ('127.0.0.1', 40000))
        self.assertEqual(warp.PROXY, 'socks5://127.0.0.1:40000')
        proxies = []
        for call in start.call_args_list:
            args, options = call.args[0], call.kwargs
            self.assertEqual(args[:2], ['/usr/bin/curl', '-q'])
            self.assertEqual(args[-1], 'https://www.cloudflare.com/cdn-cgi/trace')
            self.assertFalse({'-k', '--insecure', '-L', '--location', '--location-trusted'} & set(args))
            for flag, value in [('--proto', '=https'), ('--noproxy', ''), ('--max-redirs', '0'),
                                ('--max-time', '4'), ('--connect-timeout', '3'), ('--max-filesize', '4096')]:
                self.assertEqual(args[args.index(flag) + 1], value)
            proxies.append(args[args.index('--proxy') + 1])
            self.assertEqual(options['env'], {})
            self.assertEqual(options['stdin'], subprocess.DEVNULL)
            self.assertEqual(options['stderr'], subprocess.DEVNULL)
            self.assertFalse(options.get('shell'))
        self.assertCountEqual(proxies, ['', warp.PROXY])

    def test_marker_is_independent_of_path_and_gateway(self):
        for marker, enabled in [(b'on', True), (b'plus', True), (b'off', False)]:
            with patch.object(warp, '_trace', return_value=DIRECT.replace(b'warp=off', b'warp=' + marker)):
                for via_proxy in (True, False):
                    result = warp.probe(via_proxy)
                    self.assertTrue(result['ok'])
                    self.assertIs(result['warp'], enabled)

    def test_reject_malformed_oversized_and_redirected_responses(self):
        for original, invalid in [
            (b'warp=off', b'gateway2=on'), (b'warp=off', b'warp=on\nwarp=off'),
            (b'warp=off', b'warp=ON'), (b'warp=off', b'warp=on '),
            (b'warp=off', b'xwarp=on'), (b'warp=off', b'warp=online'),
            (b'loc=DE', b'loc=USA'), (b'loc=DE', b'loc=NL\nloc=DE'), (b'loc=DE\n', b''),
            (b'ip=192.0.2.10\n', b''), (b'192.0.2.10', b'fe80::1%secret'),
            (b'192.0.2.10', b'bad.test'), (b'192.0.2.10', b'192.0.2.10\nip=192.0.2.11'),
            (b'gateway=on', b'broken'), (b'gateway=on', b'x=\xff'),
            (b'gateway=on', b'x=' + b'a' * 4096), (b'gateway=on', b'x=\0'),
            (b'200', b'302'), (b'200', b'403'), (b'0.037654', b'nan'),
            (b'200 0.037654', b''), (b'0.037654', b'-1.000000')
        ]:
            with self.subTest(field=original), patch.object(warp, '_trace', return_value=DIRECT.replace(original, invalid)):
                self.assertEqual(warp.probe(True), FAILED)

    def test_failure_is_isolated_and_never_retried_directly(self):
        def fixture(via_proxy):
            if via_proxy:
                raise OSError('private diagnostics')
            return DIRECT

        with patch.object(warp, '_trace', side_effect=fixture) as trace:
            result = warp.compare()
        self.assertTrue(result['direct']['ok'])
        self.assertEqual(result['warp'], FAILED)
        self.assertEqual(trace.call_count, 2)
        with patch.object(warp, '_trace') as trace:
            for value in ('https://bad.test', 40000, 1, None):
                self.assertEqual(warp.probe(value), FAILED)
            trace.assert_not_called()

    def test_curl_failure_oversize_and_stall_are_reaped(self):
        launch = subprocess.Popen
        children = []

        def fixture(command, **kwargs):
            child = launch([sys.executable, '-IBS', '-c', script], **kwargs)
            children.append(child)
            return child

        for timeout, script in [
            (5, f'import os; os.write(1, {PROXIED!r}); os._exit(60)'),
            (5, "import os; os.write(1, b'x' * 1000000)"),
            (0.05, 'import time; time.sleep(3)'),
        ]:
            with self.subTest(script=script), patch.object(warp, '_TIMEOUT', timeout), \
                    patch.object(subprocess, 'Popen', side_effect=fixture):
                self.assertEqual(warp.probe(True), FAILED)
                self.assertIsNotNone(children[-1].returncode)
        self.assertEqual(children[0].returncode, 60)
        self.assertLess(children[-1].returncode, 0)

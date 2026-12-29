"""Offline checks for the privileged GeoIP and GeoSite updater."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, call, patch

import cli
import geo_updates as geo
import purge

IP = bytes.fromhex('0a0e0a02555312080a04010203001018')
SITE = bytes.fromhex('0a150a025553120f0802120b6578616d706c652e6f7267')


def release(kind, data):
    repo, name = geo.SOURCES[kind]
    tag = '202612050045' if kind == 'geoip' else '20261220232815'
    url = f'https://github.com/v2fly/{repo}/releases/download/{tag}/{name}'
    asset = dict(name=name, state='uploaded', size=len(data), browser_download_url=url,
                 digest='sha256:' + hashlib.sha256(data).hexdigest())
    return dict(tag_name=tag, immutable=True, draft=False, prerelease=False, assets=[asset])


def metadata(kind, data):
    return json.dumps(release(kind, data)).encode()


class Releases(unittest.TestCase):
    def test_pins_the_asset_from_each_official_repository(self):
        for kind, data, name, repo in [('geoip', IP, 'geoip.dat', 'geoip'),
                                       ('geosite', SITE, 'dlc.dat', 'domain-list-community')]:
            with patch.object(geo, '_get', side_effect=[metadata(kind, data), data]) as get:
                self.assertEqual(geo.fetch(kind), data)
                tag = release(kind, data)['tag_name']
                self.assertEqual(get.call_args_list, [
                    call('api.github.com', f'/repos/v2fly/{repo}/releases/latest', 1024 * 1024),
                    call('github.com', f'/v2fly/{repo}/releases/download/{tag}/{name}', len(data))])

    def test_untrusted_or_incomplete_metadata_never_reaches_a_download(self):
        base = release('geoip', IP)
        original = base['assets'][0]
        cases = [None, {}, dict(base, tag_name='../latest'), dict(base, immutable=False),
                 dict(base, draft=True), dict(base, prerelease=True),
                 dict(base, assets=[]), dict(base, assets=[original, original])]
        for change in [dict(name='geoip.dat.zip'), dict(state='open'), dict(size=0),
                       dict(size=geo.MAX_DATABASE + 1), dict(digest=''), dict(digest=None),
                       dict(digest='sha256:123'), dict(browser_download_url='https://other.example/geoip.dat')]:
            cases.append(dict(base, assets=[dict(original, **change)]))
        for record in cases:
            with self.subTest(record=record), patch.object(geo, '_get', return_value=json.dumps(record)) as get:
                with self.assertRaises(ValueError):
                    geo.fetch('geoip')
                get.assert_called_once()

    def test_rejects_truncated_or_substituted_bytes(self):
        for bad in (IP[:-1], IP[:-1] + b'!'):
            with patch.object(geo, '_get', side_effect=[metadata('geoip', IP), bad]):
                with self.assertRaisesRegex(ValueError, 'SHA-256 mismatch'):
                    geo.fetch('geoip')

    @staticmethod
    def response(status, data=b'', **headers):
        result = Mock(status=status)
        result.getheader.side_effect = headers.get
        result.read.side_effect = lambda limit: data[:limit]
        return result

    @patch.object(geo.http.client, 'HTTPSConnection')
    def test_bounded_https_and_redirect_scope(self, connect):
        connection = connect.return_value
        trusted = 'https://release-assets.githubusercontent.com/file?sig=1'
        connection.getresponse.side_effect = [self.response(302, Location=trusted), self.response(200, IP)]
        self.assertEqual(geo._get('github.com', '/asset', len(IP)), IP)
        self.assertEqual(connect.call_args_list, [call('github.com', timeout=25),
                                                  call('release-assets.githubusercontent.com', timeout=25)])
        self.assertEqual(connection.request.call_args.args, ('GET', '/file?sig=1'))
        self.assertEqual(connection.close.call_count, 2)
        for url in ('http://release-assets.githubusercontent.com/a', 'https://127.0.0.1/',
                    'https://release-assets.githubusercontent.com@evil.example/a',
                    'https://objects.githubusercontent.com.evil.example/a', 'file:///etc/nodal/pin'):
            connection.getresponse.side_effect = [self.response(302, Location=url)]
            with self.assertRaisesRegex(ValueError, 'redirect'):
                geo._get('github.com', '/asset', 64)
        for response in [self.response(302, Location=trusted), self.response(403), self.response(200, IP),
                         self.response(200, b''), self.response(200, b'x', **{'Content-Length': '2'})]:
            connection.getresponse.side_effect = [response]
            with self.assertRaises(ValueError):
                geo._get('api.github.com', '/metadata', 8)


class Updates(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        enter = stack.enter_context
        self.root = Path(enter(tempfile.TemporaryDirectory()))
        self.ip, self.site = self.root / 'geoip.dat', self.root / 'geosite.dat'
        self.ip.write_bytes(b'old-ip')
        self.site.write_bytes(b'old-site')
        state = self.root / 'state.json'
        state.write_text(json.dumps(dict(routing=dict(rules=[
            dict(ip=['geoip:us', '192.0.2.0/24']), dict(domain=['geosite:us', 'example.org'])]))))
        enter(patch.multiple(cli, APP=self.root, ETC=self.root, STATE=state))
        enter(patch.multiple(geo, TIMER_LINK=self.root / 'timer', STATUS_FILE=self.root / 'geo-updates.json'))
        enter(patch.object(cli.os, 'fchown'))
        self.system = enter(patch.object(cli, 'system', return_value='active'))
        self.ready = enter(patch.object(cli, 'ready'))
        self.execute = enter(patch.object(cli.subprocess, 'run'))
        self.execute.return_value.returncode = 0
        self.get = enter(patch.object(geo, '_get', side_effect=[metadata('geoip', IP), IP,
                                                              metadata('geosite', SITE), SITE]))
        self.out = enter(contextlib.redirect_stdout(io.StringIO()))
        self.parse = cli.parser().parse_args

    def command(self, *args):
        cli.run(self.parse(['geo', *args]))

    def test_updates_together_then_skips_download_and_restart(self):
        self.assertEqual(geo.status(), dict(enabled=False, lastSuccess=0))
        self.command('update', '--yes')
        self.assertEqual((self.ip.read_bytes(), self.site.read_bytes()), (IP, SITE))
        self.assertEqual(self.execute.call_count, 2)
        for probe, label in zip(self.execute.call_args_list, (b'geoip:us', b'geosite:us')):
            self.assertIn(label, probe.kwargs['input'])
            self.assertEqual(probe.kwargs['user'], 'nodal')
        self.assertEqual(self.system.call_args_list, [call('is-active', query=True), call('restart')])
        self.ready.assert_called_once()
        self.assertGreater(geo.status()['lastSuccess'], 0)
        self.assertEqual(geo.STATUS_FILE.stat().st_mode & 0o777, 0o644)
        self.system.reset_mock()
        self.get.side_effect = [metadata('geoip', IP), metadata('geosite', SITE)]
        self.command('update', '--yes')
        self.system.assert_not_called()
        self.assertEqual(self.get.call_count, 6)
        self.assertIn('match the latest', self.out.getvalue())

    def test_unused_update_skips_restart_when_other_database_is_in_use(self):
        self.ip.write_bytes(IP)
        cli.STATE.write_text(json.dumps(dict(routing=dict(rules=[dict(ip=['geoip:us'])]))))
        self.get.side_effect = [metadata('geoip', IP), metadata('geosite', SITE), SITE]
        self.command('update', '--yes')
        self.assertEqual(self.site.read_bytes(), SITE)
        self.assertEqual(self.execute.call_count, 1)
        self.assertEqual(self.system.call_args_list, [call('is-active', query=True)])
        self.ready.assert_not_called()

    def test_partial_write_failure_restores_unused_databases_without_restart(self):
        cli.STATE.write_text('{}')
        write = cli.replace_file

        def fail_second(key, data):
            if key == 'geosite.dat':
                raise OSError('out of disk space')
            write(key, data)

        with patch.object(cli, 'replace_file', side_effect=fail_second):
            with self.assertRaisesRegex(ValueError, 'rolled back'):
                self.command('update', '--yes')
        self.assert_preserved()
        self.assertEqual(self.system.call_args_list, [call('is-active', query=True)])
        self.ready.assert_not_called()

    def assert_preserved(self):
        self.assertEqual((self.ip.read_bytes(), self.site.read_bytes()), (b'old-ip', b'old-site'))
        self.assertEqual(geo.status()['lastSuccess'], 0)

    def test_second_download_failure_preserves_both_databases(self):
        self.get.side_effect = [metadata('geoip', IP), IP, metadata('geosite', SITE), b'bad']
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            self.command('update', '--yes')
        self.system.assert_not_called()
        self.execute.assert_not_called()
        self.assert_preserved()

    def test_missing_geosite_selector_prevents_all_writes(self):
        self.execute.side_effect = [Mock(returncode=0), Mock(returncode=1)]
        with self.assertRaisesRegex(ValueError, 'rejected'):
            self.command('update', '--yes')
        self.system.assert_not_called()
        self.assert_preserved()

    def test_failed_restart_restores_both_and_last_success(self):
        geo.STATUS_FILE.write_text('{"lastSuccess":1234}')
        self.ready.side_effect = [ValueError('failed'), None]
        with self.assertRaisesRegex(ValueError, 'rolled back'):
            self.command('update', '--yes')
        self.assertEqual((self.ip.read_bytes(), self.site.read_bytes()), (b'old-ip', b'old-site'))
        self.assertEqual(geo.status()['lastSuccess'], 1234)
        self.assertEqual(self.ready.call_count, 2)

    def test_opt_in_and_schedule_without_implicit_download(self):
        for action in ['enable', 'disable', 'update']:
            with self.assertRaisesRegex(ValueError, 'yes'):
                self.command(action)
            with patch('builtins.input', return_value=action):
                self.assertEqual(cli.menu_args('geo'), ['geo', action, '--yes'])
        self.execute.assert_not_called()
        self.command('enable', '--yes')
        geo.TIMER_LINK.symlink_to(self.ip)
        self.command('status')
        self.assertIn('Daily updates: enabled', self.out.getvalue())
        self.command('disable', '--yes')
        self.assertEqual(self.execute.call_args_list, [
            call(['systemctl', op, '--now', 'nodal-geo-update.timer'], check=True, timeout=45)
            for op in ['enable', 'disable']])
        self.get.assert_not_called()
        self.assert_preserved()

    def test_malformed_status_is_safe_for_the_panel(self):
        for invalid in ['not-json', '[]', '{"lastSuccess":true}', '{"lastSuccess":-1}']:
            geo.STATUS_FILE.write_text(invalid)
            self.assertEqual(geo.status()['lastSuccess'], 0)

    def test_uninstall_recognizes_only_its_own_timer_and_service(self):
        units = []
        for suffix in ('timer', 'service'):
            path = self.root / ('nodal-geo-update.' + suffix)
            path.write_bytes((Path(__file__).resolve().parents[1] / 'systemd' / path.name).read_bytes())
            units.append(path)
        with patch.object(purge, 'owned'):
            self.assertEqual(purge.geo_units(self.root), units)
            units[0].write_text('Unit=unrelated.service')
            with self.assertRaisesRegex(ValueError, 'Unrecognized'):
                purge.geo_units(self.root)

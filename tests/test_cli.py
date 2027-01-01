"""Host-free CLI tests using temporary settings and disposable TLS material."""
import contextlib
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import call, patch

import cli
from engine import initial


class CommandTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = Path(root.name)
        self.app = self.root / 'app'
        self.app.mkdir()
        self.etc = self.root / 'etc'
        self.etc.mkdir()
        for folder in cli.FOLDERS.values():
            (self.etc / folder).mkdir()
        self.state = self.root / 'state.json'
        self.state.write_text(json.dumps(initial()))
        self.conf = self.etc / cli.CONFIG
        self.conf.write_text('NODAL_DOMAIN=\nNODAL_SUB_PORT=0\nNODAL_PUBLIC=0\n')
        self.pin = self.etc / 'pin'
        self.pin.write_bytes(b'X'*48)
        self.pin.chmod(0o600)
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        enter = self.stack.enter_context
        enter(patch.multiple(cli, ETC=self.etc, STATE=self.state, APP=self.app,
                             UNIT_PATH=self.root / 'nodal.service', COMMAND=self.root / 'nodal',
                             BACKUPS=self.root / 'backups', LIVE=self.root / 'live'))
        enter(patch.object(cli.pwd, 'getpwnam', return_value=SimpleNamespace(pw_uid=111)))
        enter(patch.object(cli.grp, 'getgrnam', return_value=SimpleNamespace(gr_gid=112)))
        self.chown = enter(patch.object(cli.os, 'fchown'))
        self.system = enter(patch.object(cli, 'system', return_value='active'))
        self.ready = enter(patch.object(cli, 'ready'))
        self.output = enter(contextlib.redirect_stdout(io.StringIO()))
        self.parse = cli.parser().parse_args

    def command(self, *argv):
        cli.run(self.parse(list(argv)))

    def setup_fixtures(self):
        enter = self.stack.enter_context
        enter(patch.dict(os.environ, SSH_CLIENT='', SSH_CONNECTION=''))
        enter(patch.object(cli.sys.stdin, 'isatty', return_value=True))
        enter(patch.object(cli.sys.stdout, 'isatty', return_value=True))
        self.errors = enter(contextlib.redirect_stderr(io.StringIO()))
        self.ports = enter(patch.object(cli, 'available'))
        self.issue = enter(patch.object(cli, 'certbot'))
        self.create = enter(patch.object(cli.control, 'first_vless', return_value={'link': 'vless://secret'}))

        def fake_pair(role, domain, paths):
            return {f'{cli.FOLDERS[role]}/{name}': domain.encode() for name in cli.TLS_NAMES}

        self.pair = enter(patch.object(cli, 'certificate', side_effect=fake_pair))
        enter(patch.object(cli, 'verify_pair', side_effect=lambda role, domain, files: files))

    def wizard(self, *answers):
        with patch('builtins.input', side_effect=answers) as ask:
            self.command('setup')
        self.assertEqual(ask.call_count, len(answers), self.errors.getvalue())
        return [item.args[0] for item in ask.call_args_list]

    def test_any_ip_setup_and_restore(self):
        self.setup_fixtures()
        with patch('builtins.input', side_effect=['panel.example.org','me@example.org','n','yes','n']) as ask:
            self.command('setup','--any-ip')
        self.assertFalse(any('Allowed admin' in item.args[0] for item in ask.call_args_list))
        initial_settings = cli.current()
        self.assertEqual(initial_settings['PANEL_ALLOW'],'any')
        self.assertEqual(initial_settings['PUBLIC'],'0')
        self.assertIn('Any IPv4 address',self.output.getvalue())
        self.command('allow','198.51.100.17')
        self.assertEqual(cli.current()['PANEL_ALLOW'], '198.51.100.17')
        with patch('builtins.input',side_effect=AssertionError('Existing HTTPS setup must not prompt')):
            self.command('setup','--any-ip')
        self.assertEqual(cli.current(),initial_settings)
        self.issue.assert_called_once()
        with patch('builtins.input',return_value='ANY'):
            self.command(*cli.menu_args('allow'))
        self.assertEqual(cli.current(),initial_settings)
        self.command('allow','192.0.2.1')
        self.assertEqual(cli.current(),dict(initial_settings,PANEL_ALLOW='192.0.2.1'))

    def test_setup_accepts_any_in_place_of_address(self):
        self.setup_fixtures()
        self.wizard('panel.example.org','me@example.org','any','','y','')
        self.assertEqual(cli.current()['PANEL_ALLOW'],'any')
        for bad in ('','*','0.0.0.0/0','any,127.0.0.1','127.0.0.1,any'):
            with self.assertRaises(ValueError):
                self.command('allow',bad)
        self.assertEqual(cli.current()['PANEL_ALLOW'],'any')

    def test_custom_first_vless_port(self):
        self.setup_fixtures()
        prompts=self.wizard('panel.example.org','me@example.org','any','y','y','443','y')
        self.create.assert_called_once_with(port=443)
        self.assertIn('TCP 443',prompts[-1])

    def test_guided_single_certificate_and_first_vless(self):
        self.setup_fixtures()
        os.environ['SSH_CONNECTION'] = '192.0.2.13 55222 198.51.100.1 22'
        prompts = self.wizard('Panel.EXAMPLE.org.', 'me@example.org', '', 'yes', 'y', 'y')
        self.assertIn('192.0.2.13', prompts[2])
        self.assertIn('Allow public IPv4 clients?', prompts[3])
        self.assertIn("Agree to Let's Encrypt terms", prompts[4])
        self.assertIn('Create first VLESS client on TCP 8443', prompts[5])
        self.assertEqual(cli.current(), dict(cli.DEFAULTS, DOMAIN='panel.example.org',
                         PANEL_DOMAIN='panel.example.org', PANEL_ALLOW='192.0.2.13', PANEL_PORT='54321',
                         PUBLIC='1', CLIENT_FROM_PANEL='1', PANEL_ACME='1'))
        self.issue.assert_called_once()
        self.assertIn('--agree-tos', self.issue.call_args.args)
        self.pair.assert_called_once()
        self.ready.assert_called_once()
        self.create.assert_called_once_with(port=8443)
        self.assertEqual(json.loads(self.state.read_text()), initial())
        for name in cli.TLS_NAMES:
            self.assertEqual((self.etc / 'panel-tls' / name).read_bytes(), (self.etc / 'tls' / name).read_bytes())
        output = self.output.getvalue()
        self.assertIn('https://panel.example.org:54321/', output)
        self.assertIn('sudo nodal subscriptions 9443', output)
        self.assertEqual(output.count('vless://secret'), 1)
        self.assertNotIn('secret', self.errors.getvalue())

    def test_guided_decline_or_nonterminal_does_not_issue_or_expose(self):
        self.setup_fixtures()
        before = cli.snapshot(cli.FILES)
        self.wizard('')
        self.assertIn('ssh -N -L', self.output.getvalue())
        self.wizard('panel.example.org', 'me@example.org', '192.0.2.3', 'y', '')
        with patch.object(cli.sys.stdout, 'isatty', return_value=False):
            self.wizard()
        with patch.object(cli.sys.stdin, 'isatty', return_value=False):
            self.wizard()
        self.issue.assert_not_called()
        self.create.assert_not_called()
        self.system.assert_not_called()
        self.assertEqual(cli.snapshot(cli.FILES), before)

    def test_guided_invalid_values_and_ssh_peer(self):
        self.setup_fixtures()
        for peer in ('127.0.0.1', '0.0.0.0', '::1', '224.0.0.1', '192.0.2.3/24', 'bad'):
            os.environ['SSH_CLIENT'] = peer + ' 5000 22'
            self.assertEqual(cli.ssh_source(), '')
        os.environ['SSH_CLIENT'] = '203.0.113.4 5000 22'
        self.assertEqual(cli.ssh_source(), '203.0.113.4')
        self.wizard('not-a-domain', 'panel.example.org', 'wrong', 'me@example.org',
                    '0.0.0.0/0', '192.0.2.0/24', '192.0.2.8', 'maybe', '', 'y', '')
        self.assertEqual(cli.current()['PANEL_ALLOW'], '192.0.2.8')
        self.assertEqual(cli.current()['PUBLIC'], '0')
        self.create.assert_not_called()

    def test_guided_import_upgrade_and_linked_renewal(self):
        self.setup_fixtures()
        self.wizard('import', 'panel.example.org', 'chain', 'key', '127.0.0.1', '', '9443', '', 'y', '')
        self.assertEqual(cli.current()['SUB_PORT'], '9443')
        self.assertEqual(cli.current()['PUBLIC'], '0')
        self.assertTrue(cli.linked(cli.current()))
        self.issue.assert_not_called()
        self.create.assert_not_called()
        settings = cli.current()
        self.wizard('yes')
        self.assertEqual(cli.current(), settings)
        self.create.assert_called_once_with(port=8443)
        self.ready.assert_called_once()
        for command in (('panel-off',), ('panel', 'other.example.org', 'chain', 'key', '--allow', '192.0.2.9')):
            with self.assertRaisesRegex(ValueError, 'follows'):
                self.command(*command)
        self.conf.write_bytes(cli.config_bytes(dict(settings, PANEL_ACME='1')))
        self.pair.side_effect = None
        self.pair.return_value = {f'panel-tls/{name}': b'renewed' for name in cli.TLS_NAMES}
        self.command('renew')
        self.issue.assert_called_once_with('renew', '--cert-name', 'nodal-panel-panel.example.org')
        for folder in ('panel-tls', 'tls'):
            self.assertEqual((self.etc / folder / 'privkey.pem').read_bytes(), b'renewed')
        for state in (dict(initial(), paused=True), dict(initial(), items=[{'port': 8443}])):
            self.state.write_text(json.dumps(state))
            self.wizard()
        self.create.assert_called_once()

    def test_guided_existing_panel_requires_scope_and_confirmation(self):
        self.setup_fixtures()
        self.command('panel', 'panel.example.org', 'chain', 'key', '--allow', '192.0.2.3')
        self.wizard('')
        self.wizard('yes', 'yes', 'no')
        self.assertFalse(cli.current()['DOMAIN'])
        self.wizard('yes', 'no', 'yes', 'no')
        self.assertTrue(cli.linked(cli.current()))
        self.assertEqual(cli.current()['PUBLIC'], '0')
        self.assertEqual(cli.current()['SUB_PORT'], '0')
        self.issue.assert_not_called()
        self.create.assert_not_called()

    def test_staged_client_chain_must_cover_custom_sni_before_restart_or_restore(self):
        self.setup_fixtures()
        self.command('clients', 'client.example.org', 'chain', 'key', '0', 'local')
        core = SimpleNamespace(port=cli.STATS, api_listen='/run/nodal/xray.sock,0600', listen='127.0.0.1', running=lambda: False,
                               apply=lambda config, force: None)
        store = cli.Store(self.root, core, domain='client.example.org')
        with patch('engine.verify_sni'):
            store.change(dict(action='new-inbound', revision=1, confirmed=True, name='Test', port=8443,
                              protocol='vless', network='tcp', enabled=True, limit=0, expiry=0,
                              sni='other.example.org'))
        saved = cli.backup()
        self.system.reset_mock()
        original = cli.snapshot(cli.FILES)
        staged = []

        def reject(chain, name):
            staged.append((chain.read_bytes(), name))
            raise cli.Invalid('Name mismatch')

        with patch.object(cli, 'verify_sni', side_effect=reject):
            with self.assertRaisesRegex(cli.Invalid, 'mismatch'):
                self.command('clients', 'next.example.org', 'chain', 'key', '0', 'local')
            with self.assertRaisesRegex(cli.Invalid, 'mismatch'):
                self.command('restore', str(saved), '--yes')
        self.assertEqual(staged, [(b'next.example.org', 'other.example.org'),
                                  (b'client.example.org', 'other.example.org')])
        self.system.assert_not_called()
        self.assertEqual(cli.snapshot(cli.FILES), original)

    def test_advanced_separate_domains_and_retained_clients(self):
        self.setup_fixtures()
        self.wizard('advanced', 'import', 'panel.example.org', 'chain', 'key', '127.0.0.1', '54322',
                    'y', 'advanced', 'import', 'client.example.org', 'client-chain', 'client-key',
                    '9443', 'local', 'y', '')
        self.assertFalse(cli.linked(cli.current()))
        self.assertEqual(cli.current()['PANEL_PORT'], '54322')
        client_keys = cli.snapshot(['tls/' + name for name in cli.TLS_NAMES])
        self.command('panel-off')
        self.wizard('new.example.org', 'me@example.org', '192.0.2.3', 'y', 'n')
        self.assertEqual(cli.current()['DOMAIN'], 'client.example.org')
        self.assertEqual(cli.current()['SUB_PORT'], '9443')
        self.assertEqual(cli.snapshot(client_keys), client_keys)

    def test_guided_port_conflicts_and_certbot_failure(self):
        self.setup_fixtures()
        original = cli.snapshot(cli.FILES)
        self.ports.side_effect = ValueError('TCP 54321 is unavailable.')
        self.wizard('panel.example.org', 'me@example.org', '192.0.2.3', '')
        self.issue.assert_not_called()
        self.ports.side_effect = None
        self.issue.side_effect = subprocess.CalledProcessError(1, 'certbot')
        self.wizard('panel.example.org', 'me@example.org', '192.0.2.3', '', 'yes')
        self.assertEqual(cli.snapshot(cli.FILES), original)
        self.assertIn('Setup incomplete', self.errors.getvalue())
        self.wizard('import', 'panel.example.org', 'chain', 'key', '127.0.0.1', '8443', '', '', 'y',
                    '8765', 'bad', '10443', 'y')
        self.create.assert_called_once_with(port=10443)

    @patch.object(cli, 'display_menu')
    @patch.object(cli.sys.stdin, 'isatty', return_value=False)
    def test_menu_tls_defaults_and_terms_confirmation(self, *_):
        self.setup_fixtures()
        cli.sys.stdin.isatty.return_value = False
        with patch('builtins.input', side_effect=['19', '1', '', 'panel.example.org', 'me@example.org',
                                                  '192.0.2.9', '', '', '0']) as ask:
            cli.menu(cli.parser())
        self.assertIn("Agree to Let's Encrypt terms", ask.call_args_list[-2].args[0])
        self.issue.assert_not_called()
        self.command('panel', 'panel.example.org', 'chain', 'key', '--allow', '192.0.2.3')
        with patch('builtins.input', side_effect=['19', '2', '', '', '', 'y', '0']):
            cli.menu(cli.parser())
        self.assertTrue(cli.linked(cli.current()))
        self.issue.assert_not_called()

    def test_numbered_menu_and_live_status(self):
        with patch.object(cli, 'child_pid', return_value='1234'), patch.object(cli, 'system', side_effect=['active','enabled']):
            cli.display_menu()
        lines = self.output.getvalue().strip().splitlines()
        panel = lines[:lines.index('')]
        self.assertTrue(all(len(row)==50 for row in panel))
        self.output.truncate(0)
        self.output.seek(0)
        cli.command_guide()
        self.assertTrue(all(len(row)==57 for row in self.output.getvalue().strip().splitlines()))
        self.assertEqual(len(cli.MENU), 27)
        self.assertEqual(cli.MENU[19][1], 'ssl')
        self.assertIn('Panel state: Running', lines)
        self.assertIn('Start automatically: Yes', lines)
        self.assertIn('xray state: Running', lines)
        self.assertEqual([label for label, _ in cli.MENU][11:16],
                         ['Start', 'Stop', 'Restart', 'Restart Xray', 'Check Status'])

    def test_fresh_port_choice_and_summary(self):
        self.setup_fixtures()
        with patch.dict(os.environ, NODAL_INITIAL_SETUP='1'):
            self.wizard('y','54444','1','panel.example.org','me@example.org','192.0.2.3','y','yes','n')
        self.assertEqual(cli.current()['PANEL_PORT'],'54444')
        self.assertIn('Panel Installation Complete!', self.output.getvalue())
        self.assertIn('https://panel.example.org:54444/', self.output.getvalue())
        self.command('base-path','somePath')
        self.assertIn('https://panel.example.org:54444/somePath/', self.output.getvalue())
        with self.assertRaises(ValueError):
            self.command('base-path','..')
        self.command('base-path','/')
        self.assertEqual(cli.current()['PANEL_PATH'], '')

    def test_dns_challenge_uses_protected_file(self):
        self.setup_fixtures()
        response = SimpleNamespace(stdout='install ok installed')
        with patch.object(cli.shutil, 'which', return_value='/usr/bin/certbot'), \
             patch.object(cli.subprocess, 'run', return_value=response), \
             patch('getpass.getpass',return_value='disposable-token-for-unit-test') as hidden:
            self.wizard('2','panel.example.org','me@example.org','192.0.2.3','n','yes','n')
            self.assertIn('--dns-cloudflare',self.issue.call_args.args)
            self.assertNotIn('--standalone',self.issue.call_args.args)
            self.assertNotIn(hidden.return_value,str(self.issue.call_args)+self.output.getvalue())
            options=cli.cloudflare_options('panel.example.org')
            hidden.assert_called_once()
            self.assertEqual(stat.S_IMODE(Path(options[2]).stat().st_mode),0o600)

    def test_panel_and_clients_remain_separate(self):
        def fake_pair(role, domain, paths):
            return {f'{cli.FOLDERS[role]}/{name}': domain.encode() for name in cli.TLS_NAMES}

        with patch.object(cli, 'certificate', side_effect=fake_pair):
            self.command('panel', 'Panel.example.org', 'chain', 'key', '--allow',
                         '192.0.2.1,192.0.2.1,198.51.100.0/24')
            self.command('clients', 'node.example.org', 'chain', 'key', '9443', 'public')
        got = cli.current()
        self.assertEqual(got['PANEL_PORT'], '54321')
        self.assertEqual(got['PANEL_ALLOW'], '192.0.2.1,198.51.100.0/24')
        self.assertEqual(got['PANEL_DOMAIN'], 'panel.example.org')
        self.assertEqual(got['PUBLIC'], '1')
        self.assertEqual(got['SUB_PORT'], '9443')
        client_key = self.etc / 'tls' / 'privkey.pem'
        panel_key = self.etc / 'panel-tls' / 'privkey.pem'
        self.assertEqual(stat.S_IMODE(panel_key.stat().st_mode), 0o640)
        self.assertEqual(stat.S_IMODE(self.conf.stat().st_mode), 0o600)
        self.assertEqual(panel_key.read_bytes(), b'panel.example.org')
        for args in (('port', '9443'), ('allow', '0.0.0.0/0'), ('subscriptions', '54321'),
                     ('port', '8765'), ('port', '0'), ('port', '18765')):
            with self.assertRaises(ValueError):
                self.command(*args)
            self.assertEqual(cli.current(), got)
        self.command('allow', '203.0.113.1')
        self.command('port', '55443')
        self.assertIn('https://panel.example.org:55443/', self.output.getvalue())
        self.command('panel-off')
        self.assertFalse(panel_key.exists())
        self.assertEqual(client_key.read_bytes(), b'node.example.org')
        self.assertEqual(cli.current()['PANEL_PORT'], '0')
        self.assertEqual(cli.current()['PUBLIC'], '1')

    def test_fail_closed(self):
        for raw in (b'NODAL_PUBLIC=0\nNODAL_PUBLIC=1', b'PATH=/tmp', b'NODAL_X=1'):
            with self.assertRaises(ValueError):
                cli.parse_config(raw)
        for domain, allow in (('panel.example.org', ''), ('https://panel.example.org', '192.0.2.2'),
                              ('panel.example.org', '192.0.2.2\nNODAL_PUBLIC=1')):
            with self.assertRaises(ValueError):
                self.command('panel', domain, 'chain', 'key', '--allow', allow)
        self.system.assert_not_called()

    def test_restart_failure_rolls_back_configuration_and_keys(self):
        old = self.conf.read_bytes()
        self.ready.side_effect = [ValueError('unhealthy'), None]
        with self.assertRaisesRegex(ValueError, 'rolled back'):
            cli.apply({cli.CONFIG: b'replacement', 'tls/privkey.pem': b'key'})
        self.assertEqual(self.conf.read_bytes(), old)
        self.assertFalse((self.etc / 'tls' / 'privkey.pem').exists())
        self.assertEqual(self.system.call_args_list.count(call('restart')), 2)

    def test_stopped_service_stays_stopped(self):
        self.system.return_value = 'inactive'
        cli.apply({'pin': b'Z'*48})
        self.assertEqual(self.pin.read_bytes(), b'Z'*48)
        self.system.assert_called_once_with('is-active', query=True)
        self.ready.assert_not_called()

    def test_backup_restore_and_rollback_copy(self):
        path = cli.backup()
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        with self.assertRaises(FileExistsError):
            cli.backup(path)
        self.pin.write_bytes(b'Y'*48)
        self.command('restore', str(path), '--yes')
        self.assertEqual(self.pin.read_bytes(), b'X'*48)
        backups = set(cli.BACKUPS.glob('*.json')) - {path}
        self.assertEqual(len(backups), 1)
        self.assertIn(call('stop'), self.system.call_args_list)
        self.assertEqual(stat.S_IMODE(self.state.stat().st_mode), 0o600)
        cli.restore(backups.pop())
        self.assertEqual(self.pin.read_bytes(), b'Y'*48)

    def test_reject_untrusted_or_damaged_backups_before_stop(self):
        path = cli.backup()
        with self.assertRaises(ValueError):
            self.command('restore', str(path))
        path.chmod(0o644)
        with self.assertRaises(ValueError):
            cli.restore(path)
        path.chmod(0o600)
        doc = json.loads(path.read_bytes())
        doc['files']['pin'] = ''
        path.write_text(json.dumps(doc))
        with self.assertRaisesRegex(ValueError, 'checksum'):
            cli.restore(path)
        doc['files']['../outside'] = ''
        path.write_text(json.dumps(doc))
        with self.assertRaisesRegex(ValueError, 'contents'):
            cli.restore(path)
        self.system.assert_not_called()

    def test_restart_xray_targets_main_process(self):
        with patch.object(cli, 'child_pid', side_effect=['1234', '1235']):
            self.command('restart-xray')
        self.system.assert_called_once_with('kill', '--kill-who=main', '--signal=SIGUSR1')
        self.ready.assert_called_once_with('1234')

    def test_intentionally_paused_health_skips_stats_until_resume(self):
        state = initial()
        state['paused'] = True
        self.state.write_text(json.dumps(state))
        with patch.object(cli.http.client, 'HTTPConnection') as connection, \
                patch.object(cli.subprocess, 'run') as run:
            def replies():
                return [SimpleNamespace(status=200, read=lambda: b'Nodal'),
                        SimpleNamespace(status=401)]
            connection.return_value.getresponse.side_effect = replies() * 3
            cli.health()
            run.assert_not_called()
            with self.assertRaisesRegex(ValueError, 'resume'):
                cli.health('0')
            state['paused'] = False
            self.state.write_text(json.dumps(state))
            with patch.object(cli, 'child_pid', return_value='4321'):
                cli.health('0')
            run.assert_called_once()

    def test_reset_pin_requires_matching_hidden_prompts(self):
        original = self.pin.read_bytes()
        with patch.object(cli.server.getpass, 'getpass', side_effect=['186427', '538291']):
            with self.assertRaisesRegex(ValueError, 'differ'):
                self.command('reset-pin')
        self.assertEqual(self.pin.read_bytes(), original)
        self.system.assert_not_called()
        with patch.object(cli.server.getpass, 'getpass', side_effect=['186427', '186427']):
            self.command('reset-pin')
        self.assertNotEqual(self.pin.read_bytes(), original)
        self.assertEqual(len(self.pin.read_bytes()), 48)
        self.assertEqual(stat.S_IMODE(self.pin.stat().st_mode), 0o600)
        self.assertNotIn('186427', self.output.getvalue())
        self.ready.assert_called_once()

    def test_restore_failed_start_recovers_all_files(self):
        path = cli.backup()
        self.pin.write_bytes(b'Y'*48)
        state = initial()
        state['revision'] = 9
        self.state.write_text(json.dumps(state))
        before = cli.snapshot(cli.FILES)
        self.ready.side_effect = [ValueError('bad start'), None]
        with self.assertRaisesRegex(ValueError, 'rolled back'):
            cli.restore(path)
        self.assertEqual(cli.snapshot(cli.FILES), before)
        self.assertEqual(self.ready.call_count, 2)

    @patch.object(cli, 'display_menu')
    def test_menu_cancel_and_exit(self, *_):
        with patch('builtins.input', side_effect=['12', 'n', '0']):
            cli.menu(cli.parser())
        self.system.assert_not_called()

    def test_certbot_owns_only_selected_lineage(self):
        pair = {f'panel-tls/{name}': b'fresh' for name in cli.TLS_NAMES}
        with patch.object(cli, 'certbot') as acme, patch.object(cli, 'certificate', return_value=pair):
            self.command('certbot', 'panel', 'panel.example.org', '--email', 'me@example.org',
                         '--allow', '192.0.2.3')
            args = acme.call_args.args
            self.assertIn('--standalone', args)
            self.assertEqual(args[args.index('--deploy-hook')+1], '/usr/local/bin/nodal deploy')
            self.assertEqual(cli.current()['PANEL_ACME'], '1')
            self.command('renew')
            acme.assert_called_with('renew', '--cert-name', 'nodal-panel-panel.example.org')
        with patch.object(cli, 'certificate') as cert:
            cli.deploy(str(cli.LIVE / 'other-certificate'))
            cert.assert_not_called()
            self.command('panel-off')
            cli.deploy(str(cli.LIVE / 'nodal-panel-panel.example.org'))
            cert.assert_not_called()

    def test_update_requires_confirmation_and_exact_bytes(self):
        script = self.root / 'release.sh'
        data = b'#!/usr/bin/env bash\n# Nodal Standalone test\nNODAL_PACKAGE\n'
        script.write_bytes(data)
        digest = cli.hashlib.sha256(data).hexdigest()
        argv = ['update', str(script), '--sha256']
        with patch.object(cli.subprocess, 'run') as execute, patch.object(cli, 'backup') as backup:
            with self.assertRaisesRegex(ValueError, 'yes'):
                self.command(*argv, digest)
            with self.assertRaisesRegex(ValueError, 'mismatch'):
                self.command(*argv, '0'*64, '--yes')
            script.write_bytes(b'#!/bin/sh\n')
            with self.assertRaisesRegex(ValueError, 'standalone installer'):
                self.command(*argv, cli.hashlib.sha256(script.read_bytes()).hexdigest(), '--yes')
            execute.assert_not_called()
            backup.assert_not_called()
            script.write_bytes(data)

            def verify_stage(cmd, **kwargs):
                self.assertEqual(cmd[0], '/bin/bash')
                self.assertEqual(kwargs['env']['NODAL_SKIP_SETUP'], '1')
                self.assertNotEqual(cmd[1], str(script))
                self.assertEqual(Path(cmd[1]).read_bytes(), data)
                self.assertTrue(kwargs['check'])
                if len(cmd) == 3:
                    self.assertEqual(cmd[-1], '--verify-only')
                    backup.assert_not_called()
                    script.write_bytes(b'modified after preflight')
                else:
                    backup.assert_called_once()

            execute.side_effect = verify_stage
            self.command(*argv, digest, '--yes')
            self.assertEqual(execute.call_count, 2)
            self.ready.assert_called_once()

    def test_uninstall_confirmation_and_file_scope(self):
        (self.app / '.standalone').touch()
        cli.COMMAND.write_bytes(b'exec python3 /opt/nodal/cli.py')
        cli.UNIT_PATH.write_bytes(b'ExecStart=python3 /opt/nodal/server.py')
        with patch.object(cli.subprocess, 'run') as execute, patch.object(cli, 'backup') as backup, \
                patch.object(Path, 'unlink', autospec=True) as unlink:
            with self.assertRaisesRegex(ValueError, 'yes'):
                self.command('uninstall')
            self.system.assert_not_called()
            execute.assert_not_called()
            with patch.object(cli, 'backup', side_effect=OSError('storage full')):
                with self.assertRaisesRegex(OSError, 'storage full'):
                    self.command('uninstall', '--yes')
            unlink.assert_not_called()
            self.assertEqual(self.system.call_args_list[-1], call('start'))
            self.command('uninstall', '--yes')
            backup.assert_called_once()
            self.assertEqual(self.system.call_args_list[-1], call('disable'))
            removed = {c.args[0] for c in unlink.call_args_list}
            self.assertEqual(removed, {self.app / name for name in cli.PROGRAM} | {cli.UNIT_PATH, cli.COMMAND})
            self.assertTrue({self.state, self.pin, self.conf, self.app / '.standalone',
                             self.app / 'geoip.dat', self.app / 'extra'}.isdisjoint(removed))
            execute.assert_called_once_with(['systemctl', 'daemon-reload'], check=True, timeout=45)

    def test_geo_hash_probe_selectors_and_rollback(self):
        path = self.root / 'db.dat'
        data = bytes.fromhex('0a0e0a02555312080a04010203001018')
        path.write_bytes(data)
        digest = cli.hashlib.sha256(data).hexdigest()
        argv = ['geo', 'install', 'geoip', str(path), '--sha256']
        target = self.app / 'geoip.dat'
        with patch.object(cli.subprocess, 'run') as execute:
            with self.assertRaisesRegex(ValueError, 'mismatch'):
                self.command(*argv, '0'*64, '--yes')
            execute.assert_not_called()
            execute.return_value.returncode = 1
            with self.assertRaisesRegex(ValueError, 'rejected'):
                self.command(*argv, digest, '--yes')
            self.assertFalse(target.exists())
            self.system.assert_not_called()
            execute.return_value.returncode = 0
            self.command(*argv, digest, '--yes')
            self.assertEqual(execute.call_args.kwargs['user'], 'nodal')
            self.assertIn(b'geoip:US', execute.call_args.kwargs['input'])
            self.assertEqual(target.read_bytes(), data)
            self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o644)
            self.command('geo', 'status')
            self.assertIn(digest, self.output.getvalue())
            self.ready.side_effect = [ValueError('not ready'), None]
            with self.assertRaisesRegex(ValueError, 'rolled back'):
                self.command('geo', 'remove', 'geoip', '--yes')
            self.assertEqual(target.read_bytes(), data)
            state = initial()
            state['routing'] = {'rules': [{'ip': ['geoip:US'], 'outboundTag': 'deny'}]}
            self.state.write_text(json.dumps(state))
            with self.assertRaisesRegex(ValueError, 'rules'):
                self.command('geo', 'remove', 'geoip', '--yes')
            self.assertEqual(target.read_bytes(), data)

    def test_real_certificate_name_key_and_trust(self):
        # Two disposable keys, no network or modifications to the trust store.
        chain = self.root / 'test.pem'
        key = self.root / 'key.pem'
        other = self.root / 'other.pem'
        subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '1',
                        '-keyout', str(key), '-out', str(chain), '-subj', '/CN=panel.example.org',
                        '-addext', 'subjectAltName=DNS:panel.example.org'],
                       check=True, capture_output=True)
        subprocess.run(['openssl', 'genrsa', '-out', str(other), '2048'], check=True, capture_output=True)
        with self.assertRaisesRegex(ValueError, 'trust'):
            cli.certificate('panel', 'panel.example.org', [chain, key])
        with patch.dict(os.environ, SSL_CERT_FILE=str(chain)):
            cli.certificate('panel', 'panel.example.org', [chain, key])
            with self.assertRaisesRegex(ValueError, 'DNS name'):
                cli.certificate('panel', 'wrong.example.org', [chain, key])
            with self.assertRaisesRegex(ValueError, 'matching'):
                cli.certificate('panel', 'panel.example.org', [chain, other])


if __name__ == '__main__':
    unittest.main()

"""Exercise the host menu without contacting any host tools or network."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import call, patch

import cli
import hostmenu as menu


class HostUtilities(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        enter = stack.enter_context
        folder = Path(enter(tempfile.TemporaryDirectory()))
        enter(patch.object(menu, 'BBR_BACKUP', folder / 'previous.json'))
        self.output = enter(contextlib.redirect_stdout(io.StringIO()))
        self.run = enter(patch.object(menu.subprocess, 'run'))
        self.query = enter(patch.object(menu, 'output'))
        self.binary = enter(patch.object(menu.shutil, 'which', side_effect=lambda name: '/usr/bin/' + name))
        enter(patch.dict(menu.os.environ, SSH_CLIENT='', SSH_CONNECTION=''))

    def choose(self, action, *answers):
        with patch('builtins.input', side_effect=answers):
            menu.run(action)

    def test_ssh_only_prints_a_loopback_command(self):
        self.choose('ssh', 'user@server.test', '', '', '')
        self.assertIn('-p 22 -L 127.0.0.1:9876:127.0.0.1:8765 user@server.test', self.output.getvalue())
        self.assertIn('http://127.0.0.1:9876/', self.output.getvalue())
        self.choose('ssh', 'user@server.test', '12345', '54321', '2222')
        self.assertIn('-p 2222 -L 127.0.0.1:12345:127.0.0.1:54321', self.output.getvalue())
        for args in (['-oProxyCommand=bad'], ['user@host', '', '18765', ''], ['user@host', '80', '', '']):
            with self.assertRaises(ValueError):
                self.choose('ssh', *args)
        self.run.assert_not_called()
        self.query.assert_not_called()

    def test_speedtest_checks_provider_and_consent_without_accepting_terms(self):
        self.binary.side_effect = None
        self.binary.return_value = None
        self.choose('speedtest')
        self.assertIn('speedtest.net/apps/cli', self.output.getvalue())
        self.binary.return_value = '/usr/bin/speedtest'
        self.query.return_value = 'speedtest-cli 2'
        self.choose('speedtest')
        self.query.return_value = 'Speedtest by Ookla'
        self.choose('speedtest', '')
        self.run.assert_not_called()
        self.choose('speedtest', 'yes')
        self.run.assert_called_once_with(['/usr/bin/speedtest'], check=True, timeout=240)

    def test_ufw_rules_from_panel_and_public_tcp_only(self):
        state = dict(items=[
            dict(port=8443+i, network=net, enabled=True, clients=[dict(enabled=True)])
            for i, net in enumerate(['tcp', 'kcp', 'hysteria', 'ws'])])
        state['items'][3]['listen'] = '127.0.0.1'
        conf = dict(cli.DEFAULTS, PANEL_ALLOW='127.0.0.1,192.0.2.8,198.51.100.0/28', PANEL_PORT='54321',
                    SUB_PORT='9443', PUBLIC='1')
        with patch.object(cli, 'current', return_value=conf), patch.object(cli, 'validate', return_value=conf), \
                patch.object(cli, 'read_file', return_value=json.dumps(state)):
            self.assertEqual(set(menu.tcp_rules()), {(54321, '192.0.2.8'), (54321, '198.51.100.0/28'),
                                                     (8443, menu.PUBLIC), (9443, menu.PUBLIC)})
            conf['PUBLIC'] = '0'
            self.assertEqual(set(menu.tcp_rules()), {(54321, '192.0.2.8'), (54321, '198.51.100.0/28')})

            conf['PANEL_ALLOW']='any'
            self.assertEqual(menu.tcp_rules(), {(54321, menu.PUBLIC): 'HTTPS panel'})

    def test_managed_low_port(self):
        status='[ 1] 443/tcp ALLOW IN Anywhere # Nodal-443-0.0.0.0/0'
        self.assertEqual(menu.managed(status),{(443,menu.PUBLIC):'1'})

    def test_ufw_never_enables_or_changes_ssh_or_unmanaged_rules(self):
        self.query.return_value = 'Status: inactive'
        self.choose('firewall')
        status = 'Status: active\n[ 1] 54321/tcp  ALLOW IN    192.0.2.8  # Managed elsewhere'
        self.query.side_effect = lambda binary, *args: (status if binary == 'ufw' else
            'LISTEN 0 10 0.0.0.0:2222 0.0.0.0:* users:(("sshd",pid=11,fd=5))')
        with patch.object(menu, 'tcp_rules', return_value={(2222, menu.PUBLIC): 'Client inbound'}):
            self.choose('firewall', '3')
        self.choose('firewall', '4')
        with patch.object(menu, 'tcp_rules', return_value={(54321, '192.0.2.8'): 'Panel'}):
            self.choose('firewall', '3', '1', 'y')
        self.run.assert_not_called()

    def test_ufw_confirmation_specific_source_and_tagged_revoke(self):
        status = 'Status: active\n[ 1] 22/tcp  ALLOW IN  Anywhere'
        self.query.side_effect = lambda binary, *args: status if binary == 'ufw' else ''
        with patch.object(menu, 'tcp_rules', return_value={(54321, '192.0.2.8'): 'Panel'}):
            self.choose('firewall', '3', '1', '')
            self.run.assert_not_called()
            self.choose('firewall', '3', '1', 'y')
        self.assertEqual(self.run.call_args.args[0], ['ufw', 'allow', 'proto', 'tcp', 'from', '192.0.2.8',
                         'to', '0.0.0.0/0', 'port', '54321', 'comment', 'Nodal-54321-192.0.2.8'])
        status += '\n[ 2] 54321/tcp  ALLOW IN  192.0.2.8  # Nodal-54321-192.0.2.8'
        self.choose('firewall', '4', '1', 'y')
        self.assertEqual(self.run.call_args.args[0], ['ufw', 'delete', 'allow', 'proto', 'tcp', 'from',
                         '192.0.2.8', 'to', '0.0.0.0/0', 'port', '54321', 'comment', 'Nodal-54321-192.0.2.8'])

    def test_ufw_aborts_on_concurrent_edits(self):
        status = 'Status: active\n[ 1] 8443/tcp ALLOW IN Anywhere # Nodal-8443-0.0.0.0/0'
        self.query.side_effect = [status, '', 'Status: active']
        with self.assertRaisesRegex(ValueError, 'changed'):
            self.choose('firewall', '4', '1', 'y')
        self.run.assert_not_called()

    def test_bbr_consent_and_exact_revert(self):
        old = {menu.TCP: 'reno', menu.QUEUE: 'fq_codel'}
        now = dict(old)

        def sysctl(name, mode, param):
            self.assertEqual(name, 'sysctl')
            if mode == '-n':
                return now[param]
            key, value = param.split('=')
            now[key] = value
            return ''

        self.query.side_effect = sysctl
        self.choose('bbr', '1', '')
        self.assertFalse(menu.BBR_BACKUP.exists())
        self.assertEqual(now, old)
        self.choose('bbr', '1', 'yes')
        self.assertEqual(now, {menu.TCP: 'bbr', menu.QUEUE: 'fq'})
        self.assertEqual(json.loads(menu.BBR_BACKUP.read_bytes()), old)
        self.choose('bbr', '2', 'n')
        self.assertTrue(menu.BBR_BACKUP.exists())
        self.choose('bbr', '2', 'y')
        self.assertFalse(menu.BBR_BACKUP.exists())
        self.assertEqual(now, old)

    def test_bbr_partial_failure_rolls_back(self):
        self.query.side_effect = ['cubic', 'fq_codel', '', subprocess.CalledProcessError(1, 'sysctl'),
                                  '', 'cubic', 'fq_codel']
        with self.assertRaises(subprocess.CalledProcessError):
            self.choose('bbr', '1', 'y')
        self.assertIn(call('sysctl', '-w', menu.TCP + '=cubic'), self.query.call_args_list)
        self.assertFalse(menu.BBR_BACKUP.exists())


if __name__ == '__main__':
    unittest.main()

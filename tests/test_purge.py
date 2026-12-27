"""Guardrails for the purge entry points. No host operations."""
import contextlib
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import call, patch
import cli
import purge


class Removal(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        enter = stack.enter_context
        self.root = Path(enter(tempfile.TemporaryDirectory())).resolve()
        self.app = self.root/'opt'
        self.app.mkdir()
        self.marker = self.app/'.standalone'
        self.marker.touch()
        self.le = self.root/'le'
        self.renew = self.le/'renewal'
        self.renew.mkdir(parents=True)
        self.unit = self.root/'nodal.service'
        self.unit.write_text('ExecStart=/usr/bin/python3 -EsB /opt/nodal/server.py\n')
        enter(patch.multiple(purge, APP=self.app, ETC=self.root/'etc', CMD=self.root/'cmd',
                             SYSTEM=self.root, LE=self.le, RUNTIME=self.root/'runtime',
                             STATE=self.root/'state', BACKUPS=self.root/'backups', BBR=self.root/'bbr'))
        self.run = enter(patch.object(purge,'run'))
        self.check_trees = purge.check_trees
        self.check = enter(patch.object(purge,'check_trees'))
        self.uid = enter(patch.object(purge,'owned', wraps=self.user_owned))

    @staticmethod
    def user_owned(path, directory=False):
        # Allow disposable user-owned paths in a non-root test process.
        if path.lstat().st_uid!=os.geteuid() or path.is_symlink() or path.is_dir()!=directory:
            raise ValueError('Unsafe path')

    def test_explicit_opt_in(self):
        with self.assertRaisesRegex(ValueError,'yes'):
            cli.run(cli.parser().parse_args(['uninstall','--purge']))
        self.run.assert_not_called()
        with patch('builtins.input',return_value='PURGE'):
            self.assertEqual(cli.menu_args('uninstall'),['uninstall','--purge','--yes'])
        with patch('builtins.input',return_value='UNINSTALL'):
            self.assertEqual(cli.menu_args('uninstall'),['uninstall','--yes'])

    def fake_marker(self,path):
        info=path.stat(follow_symlinks=False)
        if path!=self.marker:
            return info
        from types import SimpleNamespace
        return SimpleNamespace(st_mode=info.st_mode,st_uid=0,st_nlink=info.st_nlink)

    def test_refuse_wrong_installation(self):
        self.marker.chmod(0o660)
        with patch.object(Path,'lstat',autospec=True,side_effect=self.fake_marker):
            self.assertEqual(purge.plan()[2],[self.unit])
        self.marker.unlink()
        self.marker.symlink_to(self.unit)
        with self.assertRaises(ValueError):
            purge.plan()
        self.marker.unlink()
        self.marker.touch()
        self.unit.write_text('ExecStart=/opt/different\n')
        with self.assertRaises(ValueError):
            purge.plan()
        self.marker.unlink()
        with self.assertRaises(FileNotFoundError):
            purge.plan()
        self.run.assert_not_called()

    def test_mount_and_directory_redirect(self):
        with patch.object(Path,'read_text',return_value=f'1 2 3 / {self.app}/web rw - ignored'):
            with self.assertRaises(ValueError):
                self.check_trees([self.app])
        link=self.root/'link'
        link.symlink_to(self.app)
        with self.assertRaises(ValueError):
            self.check_trees([link])

    def test_certbot_ownership(self):
        name='nodal-panel-test.example.org'
        conf=self.renew/(name+'.conf')
        live=self.le/'live'/name
        data=f'archive_dir = {self.le}/archive/{name}\n'
        for key in ('cert','privkey','chain','fullchain'):
            data+=f'{key} = {live}/{key}.pem\n'
        conf.write_text(data)
        purge.certificates()
        self.run.assert_not_called()
        conf.write_text(data+'renew_hook = /usr/local/bin/nodal deploy\n')
        purge.certificates()
        self.run.assert_called_once_with('certbot','delete','--cert-name',name,'--non-interactive')
        conf.write_text(conf.read_text().replace('privkey.pem','another.pem'))
        with self.assertRaises(ValueError):
            purge.certificates()
        self.run.assert_called_once()

    def test_tagged_firewall_and_ssh(self):
        status = ('[1] 54321/tcp ALLOW IN 192.0.2.1 # Nodal-54321-192.0.2.1\n'
                  '[2] 8080/tcp ALLOW IN Anywhere\n'
                  '[3] 2222/tcp ALLOW IN Anywhere # Nodal-2222-0.0.0.0/0\n'
                  '[4] 8443/tcp ALLOW IN Anywhere # Nodal-8433-0.0.0.0/0\n')
        self.run.side_effect=[status,'',None,'LISTEN 0 1 0.0.0.0:2222 *:* users:(("sshd",pid=10))']
        with patch.object(purge.shutil,'which',return_value='/usr/sbin/ufw'):
            purge.firewall()
        changes=[x for x in self.run.call_args_list if x.args[:2]==('ufw','delete')]
        self.assertEqual(changes,[call('ufw','delete','allow','proto','tcp','from','192.0.2.1',
                                       'to','0.0.0.0/0','port','54321','comment','Nodal-54321-192.0.2.1')])

    def test_shared_dns_token(self):
        dns=self.le/'nodal-dns'
        dns.mkdir()
        path=dns/('f'*64+'.ini')
        path.write_text('dns_cloudflare_api_token = test')
        (self.renew/'elsewhere.conf').write_text(f'dns_cloudflare_credentials = {path}')
        purge.certificates()
        self.assertTrue(path.is_file())
        self.run.assert_not_called()

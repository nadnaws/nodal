"""Simulate a fresh service-token enrollment. Never install packages here."""
import contextlib
import io
from pathlib import Path
import tempfile
from types import SimpleNamespace
from unittest.mock import patch, Mock
import unittest
import xml.etree.ElementTree as ET
import cli
import warp_setup as ws


def trace():
    return dict(direct=dict(ip='192.0.2.2',country='SG',ms=33,ok=True,warp=False),
                warp=dict(ip='192.0.2.4',country='SG',ms=22,ok=True,warp=True))


class Setup(unittest.TestCase):
    def setUp(self):
        stack=contextlib.ExitStack()
        self.addCleanup(stack.close)
        folder=Path(stack.enter_context(tempfile.TemporaryDirectory()))
        for key,name in [('ROOT','state'),('KEY','test.gpg'),('REPO','repo.list')]:
            stack.enter_context(patch.object(ws,key,folder/name))
        self.stdout=stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        stack.enter_context(patch.object(ws.sys.stdin,'isatty',return_value=True))
        stack.enter_context(patch.object(ws.sys.stdout,'isatty',return_value=True))
        self.run=stack.enter_context(patch.object(ws.subprocess,'run'))
        self.which=stack.enter_context(patch.object(ws.shutil,'which',return_value=None))
        self.compare=stack.enter_context(patch.object(ws.warp,'compare',return_value=trace()))
        self.hide=stack.enter_context(patch.object(ws.getpass,'getpass',side_effect=['user.access','sensitive&hidden']))
        stack.enter_context(patch('builtins.input',return_value='test-team'))
        stack.enter_context(patch('socket.create_connection'))
        stack.enter_context(patch.object(ws.platform,'freedesktop_os_release',return_value={'ID':'ubuntu','VERSION_CODENAME':'jammy'}))
        self.fetch=stack.enter_context(patch.object(ws.subprocess,'check_output',side_effect=[b'key',b'valid key']))

    def test_fresh_headless_proxy(self):
        with patch.object(ws.ROOT.__class__,'lstat',return_value=SimpleNamespace(st_uid=0,st_mode=0o040700)):
            ws.setup(lambda _:True)
        path=ws.ROOT/'mdm.xml'
        self.assertEqual(path.stat().st_mode&0o777,0o600)
        fields=list(ET.fromstring(path.read_bytes()))
        config={k.text:v.text for k,v in zip(fields[::2],fields[1::2])}
        self.assertEqual(config['organization'],'test-team')
        self.assertEqual(config['auth_client_secret'],'sensitive&hidden')
        self.assertEqual((config['service_mode'],config['warp_tunnel_protocol'],config['proxy_port']),
                         ('proxy','masque','40000'))
        self.assertIn('signed-by=',ws.REPO.read_text())
        self.assertIn('jammy main',ws.REPO.read_text())
        self.assertIn('cloudflare-mesh',str(self.run.call_args_list))
        self.assertNotIn('sensitive',self.stdout.getvalue()+str(self.run.call_args_list))
        self.compare.assert_called_once()

    def test_existing_and_cancel(self):
        ws.setup(lambda _:False)
        self.which.return_value='/usr/bin/warp-cli'
        ws.setup(None)
        self.which.return_value=None
        ws.ROOT.mkdir()
        ws.setup(None)
        self.hide.assert_not_called()
        self.fetch.assert_not_called()
        self.run.assert_not_called()
        self.compare.assert_not_called()

    def test_no_overwrite_or_credential_injection(self):
        ws.REPO.write_bytes(b'other')
        with self.assertRaises(ValueError):
            ws._install()
        self.assertEqual(ws.REPO.read_bytes(),b'other')
        ws.KEY.symlink_to(ws.REPO)
        with self.assertRaises(FileExistsError):
            ws._create(ws.KEY,b'new',0o600)
        self.assertEqual(ws.REPO.read_bytes(),b'other')
        for inputs in [('team.cloud','id','secret'),('team','id',''),('team','\n','secret')]:
            with self.assertRaises(ValueError):
                ws._profile(*inputs)

    def test_cli_and_failed_verification(self):
        cli.run(cli.parser().parse_args(['warp','check']))
        self.assertIn('WARP verified',self.stdout.getvalue())
        for which,change in [('direct',dict(warp=True)),('warp',dict(ok=False)),
                              ('warp',dict(warp=False)),('warp',dict(ip='192.0.2.2'))]:
            result=trace()
            result[which].update(change)
            self.compare.return_value=result
            with self.assertRaises(ValueError):
                ws.check()

    def test_cli_port_conflict(self):
        with patch.object(cli,'exclusive',return_value=contextlib.nullcontext()), \
             patch.object(cli,'current',return_value=cli.DEFAULTS), \
             patch.object(cli,'read_file',return_value=b'{"items":[{"port":40000}]}'):
            with self.assertRaisesRegex(ValueError,'40000'):
                cli.run(cli.parser().parse_args(['warp','setup']))
        self.run.assert_not_called()

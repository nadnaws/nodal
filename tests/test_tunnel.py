"""Private gateway settings, runtime boundary and failure behavior."""
import base64
import copy
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from test_engine import Fake, Store, Invalid
from engine import Core
import routing
import tunnel


class TunnelTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name)
        self.store=Store(tmp.name,Fake(),'example.test')
        self.key=base64.b64encode(os.urandom(32)).decode()
        self.health=dict(ready=True,checkedAt=int(time.time()*1000),uploadMbps=38,
                         latencyMs=29,jitterMs=4,lossPct=0,recoveries=1,history=[])
        self.config=dict(outbounds=[dict(protocol='warp',tag='warp')],
                         warpSettings=dict(mode='tunnel',privacy=True),
                         rules=[dict(network='tcp,udp',outboundTag='warp')])
        for key,path in [('ROOT',self.folder),('PEER',self.folder),('STATUS',self.folder/'health.json')]:
            p=patch.object(tunnel,key,path)
            p.start()
            self.addCleanup(p.stop)

    def ready(self):
        for name in ('client.key','server.pub'):
            path=self.folder/name
            path.write_text(self.key)
            path.chmod(0o640)
        tunnel.STATUS.write_text(json.dumps(self.health))
        self.assertTrue(tunnel.status()['ready'])

    def change(self,cfg):
        self.store.change(dict(action='routing',confirmed=True,revision=self.store.data['revision'],routing=cfg))

    def test_readiness_and_redaction(self):
        with self.assertRaisesRegex(Invalid,'gateway'):
            self.change(self.config)
        self.ready()
        self.change(self.config)
        compiled=self.store.core.applied
        self.assertNotIn('_nodalWarp',compiled)
        self.assertTrue(compiled['_nodalTunnel'])
        self.assertEqual(compiled['routing']['rules'][-1]['network'],'tcp,udp')
        runtime=Core._runtime(self.store.core,compiled)
        peer=runtime['outbounds'][-1]
        self.assertEqual(peer['protocol'],'wireguard')
        self.assertEqual(peer['settings']['peers'][0]['endpoint'],'127.0.0.1:40001')
        self.assertEqual(peer['settings']['secretKey'],self.key)
        self.assertNotIn('_nodalTunnel',runtime)
        for obj in (self.store.data,compiled,routing.redacted(compiled)):
            self.assertNotIn(self.key,json.dumps(obj))
        self.assertEqual(routing.redacted(runtime)['outbounds'][-1]['settings']['secretKey'],'[redacted]')
        (self.folder/'client.key').unlink()
        self.assertFalse(tunnel.status()['ready'])
        for validate in (False,True):
            locked=Core._runtime(self.store.core,compiled,validate=validate)
            self.assertEqual(locked['outbounds'][-1],dict(tag='warp',protocol='blackhole'))
        self.change({})
        self.assertNotIn('_nodalTunnel',self.store.core.applied)

    def test_invalid_and_unsafe_modes(self):
        self.ready()
        for settings in [None,[],dict(mode='proxy'),dict(mode='unknown'),dict(mode='tunnel',privacy=False)]:
            with self.subTest(settings=settings), self.assertRaises(Invalid):
                self.change(dict(self.config,warpSettings=settings))
        for fallback in ['internet','deny']:
            cfg=copy.deepcopy(self.config)
            cfg['balancers']=[dict(tag='pool',selector=['warp'],fallbackTag=fallback)]
            cfg['rules']=[dict(network='udp',balancerTag='pool')]
            if fallback=='internet':
                with self.assertRaises(Invalid):
                    self.change(cfg)
            else:
                self.change(cfg)
                self.assertEqual(self.store.core.applied['routing']['balancers'][0]['fallbackTag'],'deny')

    def test_metadata_is_bounded_and_fresh(self):
        self.health.update(license='sensitive',history=[dict(at=1,latencyMs=None,license='sensitive')]*80)
        self.ready()
        self.assertEqual(len(tunnel.status()['history']),60)
        self.assertNotIn('sensitive',json.dumps(tunnel.status()))
        for changes in [dict(checkedAt=self.health['checkedAt']-31000),dict(checkedAt=self.health['checkedAt']+5000),
                        dict(lossPct=101),dict(jitterMs=True),dict(uploadMbps=-1),dict(history=[{}])]:
            tunnel.STATUS.write_text(json.dumps(dict(self.health,**changes)))
            self.assertFalse(tunnel.status()['ready'])
        tunnel.STATUS.unlink()
        tunnel.STATUS.symlink_to(self.folder/'client.key')
        self.assertFalse(tunnel.status()['ready'])

    def test_keys_require_private_regular_files(self):
        self.ready()
        path=self.folder/'client.key'
        path.chmod(0o644)
        self.assertFalse(tunnel.provisioned())
        path.chmod(0o600)
        path.write_text('bad key')
        self.assertFalse(tunnel.provisioned())
        path.unlink()
        path.symlink_to(self.folder/'server.pub')
        self.assertFalse(tunnel.provisioned())

    def test_upload_bounds_and_setup_cancel(self):
        with patch('tunnel._owned',return_value=True),patch('tunnel._write') as write:
            for rate in (-1,10001,True,None):
                with self.assertRaises(ValueError):
                    tunnel.manage('upload',rate,None)
            write.assert_not_called()
            for rate in (0,38,10000):
                tunnel.manage('upload',rate,None)
                write.assert_called_with(self.folder/'gateway/upload',f'{rate}\n'.encode())
        with patch('tunnel._owned',return_value=False),patch.object(Path,'exists',return_value=True),patch('tunnel._build') as build:
            tunnel.setup(lambda prompt:False)
            build.assert_not_called()

    def test_container_isolation(self):
        with patch('tunnel.os.stat') as info:
            info.return_value.st_ino=77
            cmd=tunnel._command()
        self.assertIn('NODAL_HOST_NETNS=77',cmd)
        self.assertIn('127.0.0.1:40001:51820/udp',cmd)
        self.assertNotIn('--privileged',cmd)
        self.assertFalse(any('network=host' in x or 'client.key' in x for x in cmd))
        with patch.dict(os.environ,NODAL_HOST_NETNS='77'),patch.object(Path,'exists',return_value=True),patch.object(Path,'is_file',return_value=True),patch('tunnel.os.stat') as info:
            info.return_value.st_ino=77
            with self.assertRaises(ValueError):
                tunnel._client()

    def test_host_only_approves_after_enrollment_success(self):
        import subprocess
        from contextlib import ExitStack
        approvals=self.folder/'gateway'
        approvals.mkdir()
        approved=approvals/'approved'
        secret='synthetic-example-key'
        for failure in [True,False]:
            with self.subTest(failure=failure),ExitStack() as stack:
                approved.write_text('consumer')
                for name in ('_build','_keys','_owned','_running'):
                    stack.enter_context(patch.object(tunnel,name,return_value='container'))
                stack.enter_context(patch('tunnel.status',return_value={'ready':True}))
                stack.enter_context(patch('warp_setup._private',return_value=secret))
                stack.enter_context(patch.object(Path,'exists',return_value=True))
                stack.enter_context(patch('tunnel.shutil.which',return_value='/bin/tool'))
                def run(cmd,**kw):
                    self.assertNotIn(secret,str(cmd))
                    if 'exec' in cmd:
                        self.assertFalse(approved.is_file())
                        self.assertEqual(kw['input'],(secret+'\n').encode())
                        if failure:
                            raise subprocess.CalledProcessError(1,cmd)
                stack.enter_context(patch('tunnel.subprocess.run',side_effect=run))
                if failure:
                    with self.assertRaises(subprocess.CalledProcessError):
                        tunnel.setup(lambda _:True)
                    self.assertFalse(approved.is_file())
                else:
                    tunnel.setup(lambda _:True)
                    self.assertEqual(approved.read_text().strip(),'plus')

    def test_gateway_does_not_connect_while_waiting_for_plus(self):
        from contextlib import ExitStack
        with ExitStack() as stack:
            client=stack.enter_context(patch('tunnel._client')).return_value
            stack.enter_context(patch('tunnel.signal.signal'))
            stack.enter_context(patch.object(Path,'mkdir'))
            stack.enter_context(patch.object(Path,'read_text',side_effect=[FileNotFoundError(),'plus','plus']))
            accounts=stack.enter_context(patch('warp_setup._account',side_effect=['free','plus']))
            stack.enter_context(patch('tunnel.subprocess.run'))
            stack.enter_context(patch('tunnel.subprocess.Popen')).return_value.poll.side_effect=[None,None,None,1]
            def waiting(_):
                client.assert_not_called()
            stack.enter_context(patch('tunnel.time.sleep',side_effect=waiting))
            with self.assertRaisesRegex(ValueError,'Gateway process stopped'):
                tunnel._inside()
            self.assertEqual(accounts.call_count,2)
            self.assertEqual([c.args for c in client.call_args_list],
                             [('mode','warp+doh'),('tunnel','protocol','set','MASQUE'),('connect',)])

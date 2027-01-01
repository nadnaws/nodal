"""Client and listener deltas and the Xray 26.11.9 CLI acknowledgement contract."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import hotcore
from engine import Core, Invalid, account


def client(index,protocol='vless'):
    row=dict(protocol=protocol,method='aes-256-gcm',vision=protocol=='vless')
    return account(row,dict(id=f'{index:024x}',secret=f'fixture-secret-{index}'))


def inbound(protocol='vless',index=1):
    settings=dict(clients=[client(index,protocol)])
    if protocol=='vless':
        settings['decryption']='none'
    if protocol=='hysteria':
        settings['version']=2
    return dict(tag=f'{index:024x}',port=9000+index,protocol=protocol,settings=settings,
                streamSettings=dict(network='tcp',security='tls'))


def reply(*lines,code=0,stderr=b''):
    return subprocess.CompletedProcess([],code,('\n'.join(lines)+'\n').encode(),stderr)


def added(row,*users):
    lines=['processing inbound: '+row['tag']]
    for user in users:
        lines.extend(['add user: '+user['email'],'result: ok'])
    return reply(*lines,f'Added {len(users)} user(s) in total.')


class TestHotCore(unittest.TestCase):
    def setUp(self):
        self.core=SimpleNamespace(binary='fixture-xray',addr='unix:///private/control.sock',
                                  applied=dict(inbounds=[inbound()],routing={}))
        self.new=copy.deepcopy(self.core.applied)
        self.row=self.new['inbounds'][0]
        self.users=self.row['settings']['clients']
        self.users.append(client(2))
        fake=patch('hotcore.subprocess.run')
        self.run=fake.start()
        self.addCleanup(fake.stop)

    def test_only_new_accounts_on_stdin(self):
        for protocol in ('vless','vmess','trojan','shadowsocks','hysteria'):
            with self.subTest(protocol=protocol):
                self.core.applied=dict(inbounds=[inbound(protocol)])
                config=copy.deepcopy(self.core.applied)
                row=config['inbounds'][0]
                users=[client(i,protocol) for i in (2,3)]
                row['settings']['clients'].extend(users)
                before=copy.deepcopy((self.core.applied,config))
                result=added(row,*users)
                result.stdout=result.stdout.replace(b'\n',
                    b'\n2026/12/28 12:12:12.123456 [Warning] common/errors: The feature VMess is deprecated, etc.\n',1)
                self.run.return_value=result
                self.assertTrue(hotcore.apply(self.core,config))
                self.assertEqual(before,(self.core.applied,config))
                args,kwargs=self.run.call_args
                self.assertEqual(args[0],['fixture-xray','api','adu','--server='+self.core.addr,
                                          '-timeout','2','stdin:'])
                self.assertTrue(kwargs['capture_output'])
                self.assertLessEqual(kwargs['timeout'],4)
                pending=json.loads(kwargs['input'])['inbounds']
                self.assertEqual(pending,[dict(tag=row['tag'],port=row['port'],protocol=protocol,
                                              settings=dict(row['settings'],clients=users))])

    def test_removal_by_opaque_alias(self):
        self.core.applied,self.new=self.new,self.core.applied
        email=client(2)['email']
        self.run.return_value=reply('remove user: '+email,'Removed 1 user(s) in total.')
        self.assertTrue(hotcore.apply(self.core,self.new))
        args,kwargs=self.run.call_args
        self.assertEqual(args[0][2],'rmu')
        self.assertEqual(args[0][-2:],['-tag='+self.row['tag'],email])
        self.assertNotIn('fixture-secret',repr(args))
        self.assertIsNone(kwargs['input'])

    def test_reject_entire_change_before_first_rpc(self):
        for mutate in (
            lambda: self.new.update(routing={'changed':True}),
            lambda: self.row.update(port=9008),
            lambda: self.row['streamSettings'].update(network='ws'),
            lambda: self.row['settings'].update(decryption='changed'),
            lambda: self.users[0].update(id='rotated'),
            lambda: self.users[0].update(flow=''),
            lambda: self.users[1].update(email='-unsafe'),
            lambda: self.users[1].update(id=self.users[0]['id']),
            lambda: self.users.append(client(2)),
            lambda: self.users.clear(),
            lambda: self.new['inbounds'].clear(),
            lambda: self.new['inbounds'].append(inbound(index=3)),
            lambda: setattr(self.core,'addr','127.0.0.1:8080'),
        ):
            self.new=copy.deepcopy(self.core.applied)
            self.row=self.new['inbounds'][0]
            self.users=self.row['settings']['clients']
            self.users.append(client(2))
            mutate()
            self.assertFalse(hotcore.apply(self.core,self.new))
        self.run.assert_not_called()

    def test_unsupported_second_inbound_prevents_first_rpc(self):
        for protocol in ('http','mixed'):
            self.core.applied['inbounds'][1:]=[inbound(protocol,3)]
            self.new['inbounds'][1:]=[inbound(protocol,3)]
            self.new['inbounds'][1]['settings']['clients'].append(client(4,protocol))
            self.assertFalse(hotcore.apply(self.core,self.new))
        self.run.assert_not_called()

    def test_ambiguous_or_failed_responses_require_reload(self):
        ok=added(self.row,client(2)).stdout.decode().splitlines()
        for result in (reply(*ok,code=1),reply(*ok,stderr=b'failure'),
                       reply(*ok[:-1]),reply(*ok[:-1],'Added 0 user(s) in total.'),
                       reply(*ok,'unexpected'),added(self.row,client(3)),
                       subprocess.TimeoutExpired([],1),OSError()):
            self.run.side_effect=[result]
            self.assertFalse(hotcore.apply(self.core,self.new))

    def test_partial_removal_even_with_zero_exit_requires_reload(self):
        self.core.applied['inbounds'][0]['settings']['clients'].extend([client(3),client(4)])
        self.run.side_effect=[added(self.row,client(2)),
            reply('remove user: '+client(3)['email'],'remove user: '+client(4)['email'],
                  'rpc error','Removed 1 user(s) in total.')]
        self.assertFalse(hotcore.apply(self.core,self.new))
        self.assertEqual(self.run.call_count,2)

    def test_multiple_inbounds_share_one_add_command(self):
        self.core.applied['inbounds'].append(inbound('trojan',3))
        other=inbound('trojan',3)
        other['settings']['clients'].append(client(4,'trojan'))
        self.new['inbounds'].append(other)
        self.run.return_value=reply('processing inbound: '+self.row['tag'],
            'add user: '+client(2)['email'],'result: ok','processing inbound: '+other['tag'],
            'add user: '+client(4)['email'],'result: ok','Added 2 user(s) in total.')
        self.assertTrue(hotcore.apply(self.core,self.new))
        self.run.assert_called_once()
        rows=json.loads(self.run.call_args.kwargs['input'])['inbounds']
        self.assertEqual([r['settings']['clients'] for r in rows],[[client(2)],[client(4,'trojan')]])

    def test_batch_timeout_does_not_start_a_second_request(self):
        self.core.applied['inbounds'][0]['settings']['clients'].append(client(3))
        self.run.return_value=added(self.row,client(2))
        with patch('hotcore.time.monotonic',side_effect=[1,1,6]):
            self.assertFalse(hotcore.apply(self.core,self.new))
        self.run.assert_called_once()


class TestLiveListener(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.core=Core('fixture-xray',tmp.name)
        self.core.child=Mock()
        self.core.child.poll.return_value=None
        self.old=self.core.applied=dict(inbounds=[inbound()],routing={})
        self.new=copy.deepcopy(self.old)
        self.listener=inbound(index=2)
        self.listener['listen']='127.0.0.1'
        self.listener['streamSettings']['tlsSettings']=dict(certificates=[
            dict(certificateFile='/fixture/fullchain.pem',keyFile='/fixture/privkey.pem')])
        self.new['inbounds'].insert(0,self.listener)
        fake=patch('hotcore.subprocess.run')
        self.run=fake.start()
        self.addCleanup(fake.stop)
        probe=patch('hotcore.socket.socket')
        self.socket=probe.start()
        self.addCleanup(probe.stop)
        self.ack=reply('adding: '+self.listener['tag'],'{}','')

    def test_only_new_listener_on_stdin(self):
        before=copy.deepcopy((self.old,self.new))
        self.run.return_value=self.ack
        self.assertEqual(self.core.apply(self.new),'live')
        self.assertEqual((self.old,self.new),before)
        self.assertEqual(json.loads(self.core.file.read_text()),self.new)
        probe=self.socket.return_value.__enter__.return_value
        probe.bind.assert_called_once_with(('127.0.0.1',self.listener['port']))
        args,kwargs=self.run.call_args
        self.assertEqual(args[0],['fixture-xray','api','adi','--server='+self.core.addr,
                                  '-timeout','2','stdin:'])
        self.assertEqual(json.loads(kwargs['input']),dict(inbounds=[self.listener]))
        self.core.child.terminate.assert_not_called()

    def test_unsupported_or_mixed_changes_never_reach_xray(self):
        for mutate in (
            lambda cfg,row: cfg.update(routing={'changed':True}),
            lambda cfg,row: cfg['inbounds'][1].update(port=9010),
            lambda cfg,row: cfg['inbounds'].append(inbound(index=3)),
            lambda cfg,row: row.update(tag=inbound()['tag']),
            lambda cfg,row: row.update(port=inbound()['port']),
            lambda cfg,row: row.update(protocol='vmess'),
            lambda cfg,row: row['streamSettings'].update(network='grpc'),
            lambda cfg,row: row['streamSettings'].update(security='none'),
            lambda cfg,row: row['settings']['clients'].clear(),
            lambda cfg,row: row['settings']['clients'][0].update(email='-unsafe'),
        ):
            config=copy.deepcopy(self.new)
            mutate(config,config['inbounds'][0])
            self.assertFalse(hotcore.apply(self.core,config))
        self.socket.assert_not_called()
        self.run.assert_not_called()

    def test_occupied_port_preserves_running_child(self):
        self.socket.return_value.__enter__.return_value.bind.side_effect=OSError('busy')
        with self.assertRaises(Invalid) as error:
            self.core.apply(self.new)
        self.assertEqual(error.exception.code,503)
        self.assertIs(self.core.applied,self.old)
        self.core.child.terminate.assert_not_called()
        self.run.assert_called_once()  # only the candidate validation
        self.assertIn('-test',self.run.call_args.args[0])

    def test_unconfirmed_listener_requires_reload(self):
        tag='adding: '+self.listener['tag']
        for result in (reply(tag),reply(tag,'{"error":1}',''),reply(tag,'{}','',code=1),
                       reply(tag,'{}','',stderr=b'error'),reply('adding: '+inbound()['tag'],'{}',''),
                       subprocess.TimeoutExpired([],1)):
            self.run.side_effect=[result]
            self.assertFalse(hotcore.apply(self.core,self.new))

    def test_bind_race_falls_back_and_restores_previous_config(self):
        self.run.return_value=reply('failed to add inbound',code=1)
        with patch.object(self.core,'launch',side_effect=[OSError('busy'),None]) as launch, \
                self.assertRaises(Invalid):
            self.core.apply(self.new)
        self.assertEqual(launch.call_args_list,[call(self.new),call(self.old)])

    def test_failed_runtime_write_restores_previous_config(self):
        self.run.return_value=self.ack
        with patch('engine.atomic',side_effect=[None,OSError('full')]), \
                patch.object(self.core,'launch') as launch,self.assertRaises(OSError):
            self.core.apply(self.new)
        launch.assert_called_once_with(self.old)


if __name__=='__main__':
    unittest.main()

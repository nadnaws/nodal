"""Client deltas and the Xray 26.11.9 CLI acknowledgement contract."""
import copy
import json
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import hotcore
from engine import account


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


if __name__=='__main__':
    unittest.main()

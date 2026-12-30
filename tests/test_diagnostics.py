import copy
import json
import tempfile
import unittest
from unittest.mock import patch, Mock

import diagnostics as d
from test_engine import Fake, Invalid, Store


class Diagnostics(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.core=Fake()
        self.store=Store(temp.name,self.core,'example.org',sub_port=9443)
        self.change('quick-create',name='A',port=8443)
        self.monitor=self.store.routes

    def change(self,action,**kw):
        return self.store.change(dict(action=action,confirmed=True,revision=self.store.data['revision'],**kw))

    def test_exports_and_validation(self):
        row=self.store.data['items'][0]
        user=row['clients'][0]
        def export(fmt):
            return self.store.subscription(user['token'],fmt).decode()
        uri=export('uri')
        self.assertNotIn('routing',json.loads(export('xray')))
        self.change('routing',routing=dict(split=dict(domains=['full:mail.test','example.org'],ip=['2001:db8::/32','192.0.2.1'])))
        config=json.loads(export('xray'))
        self.assertEqual(config['routing']['rules'][0]['domain'],['full:mail.test','domain:example.org'])
        self.assertEqual(config['routing']['rules'][1]['ip'],['2001:db8::/32','192.0.2.1/32'])
        self.assertEqual(config['outbounds'][0]['protocol'],'vless')
        self.assertEqual(config['outbounds'][1]['tag'],'direct')
        self.assertNotIn('direct',[o['tag'] for o in self.core.applied['outbounds']])
        self.assertEqual(export('uri'),uri)
        yaml=export('clash')
        for rule in ['DOMAIN,mail.test,DIRECT','DOMAIN-SUFFIX,example.org,DIRECT',
                     'IP-CIDR6,2001:db8::/32,DIRECT,no-resolve','IP-CIDR,192.0.2.1/32,DIRECT,no-resolve']:
            self.assertLess(yaml.index(rule),yaml.index('MATCH,Nodal'))
        self.assertEqual(export('xray'),self.store._link(row,user,dict(format='xray')))
        before=copy.deepcopy(self.store.data)
        for value in (None,dict(ip=[None]),{'ip':['1.1.1.1/8']},dict(domains=['x.test,DIRECT']),dict(domains=['*.test']),
                      dict(domains=['full:domain:example.org']),dict(ip=['fe80::1%lo0']),dict(extra=True)):
            with self.assertRaises(Invalid):
                self.change('routing',routing={'split':value})
        self.assertEqual(self.store.data,before)

    def test_conflicts(self):
        rules=[dict(port='80-400',outboundTag='internet',enabled=False),
               dict(port='10-100',domain=['domain:example.org'],outboundTag='deny'),
               dict(port='80',domain=['full:x.example.org'],outboundTag='internet'),
               dict(domain=['old.test'],outboundTag='deny'),dict(domain=['old.test'],outboundTag='deny'),
               dict(ip=['192.0.2.0/24'],outboundTag='deny'),dict(ip=['192.0.2.34'],outboundTag='internet')]
        result=d.diagnose(self.store,dict(routing=dict(rules=rules)))
        self.assertEqual(result['index'],None)
        self.assertEqual(result['target'],'')
        issues=' '.join(result['warnings'])
        for text in ['Rule 3 is unreachable','substring','Rule 5 is redundant','Rule 7 is unreachable']:
            self.assertIn(text,issues)
        self.assertFalse(d.warnings(dict(rules=[dict(domain=['domain:x.org'],outboundTag='deny'),
                                               dict(domain=['full:notx.org'],outboundTag='internet')])))
        self.assertNotIn('routing',self.store.data)

    def test_partial_and_consecutive_ports(self):
        left=dict(port='10-19,20-30',network='tcp',outboundTag='deny')
        right=dict(port='29-100',network='tcp',outboundTag='internet')
        def lint(rule):
            return ' '.join(d.warnings(dict(rules=[left,rule])))
        self.assertIn('overlap',lint(right))
        self.assertIn('unreachable',lint(dict(right,port='15-25')))
        self.assertEqual('',lint(dict(right,network='udp')))
        self.assertEqual('',lint(dict(right,port='31-100')))

    def test_simulator(self):
        rules=[dict(port='443',enabled=False,outboundTag='internet'),dict(port='443',outboundTag='deny')]
        for key,val in [('domain','file:///tmp'),('ip','bad'),('clientId','missing'),('inboundTag','missing'),
                        ('network','smtp'),('protocol','xyz'),('port',65536)]:
            with self.assertRaises(Invalid):
                d.diagnose(self.store,dict({'port':443},**{key:val}))
        with patch.object(d,'_simulate',return_value=1):
            result=d.diagnose(self.store,dict(routing=dict(rules=rules),domain='example.org',port=443))
        self.assertEqual((result['index'],result['target']),(1,'deny'))

    def test_traffic_rates_and_status(self):
        stamp=self.monitor.last
        with patch.object(d.time,'monotonic',return_value=stamp+5):
            self.core.values=[dict(name='outbound>>>internet>>>traffic>>>uplink',value=120)]
            self.store.collect()
        self.monitor._record('internet',11,False,None)
        self.monitor._record('internet',11,False,None)
        self.monitor._record('internet',12,True,23)
        row=self.monitor.view(self.store)['outbounds'][0]
        self.assertEqual((row['up'],row['upRate'],row['failures'],row['latencyMs']),(120,24,1,23))
        self.assertEqual(self.store.data['items'][0]['up'],0)
        self.store.collect()
        self.assertEqual(self.monitor.view(self.store)['outbounds'][0]['upRate'],0)
        self.core.stop()
        self.assertIsNone(self.monitor.view(self.store)['outbounds'][0]['alive'])

    def test_real_wire_shape(self):
        row=d._field(1,1)+d._field(2,200)+d._field(4,'internet')+d._field(6,1000000000)
        result=d._field(1,d._field(1,row))
        response=b'\0'+len(result).to_bytes(4,'big')+result
        with patch.object(d.subprocess,'run',return_value=Mock(stdout=response)) as call:
            self.assertEqual(list(d.observe('/test.sock')),[('internet',1000000000,True,200)])
            self.assertIn('--unix-socket',call.call_args.args[0])
        for bad in (b'\x80',b'\x0a\x07a',b'\x7f'):
            with self.assertRaises(ValueError):
                list(d._unpack(bad))

    def test_probe_restrictions(self):
        def probe(**kw):
            return self.monitor.run(self.store,'/api/probe',kw)
        for kw in (dict(dns='127.0.0.1'),dict(dns='https://other.invalid/'),dict(tag='deny'),dict(tag='missing'),
                   dict(tag='internet',address='127.0.0.1')):
            with self.assertRaises(Invalid):
                probe(**kw)
        with patch.object(d.subprocess,'run',return_value=Mock(returncode=0,stdout=b'301')) as call:
            self.assertTrue(probe(tag='internet')['alive'])
            self.assertEqual(call.call_args.args[0][-1],'https://1.1.1.1/')
        self.change('routing',routing=dict(dns=['https://1.1.1.1/dns-query']))
        with patch.object(d.http.client,'HTTPSConnection') as https:
            conn=https.return_value
            reply=conn.getresponse.return_value
            reply.status=200
            reply.headers.get_content_type.return_value='application/dns-message'
            reply.read.side_effect=lambda size: conn.request.call_args.args[2][:2]+b'\x81\x80\0\1\0\1\0\0\0\0'+conn.request.call_args.args[2][12:]+b'\xc0\x0c\0\1\0\1\0\0\0\x3c\0\4\x5d\xb8\xd8\x22'
            self.assertTrue(probe(dns='https://1.1.1.1/dns-query')['alive'])
            reply.status=302
            self.assertFalse(probe(dns='https://1.1.1.1/dns-query')['alive'])
            self.assertEqual(https.call_count,2)

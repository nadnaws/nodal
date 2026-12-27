import tempfile
import unittest
from test_engine import Fake, Store, Invalid, sample
from routing import redacted

def example():
    return dict(dns=['1.1.1.1'],hosts={'example.org':'192.0.2.8'},
        outbounds=[dict(tag='alt',protocol='freedom',strategy='UseIPv4'),
                   dict(tag='other',protocol='socks',address='8.8.8.8',port=1080),
                   dict(tag='proxy',protocol='http',address='8.8.4.4',port=8080)],
        balancers=[dict(tag='both',selector=['internet','alt'],strategy='roundRobin')],
        rules=[dict(network='tcp',port='80,442-445',balancerTag='both'),
               dict(domain=['full:example.org'],outboundTag='deny')])

class Routes(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store=Store(folder.name,Fake(),'example.org')
        sample(self.store)
    def apply(self,obj):
        self.store.change(dict(action='routing',confirmed=True,revision=self.store.data['revision'],routing=obj))
    def test_rules(self):
        self.apply(example())
        data=self.store.core.applied
        self.assertEqual(data['routing']['rules'][0]['outboundTag'],'deny')
        self.assertEqual(len(data['routing']['rules']),3)
        self.assertEqual(data['outbounds'][0]['settings']['finalRules'],data['outbounds'][2]['settings']['finalRules'])
        self.assertEqual(redacted([dict(id='secret',password='secret')]),[dict(id='[redacted]',password='[redacted]')])
    def test_validation(self):
        for obj in (None,[],dict(dns=['localhost']),dict(dns=['127.0.0.1']),dict(hosts=[]),
                    dict(outbounds=[dict(tag='metrics',protocol='freedom')]),dict(unknown=1),
                    dict(rules=[dict(port='10-1',outboundTag='internet')]),dict(rules=[dict(domain=[],outboundTag='deny')]),
                    dict(rules=[dict(port='443',outboundTag='metrics')]),dict(rules=[dict(ip=['ext:file'],outboundTag='internet')])):
            with self.assertRaises(Invalid):
                self.apply(obj)
        self.assertEqual(self.store.data['revision'],2)

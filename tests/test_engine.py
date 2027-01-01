import json, tempfile, unittest, sys, os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from engine import Store, Core, Invalid, initial


class Fake(Core):
    def __init__(self):
        super().__init__('unused','.')
        self.values=[]
    def apply(self,config,force=False):
        self.applied=config
    def running(self):
        return self.applied is not None
    def stats(self):
        values,self.values=self.values,[]
        return values
    def stop(self):
        self.applied=None


def sample(store):
    store.change(dict(revision=1,action='new-inbound',confirmed=True,name='<script>',protocol='vless',
                      network='tcp',port=8443,enabled=True,limit=0,expiry=0))
    return store.data['items'][0]['id']


class TestEngine(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.core=Fake()
        self.store=Store(self.tmp.name,self.core,'test.invalid',sub_port=9443)
        self.rid=sample(self.store)
        self.call('new-client',name='First',limit=1000,expiry=0,enabled=True)
        self.uid=self.store.data['items'][0]['clients'][0]['id']
    def call(self,action,**kwargs):
        return self.store.change(dict(action=action,confirmed=True,id=self.rid,
                                     revision=self.store.data['revision'],**kwargs))
    def user(self):
        return self.store.data['items'][0]['clients'][0]
    def test_persistence_and_privacy(self):
        exposed=json.dumps(self.store.view())
        for key in ['secret','token']:
            self.assertNotIn(self.user()[key],exposed)
        self.assertEqual(os.stat(self.store.path).st_mode & 0o777,0o600)
        new=Store(self.tmp.name,Fake(),'test.invalid')
        self.assertEqual(new.data,self.store.data)
        self.assertNotIn('test.invalid',json.dumps(self.core.applied['api']))
        self.assertEqual(self.core.applied['api']['services'],['StatsService','HandlerService'])
        self.assertEqual(self.core.applied['inbounds'][0]['listen'],'127.0.0.1')
    def test_quota(self):
        token=self.user()['token']
        self.assertTrue(self.store.subscription(token))
        self.core.values=[dict(name='user>>>'+self.uid+'@nodal.local>>>traffic>>>downlink',value='1000'),
                          dict(name='inbound>>>'+self.rid+'>>>traffic>>>uplink',value=721)]
        self.store.tick()
        self.assertEqual(self.user()['down'],1000)
        self.assertEqual(self.store.data['items'][0]['up'],721)
        self.assertFalse(self.core.applied['inbounds'])
        self.assertIsNone(self.store.subscription(token))
        self.call('client',client=self.uid,enabled=True,expiry=0,limit=0,name='Restored',reset=True)
        self.assertTrue(self.core.applied['inbounds'])
        self.assertEqual(self.user()['down'],0)
        self.assertTrue(self.store.subscription(token))
    def test_validation(self):
        with self.assertRaises(Invalid):
            self.store.change(dict(action='restart',confirmed=True,revision=1))
        with self.assertRaises(Invalid):
            self.store.change(dict(action='restart',revision=3))
        for port in (8765,18765,8443,9443,0,-1,65536,False):
            with self.assertRaises(Invalid):
                self.call('new-inbound',port=port,name='New',network='tcp',protocol='vless',limit=0,enabled=True,expiry=0)
        with self.assertRaises(Invalid):
            self.call('delete-inbound')
        with self.assertRaises(Invalid):
            self.call('client',client=self.uid,name='Invalid',limit=-1,expiry=0,enabled=True)
        self.assertEqual(self.store.data['revision'],3)
    def test_delete_and_revoke(self):
        token=self.user()['token']
        self.call('delete-client',client=self.uid)
        self.assertIsNone(self.store.subscription(token))
        self.call('delete-inbound')
        self.assertEqual(self.store.data['items'],[])
    def test_preferences(self):
        self.call('prefs',pageSize=10,expireDiff=2,trafficDiff=5,level='error',strategy='IPOnDemand')
        self.assertEqual(self.core.applied['log']['loglevel'],'error')
        self.assertEqual(self.core.applied['routing']['domainStrategy'],'IPOnDemand')
    def test_no_tls(self):
        self.store.domain=''
        with self.assertRaises(Invalid):
            self.call('restart')

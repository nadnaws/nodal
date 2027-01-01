import os, sys, time, json, http.client, threading, unittest, tempfile, hashlib
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server, metrics
from test_engine import Fake, Store

def fixture(p):
    (p/'net').mkdir()
    (p/'stat').write_text('cpu 20 0 10 70 0 0 0 0 0 0\ncpu0 0\ncpu1 0\n')
    (p/'meminfo').write_text('MemTotal: 8000 kB\nMemAvailable: 3000 kB\nSwapTotal: 0 kB\nSwapFree: 0 kB\n')
    (p/'net/dev').write_text('first\nsecond\neth0: 1024 0 0 0 0 0 0 0 2048\nlo: 100000 0 0 0 0 0 0 0 500000\n')
    (p/'uptime').write_text('120.5 0')
    pid=p/'123'
    pid.mkdir()
    (pid/'comm').write_text('xray-linux-amd6')
    (pid/'status').write_text('VmRSS: 4096 kB\n')
    (pid/'stat').write_text('123 (xray) R '+'0 '*18+str(os.sysconf('SC_CLK_TCK')*5))
    return p

def key():
    salt=os.urandom(16)
    return salt+server.derive('064928',salt)

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.p=Path(self.tmp.name)
    def test_samples(self):
        m=metrics.Monitor(fixture(self.p))
        with patch('metrics.time.monotonic',side_effect=[100,105]):
            m.sample()
            (self.p/'stat').write_text('cpu 40 0 15 145 0 0 0 0 0 0\ncpu0 0\ncpu1 0\n')
            (self.p/'net/dev').write_text('first\nsecond\neth0: 6144 0 0 0 0 0 0 0 12288\n')
            m.sample()
        data=m.snapshot()
        self.assertEqual(data['cpu'],25)
        self.assertEqual(data['history'][0][1:],[1,2,25])
        self.assertEqual(data['services']['xray']['uptime'],115)
        self.assertEqual(data['memory'],[5120000,8192000])
        self.assertEqual(data['traffic'],18432)
    def test_limit_and_expiry(self):
        a=server.Sessions(key())
        for i in range(5):self.assertEqual(a.login('293000')[0],401)
        self.assertEqual(a.login('064928')[0],429)
        now=time.monotonic()
        with patch('server.time.monotonic',return_value=now+305):
            t=a.login('064928')[1]['token']
            self.assertTrue(a.check(t))
        with patch('server.time.monotonic',return_value=now+1300):
            self.assertFalse(a.check(t))
    def test_http(self):
        srv=server.make_server(key(),Store(self.p,Fake()),0)
        srv.monitor=metrics.Monitor(fixture(self.p))
        srv.monitor.sample()
        thread=threading.Thread(target=srv.serve_forever,daemon=True)
        thread.start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        def req(path,status=200,payload=None,token='',extra=None):
            c=http.client.HTTPConnection('127.0.0.1',srv.server_port,timeout=4)
            headers={'Content-Type':'application/json','Authorization':'Bearer '+token,**(extra or {})}
            c.request('GET' if payload is None else 'POST',path,json.dumps(payload) if payload is not None else None,headers)
            r=c.getresponse()
            data=r.read()
            c.close()
            self.assertEqual(r.status,status)
            self.assertEqual(r.getheader('Cache-Control'),'no-store')
            return data
        for url in ['/','/style.css','/app.js']:
            content=req(url)
            self.assertNotIn(b'293000',content)
            self.assertNotIn(b'064928',content)
        req('/api/status',401)
        req('/api/live/1/1/0',401)
        req('/api/warp',401,{})
        req('/api/ping',401)
        for url in ('/api/health','/api/report','/api/changes','/api/routing'):
            req(url,401)
        for url in ('/api/health','/api/client-history'):
            req(url,401,{})
        req('/api/diagnose',401,{'domain':'example.org'})
        req('/api/probe',401,{'tag':'internet'})
        req('/api/inbounds',401)
        req('/api/manage',401,{'action':'restart'})
        req('/api/unlock',403,{'pin':'064928'},extra={'Origin':'https://example.com'})
        req('/',403,extra={'Host':'other:8765'})
        req('/',extra={'Host':'127.0.0.1:9876','Origin':'http://127.0.0.1:9876'})
        req('/',403,extra={'Host':'127.0.0.1:9876','Origin':'http://127.0.0.1:9877'})
        req('/api/unlock',401,{'pin':'293000'})
        t=json.loads(req('/api/unlock',payload={'pin':'064928'}))['token']
        self.assertEqual(json.loads(req('/api/ping',token=t)),{'ok':True})
        self.assertEqual(json.loads(req('/api/status',token=t))['host']['cores'],2)
        first=json.loads(req('/api/inbounds',token=t))
        self.assertEqual(first['state'],'ready')
        srv.monitor.history.extend([[100,0,1,2],[105,2,1,0]])
        path=f"/api/live/{first['revision']}/{first['cursor']}/"
        live=json.loads(req(path+'100',token=t))
        self.assertEqual(live['inventory']['updates'],[])
        self.assertEqual(live['status']['host']['history'],[[105,2,1,0]])
        self.assertEqual(live['status']['host']['since'],100)
        reset=json.loads(req(path+'95',token=t))
        self.assertNotIn('since',reset['status']['host'])
        self.assertEqual(len(reset['status']['host']['history']),2)
        req(path+'-1',404,token=t)
        self.assertEqual(json.loads(req('/api/routing',token=t))['outbounds'][0]['tag'],'internet')
        self.assertEqual(json.loads(req('/api/diagnose',payload={'routing':{}},token=t))['warnings'],[])
        req('/api/health',400,{'server':'example.org'},token=t)
        with patch('warp.compare',return_value={'warp':{'ip':'192.0.2.98'}}) as test:
            req('/api/warp',404,token=t)
            req('/api/warp',400,{'port':443},token=t)
            req('/api/warp',400,{'url':'https://example.test'},token=t)
            reply=json.loads(req('/api/warp',payload={},token=t))
            self.assertEqual(reply['warp']['ip'],'192.0.2.98')
            req('/api/warp',429,{},token=t)
            test.assert_called_once_with()
            for endpoint in ('events','report','health','routing','inbounds'):
                self.assertNotIn(b'192.0.2.98',req('/api/'+endpoint,token=t))
        req('/api/client-history',400,{},token=t)
        self.assertFalse(json.loads(req('/api/health',token=t))['checkedAt'])
        self.assertFalse(json.loads(req('/api/changes',token=t))['changes'])
        self.assertNotIn(b'internet',req('/api/report',token=t))
        req('/api/probe',400,{'tag':'unknown'},token=t)
        req('/server.py',404,token=t)
        req('/api/lock',payload={},token=t)
        req('/api/status',401,token=t)

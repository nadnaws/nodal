"""Private admin listener, certificate, allowlist and PIN checks."""
import http.client
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from access import DEFAULT_PANEL, allowed_networks, domain_name, port_number
from server import PanelServer,make_server
from test_engine import Store, Fake, sample
from test_nodal import key
from engine import Invalid

class HTTPS(unittest.TestCase):
    def test_inbound_ports(self):
        for port in (1,80,443,1023,65535):
            self.assertEqual(port_number(str(port),inbound=True),port)
        for port in (0,-1,8765,18765,65536,None,False,'443.1'):
            with self.assertRaises(ValueError):
                port_number(port,inbound=True)

    def test_ports(self):
        self.assertEqual(DEFAULT_PANEL,54321)
        for v in (80,443,8765,18765,65536,-1,None,True):
            with self.assertRaises(ValueError):
                port_number(v)
        for v in ('','127.0.0.1','https://test.org','a.\nexample','a.example/x','*.example.org'):
            with self.assertRaises(ValueError):
                domain_name(v)
        for v in ('','0.0.0.0/0','*','::/0','203.0.113.123/24','203.0.113.12,'):
            with self.assertRaises(ValueError):
                allowed_networks(v)
        self.assertEqual(str(allowed_networks('203.0.113.12')[0]),'203.0.113.12/32')
        with tempfile.TemporaryDirectory() as d:
            s=Store(d,Fake(),'demo.test',panel_port=8443)
            with self.assertRaises(Invalid):
                sample(s)
            with self.assertRaises(Invalid):
                Store(d,Fake(),'demo.test',panel_port=9443,sub_port=9443)

    def test_listener(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)
            subprocess.run(['openssl','req','-new','-x509','-newkey','rsa:2048','-nodes','-days','1',
                    '-subj','/CN=localhost','-addext','subjectAltName=DNS:localhost','-keyout',str(path/'privkey.pem'),
                    '-out',str(path/'fullchain.pem')],capture_output=True,check=True)
            with socket.socket() as s:
                s.bind(('127.0.0.1',0))
                port=s.getsockname()[1]
            store=Store(d,Fake(),panel_port=port)
            ctx=ssl.create_default_context(cafile=str(path/'fullchain.pem'))
            name='panel.test:'+str(port)
            with make_server(key(),store,0) as local, PanelServer(local,'panel.test','127.0.0.1',path,'127.0.0.1') as panel:
                self.assertFalse(panel.verify_request(None,('127.0.0.2',44)))
                self.assertTrue(panel.verify_request(None,('127.0.0.1',45)))
                threading.Thread(target=panel.serve_forever,daemon=True).start()
                def req(route,host=name,origin='https://'+name,ip='127.0.0.1'):
                    conn=http.client.HTTPSConnection('localhost',port,context=ctx,timeout=3,source_address=(ip,0))
                    try:
                        conn.request('GET',route,headers={'Host':host,'Origin':origin,'X-Forwarded-For':'127.0.0.1'})
                        return conn.getresponse().status
                    finally:
                        conn.close()
                try:
                    self.assertEqual(req('/'),200)
                    self.assertEqual(req('/api/status'),401)
                    self.assertEqual(req('/',host='localhost'),403)
                    self.assertEqual(req('/',origin='https://wrong.test'),403)
                    if sys.platform.startswith('linux'):
                        with self.assertRaises(OSError):
                            req('/',ip='127.0.0.2')
                finally:
                    panel.shutdown()

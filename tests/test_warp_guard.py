"""Exercise the real gateway against an isolated SOCKS5 server with disposable credentials."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import socket
import socketserver
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from engine import Store, Core, Invalid, initial
from routing import redacted
import warp_guard
import warp


class Relay(socketserver.StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(3)
        if self.rfile.read(3)!=b'\x05\x01\x00':
            return
        self.wfile.write(b'\x05\x00')
        if self.rfile.read(3)!=b'\x05\x01\x00':
            return
        kind=self.rfile.read(1)
        size={b'\x01':4,b'\x04':16}.get(kind)
        if not size:
            size=self.rfile.read(1)[0]
        self.rfile.read(size+2)
        if self.server.drop:
            return
        self.server.hits+=1
        self.wfile.write(b'\x05\x00\x00\x01'+bytes(6))
        while data:=self.connection.recv(4096):
            self.wfile.write(data)


class Proxy(socketserver.ThreadingTCPServer):
    daemon_threads=True
    allow_reuse_address=True


class Guard(unittest.TestCase):
    def setUp(self):
        self.server=Proxy(('127.0.0.1',0),Relay)
        self.server.hits=0
        self.server.drop=False
        threading.Thread(target=self.server.serve_forever,args=(.01,),daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        port=patch.object(warp,'PORT',self.server.server_address[1])
        port.start()
        self.addCleanup(port.stop)
        self.settings=dict(limit=4,privacy=True,recovery=True)
        self.guard=warp_guard.WarpGuard(self.settings)
        self.addCleanup(self.guard.close)
        self.wait(lambda s:s['state']=='ready')

    def wait(self,fn):
        end=time.monotonic()+3
        while time.monotonic()<end:
            info=self.guard.snapshot()
            if fn(info):
                return info
            time.sleep(.01)
        self.fail(str(info))

    def open(self,addr=b'\x03\x04test',invalid=False):
        client=socket.create_connection(('127.0.0.1',self.guard.port),timeout=3)
        self.addCleanup(client.close)
        credentials=self.guard.endpoint()['users'][0]
        password=b'bad' if invalid else credentials['pass'].encode()
        client.sendall(b'\x05\x01\x02')
        self.assertEqual(client.recv(2),b'\x05\x02')
        client.sendall(b'\x01\x05nodal'+bytes([len(password)])+password)
        if invalid:
            self.assertEqual(client.recv(2),b'')
            return
        self.assertEqual(client.recv(2),b'\x01\x00')
        client.sendall(b'\x05\x01\x00'+addr+b'\x01\xbb')
        response=client.makefile('rb',buffering=0)
        try:
            result=response.read(10)
            self.assertEqual(len(result),10)
        finally:
            response.close()
        return client,result[1]

    def test_auth_address_families_half_close_and_redaction(self):
        self.open(invalid=True)
        self.assertEqual(self.server.hits,0)
        for addr in [b'\x01'+bytes(4),b'\x04'+bytes(16),b'\x03\x04test']:
            client,code=self.open(addr)
            self.assertEqual(code,0)
            client.sendall(b'client')
            client.shutdown(socket.SHUT_WR)
            self.assertEqual(client.recv(6),b'client')
            self.assertEqual(client.recv(1),b'')
            client.close()
        info=self.wait(lambda s:not s['active'])
        self.assertEqual(self.server.hits,3)
        self.assertIsNotNone(info['latencyMs'])
        self.assertNotIn(self.guard.endpoint()['users'][0]['pass'],json.dumps(info))
        self.assertNotIn('test',json.dumps(info))

    def test_queue_timeout_never_opens_fifth_stream_and_shutdown_frees_slots(self):
        streams=[self.open() for _ in range(4)]
        self.assertTrue(all(not code for _,code in streams))
        with patch.object(warp_guard,'_QUEUE_SECONDS',.1):
            self.assertNotEqual(self.open()[1],0)
        info=self.guard.snapshot()
        self.assertEqual((info['peak'],info['rejected'],info['queued'],self.server.hits),(4,1,0,4))
        self.guard.close()
        self.assertFalse(self.guard._thread.is_alive())
        for client,_ in streams:
            self.assertEqual(client.recv(1),b'')

    def test_burst_does_not_open_upstream_streams_at_capacity(self):
        streams=[self.open()[0] for _ in range(4)]
        with patch.object(warp_guard,'_QUEUE_SECONDS',.4),ThreadPoolExecutor(max_workers=8) as pool:
            pending=[pool.submit(self.open) for _ in range(48)]
            self.wait(lambda s:s['queued']==4)
            for response in pending:
                client,code=response.result()
                self.assertNotEqual(code,0)
                client.close()
        self.assertEqual(self.server.hits,4)
        self.assertEqual(self.guard.snapshot()['rejected'],48)
        for client in streams:
            client.sendall(b'still alive')
            self.assertEqual(client.recv(11),b'still alive')
            client.close()
        self.wait(lambda s:s['active']==0)
        self.assertEqual(self.open()[1],0)

    def test_outage_pauses_new_flows_recovers_and_reduces_load(self):
        clients=[self.open()[0] for _ in range(4)]
        for client in clients:
            client.close()
        self.wait(lambda s:not s['active'])
        self.server.shutdown()
        self.server.server_close()
        self.assertNotEqual(self.open()[1],0)
        info=self.wait(lambda s:s['state']=='recovering')
        self.assertEqual((info['effectiveLimit'],info['disconnects']),(2,1))
        self.assertNotEqual(self.open()[1],0)
        self.assertEqual(self.guard.snapshot()['disconnects'],1)
        with Proxy(self.server.server_address,Relay) as live:
            live.drop=False
            live.hits=0
            threading.Thread(target=live.serve_forever,args=(.01,),daemon=True).start()
            try:
                self.wait(lambda s:s['recoveries']==1)
                self.assertEqual(self.open()[1],0)
                self.assertEqual(live.hits,1)
            finally:
                live.shutdown()

    def test_repeated_lost_socks_replies_trigger_cooldown(self):
        self.server.drop=True
        for _ in range(3):
            self.assertNotEqual(self.open()[1],0)
        info=self.guard.snapshot()
        self.assertEqual(info['state'],'recovering')
        self.assertIn('Repeated',info['lastReason'])
        self.assertGreater(info['retryIn'],0)
        self.server.drop=False
        self.assertNotEqual(self.open()[1],0)
        self.assertEqual(self.server.hits,0)
        self.wait(lambda s:s['state']=='ready')
        self.assertEqual(self.open()[1],0)

    def test_disabled_recovery_keeps_failures_local(self):
        self.guard.close()
        self.guard=warp_guard.WarpGuard(dict(self.settings,recovery=False))
        self.addCleanup(self.guard.close)
        self.server.drop=True
        for _ in range(4):
            self.assertNotEqual(self.open()[1],0)
        self.assertEqual(self.guard.snapshot()['retryIn'],0)
        self.server.drop=False
        self.assertEqual(self.open()[1],0)

    def test_timeout_is_not_a_global_outage(self):
        self.server.drop=True
        self.assertNotEqual(self.open()[1],0)
        self.assertEqual(self.guard.snapshot()['disconnects'],0)
        self.server.drop=False
        self.assertEqual(self.open()[1],0)


class GuardPolicy(unittest.TestCase):
    def config(self,settings=None,pools=None):
        cfg=dict(outbounds=[dict(protocol='warp',tag='warp')],balancers=pools or [])
        if settings is not None:
            cfg['warpSettings']=settings
        return Store.validate_state(dict(initial(),routing=cfg))

    def test_limits_and_privacy(self):
        for settings in [dict(limit=v) for v in (True,'4',3,129,30.5)]+[
                dict(privacy=0),dict(recovery='yes'),dict(host='invalid'),[]]:
            with self.assertRaises(Invalid):
                self.config(settings)
        with self.assertRaises(Invalid):
            Store.validate_state(dict(initial(),routing=dict(warpSettings={})))
        for pool in [dict(tag='pool',selector=['warp'],fallbackTag='internet'),
                     dict(tag='pool',selector=['warp','internet']),
                     dict(tag='pool',selector=['internet'],fallbackTag='warp')]:
            with self.assertRaises(Invalid):
                self.config(dict(privacy=True),[pool])
            self.assertFalse(self.config(None,[pool])['_nodalWarp']['privacy'])
        self.assertEqual(self.config()['_nodalWarp'],dict(limit=32,privacy=True,recovery=True))
        safe=self.config(dict(privacy=True),[dict(tag='pool',selector=['warp'])])
        self.assertEqual(safe['routing']['balancers'][0]['fallbackTag'],'deny')

    def test_no_gateway_secret_in_saved_config(self):
        cfg=self.config()
        with tempfile.TemporaryDirectory() as folder:
            core=Core('unused',folder)
            with self.assertRaises(Invalid):
                core._runtime(cfg)
            with patch.object(core,'warp_guard') as guard:
                guard.endpoint.return_value=dict(address='127.0.0.1',port=47990,users=[{'pass':'test-password'}])
                live=core._runtime(cfg)
                self.assertIn('test-password',json.dumps(live))
                self.assertNotIn('test-password',json.dumps(redacted(live)))
                self.assertNotIn('test-password',json.dumps(cfg))
                self.assertNotIn('_nodalWarp',live)
                self.assertNotIn('_nodalWarp',redacted(cfg))
                self.assertEqual(cfg['outbounds'][-1]['settings']['servers'][0]['port'],40000)

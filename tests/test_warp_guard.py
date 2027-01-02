"""Exercise the real gateway against an isolated SOCKS5 server with disposable credentials."""
from concurrent.futures import ThreadPoolExecutor
import asyncio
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
        self.connection.settimeout(12)
        if self.rfile.read(3)!=b'\x05\x01\x00':
            return
        if getattr(self.server,'unavailable',False):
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
    request_queue_size=128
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
        duration=patch.object(warp_guard,'_QUEUE_SECONDS',.35)
        duration.start()
        self.addCleanup(duration.stop)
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
        self.assertEqual(self.server.hits,0)
        self.server.drop=False
        # A new request arriving during cooldown now waits for the greeting.
        self.assertEqual(self.open()[1],0)
        self.assertEqual(self.server.hits,1)
        self.wait(lambda s:s['state']=='ready' and s['rescued']==1)

    def test_held_streams_expand_on_demand_and_survive_live_reduction(self):
        self.guard.reconfigure(dict(self.settings,limit=32,burstLimit=48))
        streams=[self.open()[0] for _ in range(32)]
        with ThreadPoolExecutor(max_workers=16) as pool:
            pending=[pool.submit(self.open) for _ in range(16)]
            for response in pending:
                client,code=response.result()
                self.assertEqual(code,0)
                streams.append(client)
        before=self.wait(lambda s:s['active']==48)
        self.assertEqual(before['rejected'],0)
        self.assertGreaterEqual(before['rescued'],1)
        self.guard.reconfigure(dict(self.settings,limit=32,burstLimit=32))
        self.assertEqual(self.guard.snapshot()['effectiveLimit'],32)
        with patch.object(warp_guard,'_QUEUE_SECONDS',.1):
            self.assertNotEqual(self.open()[1],0)
        self.assertEqual(self.guard.snapshot()['rejectedLastMinute'],1)
        for client in streams:
            client.sendall(b'x')
            self.assertEqual(client.recv(1),b'x')
            client.close()
        self.wait(lambda s:not s['active'])
        self.assertEqual(self.open()[1],0)

    def test_full_queue_drains_without_disrupting_held_streams(self):
        self.guard.reconfigure(dict(self.settings,limit=32,burstLimit=48))
        held=[self.open()[0] for _ in range(48)]
        def fetch():
            client,code=self.open()
            try:
                self.assertEqual(code,0)
                client.sendall(b'new')
                self.assertEqual(client.recv(3),b'new')
            finally:
                client.close()
        with ThreadPoolExecutor(max_workers=48) as pool:
            pending=[pool.submit(fetch) for _ in range(48)]
            self.wait(lambda s:s['queued']==48)
            for _ in range(8):
                held.pop().close()
            for job in pending:
                job.result()
        info=self.wait(lambda s:s['active']==40 and not s['queued'])
        self.assertEqual((info['peak'],info['rejected'],info['disconnects']),(48,0,0))
        self.assertGreaterEqual(info['rescued'],48)
        for client in held:
            client.sendall(b'old')
            self.assertEqual(client.recv(3),b'old')
            client.close()

    def test_fifo_preserves_order(self):
        streams=[self.open()[0] for _ in range(4)]
        with ThreadPoolExecutor(max_workers=2) as pool:
            first=pool.submit(self.open)
            self.wait(lambda s:s['queued']==1)
            second=pool.submit(self.open)
            self.wait(lambda s:s['queued']==2)
            streams.pop().close()
            one,code=first.result(timeout=2)
            self.assertEqual(code,0)
            self.assertFalse(second.done())
            one.close()
            two,code=second.result(timeout=2)
            self.assertEqual(code,0)
            two.close()
        self.assertEqual(self.guard.snapshot()['rescued'],2)

    def test_short_listener_outage_retries_only_greeting(self):
        client,code=self.open()
        self.assertEqual(code,0)
        self.server.shutdown()
        self.server.server_close()
        with ThreadPoolExecutor(max_workers=1) as pool:
            pending=pool.submit(self.open)
            self.wait(lambda s:s['state']=='recovering' and s['queued'])
            with Proxy(self.server.server_address,Relay) as live:
                live.drop=False
                live.hits=0
                threading.Thread(target=live.serve_forever,args=(.01,),daemon=True).start()
                try:
                    second,code=pending.result(timeout=2)
                    self.assertEqual(code,0)
                    self.assertEqual(live.hits,1)
                    info=self.guard.snapshot()
                    self.assertEqual((info['rejected'],info['rescued'],info['retries']),(0,1,1))
                    for conn in (client,second):
                        conn.sendall(b'alive')
                        self.assertEqual(conn.recv(5),b'alive')
                        conn.close()
                finally:
                    live.shutdown()

    def test_several_outages_do_not_require_a_manual_reconnect(self):
        self.guard.reconfigure(dict(self.settings,limit=32,burstLimit=48))
        live=self.open()[0]
        def fetch():
            client,code=self.open()
            self.assertEqual(code,0)
            client.sendall(b'new')
            self.assertEqual(client.recv(3),b'new')
            client.close()
        with ThreadPoolExecutor(max_workers=12) as pool:
            for cycle in range(1,4):
                self.server.unavailable=True
                jobs=[pool.submit(fetch) for _ in range(12)]
                self.wait(lambda s:s['state']=='recovering' and s['queued']==12)
                live.sendall(b'alive')
                self.assertEqual(live.recv(5),b'alive')
                time.sleep(.2)
                self.server.unavailable=False
                for job in jobs:
                    job.result()
                info=self.wait(lambda s:s['active']==1 and not s['queued'])
                self.assertEqual((info['disconnects'],info['recoveries']),(cycle,cycle))
                self.assertEqual((info['rejected'],info['rescued']),(0,cycle*12))
        live.close()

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


class HalfClosed(unittest.IsolatedAsyncioTestCase):
    async def test_progress_keeps_half_closed_stream_alive(self):
        class Sink:
            def __init__(self):
                self.data=bytearray()
            def write(self, data):
                self.data.extend(data)
            async def drain(self):
                pass
            def write_eof(self):
                pass
        request,response=asyncio.StreamReader(),asyncio.StreamReader()
        request.feed_eof()
        out=Sink()
        with patch.object(warp_guard,'_HALF_CLOSE_IDLE',.25):
            relay=asyncio.create_task(warp_guard._relay((request,out),(response,Sink())))
            for i in range(6):
                await asyncio.sleep(.07)
                response.feed_data(b'data')
            await asyncio.wait_for(relay,1)
        self.assertEqual(out.data,b'data'*6)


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
        self.assertEqual(self.config()['_nodalWarp'],dict(limit=32,burstLimit=48,privacy=True,recovery=True))
        self.assertEqual(self.config(dict(limit=32))['_nodalWarp']['burstLimit'],48)
        self.assertEqual(self.config(dict(limit=20))['_nodalWarp']['burstLimit'],20)
        self.assertEqual(self.config(dict(limit=32,burstLimit=32))['_nodalWarp']['burstLimit'],32)
        for value in (129,999,1000):
            self.assertEqual(self.config(dict(burstLimit=value))['_nodalWarp']['burstLimit'],value)
        for value in [31,True,'48',45.5,1001]:
            with self.assertRaises(Invalid):
                self.config(dict(burstLimit=value))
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

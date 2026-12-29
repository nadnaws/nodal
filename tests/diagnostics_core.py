"""Offline checks against the packaged engine, using only loopback sockets."""
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from diagnostics import diagnose
from engine import Core, Store
from real_core import free
from test_engine import Fake
from test_geo_updates import IP, SITE


def simulator(store, folder):
    row = store.data['items'][0]
    c = row['clients'][0]
    (folder/'geoip.dat').write_bytes(IP)
    (folder/'geosite.dat').write_bytes(SITE)
    cfg = dict(outbounds=[dict(tag='second',protocol='freedom')],
               rules=[dict(network='tcp',outboundTag='deny',enabled=False),
                      dict(domain=['domain:video.test'], clients=[c['id']], port='443',outboundTag='second'),
                      dict(ip=['geoip:us'],outboundTag='deny'),
                      dict(domain=['geosite:us'],outboundTag='second'),
                      dict(domain=['full:mail.test'],outboundTag='deny')])
    before = store.path.read_bytes()
    def check(index,tag,**args):
        result = diagnose(store,dict(routing=cfg,**args))
        assert result['index']==index and result['target']==tag, result
    with patch.dict(os.environ, XRAY_LOCATION_ASSET=str(folder)):
        check(1,'second',domain='cdn.video.test',port=443,clientId=c['id'])
        check(None,'internet',domain='cdn.video.test',port=443)
        check(None,'internet',domain='notvideo.test',port=443,clientId=c['id'])
        check(2,'deny',ip='1.2.3.45',network='udp')
        check(3,'second',domain='www.example.org')
        check(4,'deny',domain='mail.test')
        check(None,'internet',domain='foo.mail.test')
        check(None,'deny',ip='127.0.0.1',port=443,domain='video.test',clientId=c['id'])
    assert before == store.path.read_bytes()
    print('PASS: temporary Xray draft simulation, scoped client, protected IPs, Geo rules and default route')


def split(store, folder, binary):
    # Direct exception reaches this loopback fixture. An unmatched connection
    # should attempt the proxy listener instead, even when the proxy is offline.
    row = store.data['items'][0]
    token = row['clients'][0]['token']
    client = Core(binary,folder)
    with socket.socket() as sink, socket.socket() as proxy:
        for endpoint in (sink, proxy):
            endpoint.bind(('127.0.0.1',0))
            endpoint.listen()
            endpoint.settimeout(4)
        for direct in (True, False):
            split = {'ip':['127.0.0.1' if direct else '192.0.2.0/24'],'domains':['example.org']}
            store.change(dict(revision=store.data['revision'],action='routing',confirmed=True,routing={'split':split}))
            cfg = json.loads(store.subscription(token,'xray'))
            assert cfg['outbounds'][0]['protocol']=='vless'
            assert cfg['outbounds'][1]['protocol']=='freedom'
            cfg['outbounds'][0]['settings'].update(address='127.0.0.1',port=proxy.getsockname()[1])
            local = free()
            cfg.update(api=dict(tag='metrics',listen=client.api_listen,services=['StatsService']),stats={},
                       inbounds=[dict(port=local,listen='127.0.0.1',protocol='tunnel',
                                      settings=dict(address='127.0.0.1',port=sink.getsockname()[1],network='tcp'))])
            try:
                client.apply(cfg)
                with socket.create_connection(('127.0.0.1',local),timeout=4) as source:
                    source.sendall(b'hello')
                    with (sink if direct else proxy).accept()[0] as dest:
                        dest.settimeout(4)
                        if direct:
                            assert dest.recv(5,socket.MSG_WAITALL)==b'hello'
                            dest.sendall(b'reply')
                            assert source.recv(5,socket.MSG_WAITALL)==b'reply'
                        else:
                            assert dest.recv(1)==b'\x16'  # TLS ClientHello to the proxy
            finally:
                client.stop()
    print('PASS: native split client connects directly only for selected destinations')


if __name__=='__main__':
    binary=str(Path(sys.argv[1]).resolve())
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        fake=Fake()
        fake.binary=binary
        store=Store(tmp,fake,'example.org',sub_port=9443)
        store.change(dict(action='quick-create',name='Test',port=free(),revision=1,confirmed=True))
        simulator(store,folder)
        split(store,folder,binary)

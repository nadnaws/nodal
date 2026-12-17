"""Integration with a real Xray binary. All sockets and credentials are disposable."""
import sys, tempfile, ssl, socket, subprocess, json, time, threading, http.client, base64
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from engine import Store, Core, Invalid, PROTOCOLS, NETWORKS
from server import FeedServer

def free():
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        return s.getsockname()[1]

def round_trip(store,folder,proto,net):
    # Replace the outbound only in this ephemeral test process. No remote destinations.
    import hashlib,copy
    state=store.data['items'][0]
    server=store.core
    server_cfg=copy.deepcopy(server.applied)
    server_cfg['log']=dict(loglevel='debug')
    server_cfg['routing']['rules']=[]
    server_cfg['outbounds']=[dict(protocol='freedom',tag='fixture')]
    fixture=folder/'client'
    fixture.mkdir(exist_ok=True)
    client=Core(server.binary,fixture,free())
    inbound=server_cfg['inbounds'][0]
    stream=copy.deepcopy(inbound['streamSettings'])
    der=ssl.PEM_cert_to_DER_cert((folder/'fullchain.pem').read_text())
    tls=stream['tlsSettings']
    del tls['certificates']
    tls.update(pinnedPeerCertSha256=hashlib.sha256(der).hexdigest(),serverName='localhost')
    args=dict(address='127.0.0.1',port=state['port'])
    args['password' if proto=='trojan' else 'id']=state['clients'][0]['secret']
    if proto=='vless':
        args['encryption']='none'
        if state['vision']:
            args['flow']='xtls-rprx-vision'
    with socket.socket() as echo:
        echo.bind(('127.0.0.1',0))
        echo.listen()
        server_cfg['outbounds'][0]['settings']=dict(finalRules=[
            dict(action='allow',ip=['127.0.0.1/32'],port=echo.getsockname()[1]),
            dict(action='block',ip=['0.0.0.0/0','::/0'])])
        server.apply(server_cfg)
        echo.settimeout(4)
        port=free()
        local=dict(listen='127.0.0.1',port=port,protocol='tunnel',
                   settings=dict(address='127.0.0.1',port=echo.getsockname()[1],network='tcp'))
        try:
            client.apply(dict(log=dict(loglevel='debug'),api=dict(tag='metrics',listen=client.addr,services=['StatsService']),
                         stats={},inbounds=[local],outbounds=[dict(protocol=proto,settings=args,streamSettings=stream)]))
            with socket.create_connection(('127.0.0.1',port),timeout=4) as request:
                request.sendall(b'Nodal test')
                with echo.accept()[0] as dest:
                    dest.settimeout(4)
                    assert dest.recv(100)==b'Nodal test'
                    dest.sendall(b'Reply')
                    assert request.recv(100)==b'Reply'
            time.sleep(.1)
            before=state['clients'][0]['down']
            store.collect()
            assert state['clients'][0]['down']>before and state['up']>0, 'missing statistics'
        finally:
            client.stop()
            server.apply(store.config(store.data))

def test(folder,core):
    subprocess.run(['openssl','req','-new','-x509','-newkey','rsa:2048','-nodes','-days','1',
                    '-subj','/CN=localhost','-addext','subjectAltName=DNS:localhost','-keyout',str(folder/'privkey.pem'),
                    '-out',str(folder/'fullchain.pem')],capture_output=True,check=True)
    store=Store(folder,core,'localhost',folder,free())
    ctx=ssl.create_default_context(cafile=str(folder/'fullchain.pem'))
    def change(action,**opts):
        return store.change(dict(action=action,revision=store.data['revision'],confirmed=True,**opts))
    store.tick()
    assert core.running(),store.warning
    common=dict(enabled=True,limit=0,expiry=0)
    port=free()
    change('new-inbound',name='Private',protocol='vless',port=port,network='tcp',**common)
    row=store.data['items'][0]
    rid=row['id']
    change('new-client',id=rid,name='Test',**common)
    uid=store.data['items'][0]['clients'][0]['id']
    with FeedServer(store) as feed:
        threading.Thread(target=feed.serve_forever,daemon=True).start()
        def fetch(path):
            conn=http.client.HTTPSConnection('localhost',store.sub_port,context=ctx,timeout=3)
            conn.request('GET',path)
            res=conn.getresponse()
            answer=res.status,res.read()
            conn.close()
            return answer
        link=change('share',id=rid,client=uid,subscription=True)['link']
        path='/s/'+link.split('/')[-1]
        status,data=fetch(path)
        assert status==200 and base64.b64decode(data).decode()==change('share',id=rid,client=uid)['link']
        assert fetch('/api/status')[0]==404
        change('rotate',id=rid,client=uid)
        assert fetch(path)[0]==404
        feed.shutdown()
    print('PASS: HTTPS feed, independent routing, credential rotation and revocation')
    for proto in PROTOCOLS:
        if proto!='vless':
            change('delete-client',id=rid,client=uid)
            change('inbound',id=rid,name='Private',protocol=proto,port=port,network='tcp',**common)
            change('new-client',id=rid,name='Test',**common)
            uid=store.data['items'][0]['clients'][0]['id']
        for net in NETWORKS:
            change('inbound',id=rid,name='Private',protocol=proto,port=port,network=net,
                   vision=proto=='vless' and net=='tcp',path='/connect' if net=='ws' else 'connect',**common)
            with socket.create_connection(('127.0.0.1',port),timeout=3) as raw:
                with ctx.wrap_socket(raw,server_hostname='localhost') as sock:
                    assert sock.version()
            assert change('share',id=rid,client=uid)['link'].startswith(proto+'://')
            round_trip(store,folder,proto,net)
            print('PASS: TLS, authenticated traffic, counters, profile and QR for',proto,net)
    with socket.socket() as reserved:
        reserved.bind(('127.0.0.1',0))
        reserved.listen()
        try:
            change('inbound',id=rid,name='Collision',protocol='trojan',port=reserved.getsockname()[1],network='tcp',**common)
            raise AssertionError('port collision did not roll back')
        except Invalid:
            assert store.data['items'][0]['port']==port and core.running()
    change('client',id=rid,client=uid,name='Expired',enabled=True,expiry=1,limit=0)
    assert not core.applied['inbounds']
    print('PASS: rollback after occupied port, expiration')

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        core=Core(sys.argv[1],tmp,free())
        try:
            test(Path(tmp),core)
        finally:
            core.stop()

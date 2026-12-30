"""Integration with a real Xray binary. All sockets and credentials are disposable."""
import sys, tempfile, ssl, socket, subprocess, json, time, threading, http.client, base64, os
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from engine import Store, Core, Invalid, PROTOCOLS, NETWORKS
from server import FeedServer

def free():
    # mKCP and Hysteria bind UDP. Check both transports before reusing a test port.
    for _ in range(16):
        with socket.socket() as tcp, socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as udp:
            tcp.bind(('127.0.0.1',0))
            try:
                udp.bind(tcp.getsockname())
            except OSError:
                continue
            return tcp.getsockname()[1]
    raise AssertionError('No test port available')

def round_trip(store,folder,proto,net):
    # Replace the outbound only in this ephemeral test process. No remote destinations.
    import copy
    state=store.data['items'][0]
    server=store.core
    server_cfg=copy.deepcopy(server.applied)
    server_cfg['log']=dict(loglevel='debug')
    server_cfg['routing']['rules']=[]
    server_cfg['outbounds']=[dict(protocol='freedom',tag='fixture')]
    fixture=folder/'client'
    fixture.mkdir(exist_ok=True)
    client=Core(server.binary,fixture,free())
    # Trust the disposable fixture through SSL_CERT_FILE with full hostname checks.
    token=state['clients'][0]['token']
    config=json.loads(store.subscription(token,'xray'))
    outbound=config['outbounds'][0]
    if state['address']:
        assert outbound['settings']['address']==state['address']=='127.0.0.1'
    else:
        assert outbound['settings']['address']=='localhost'
        outbound['settings']['address']='127.0.0.1'  # avoid IPv6 resolution on IPv4-only listeners
    stream=outbound['streamSettings']
    tls=stream['tlsSettings']
    assert tls['serverName']==(state['sni'] or 'localhost') and 'certificates' not in tls
    assert 'allowInsecure' not in tls and 'pinnedPeerCertSha256' not in tls
    tls['useSystemCA']=True
    if state['host']:
        assert stream[net+'Settings']['host']==state['host']
        assert server_cfg['inbounds'][0]['streamSettings'][net+'Settings']['host']==state['host']
    if state['authority']:
        assert stream['grpcSettings']['authority']==state['authority']
        assert stream['grpcSettings']['multiMode']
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
            client.apply(dict(log=dict(loglevel='debug'),api=dict(tag='metrics',listen=client.api_listen,services=['StatsService']),
                         stats={},inbounds=[local],outbounds=[outbound]))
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
            windows=store.routes.client_history(store,dict(id=state['id'],client=state['clients'][0]['id']))
            assert windows['active'] and windows['sessions'][0]['down']>0
            assert state['clients'][0]['down']>before and state['up']>0, 'missing statistics'
        finally:
            client.stop()
            server.apply(store.config(store.data))

def test(folder,core):
    subprocess.run(['openssl','req','-new','-x509','-newkey','rsa:2048','-nodes','-days','1',
                    '-subj','/CN=localhost','-addext','subjectAltName=DNS:localhost,DNS:alias.example.test',
                    '-keyout',str(folder/'privkey.pem'),
                    '-out',str(folder/'fullchain.pem')],capture_output=True,check=True)
    store=Store(folder,core,'localhost',folder,free())
    ctx=ssl.create_default_context(cafile=str(folder/'fullchain.pem'))
    def change(action,**opts):
        return store.change(dict(action=action,revision=store.data['revision'],confirmed=True,**opts))
    store.tick()
    assert core.running(),store.warning
    common=dict(enabled=True,limit=0,expiry=0)
    port=free()
    created=change('quick-create',name='Private',clientName='Test',port=port)
    row=store.data['items'][0]
    rid,uid=created['id'],created['client']
    assert row['id']==rid and row['clients'][0]['id']==uid and row['vision']
    round_trip(store,folder,'vless','tcp')
    print('PASS: one-step VLESS creation, default TLS identity, Vision and client traffic')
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
        status,payload=fetch(path+'/xray')
        assert status==200 and json.loads(payload)==json.loads(change('share',id=rid,client=uid,format='xray')['link'])
        status,payload=fetch(path+'/clash')
        assert status==200 and payload.decode()==change('share',id=rid,client=uid,format='clash')['link']
        assert fetch('/api/status')[0]==404
        change('rotate',id=rid,client=uid)
        assert all(fetch(path+suffix)[0]==404 for suffix in ('','/xray','/clash'))
        feed.shutdown()
    print('PASS: HTTPS feed, independent routing, credential rotation and revocation')
    schemes=dict(shadowsocks='ss',http='https',mixed='https',hysteria='hysteria2')
    for proto in PROTOCOLS:
        if proto=='hysteria':
            networks=['hysteria']
        elif proto in ('http','mixed'):
            networks=['tcp']
        else:
            networks=[n for n in NETWORKS if n!='hysteria']
        if proto!='vless':
            change('delete-client',id=rid,client=uid)
            change('inbound',id=rid,name='Private',protocol=proto,port=port,network=networks[0],**common)
            change('new-client',id=rid,name='Test',**common)
            uid=store.data['items'][0]['clients'][0]['id']
        for net in networks:
            print('Testing',proto,net,flush=True)
            overrides=dict(address='',sni='')
            if proto=='vless' and net in ('tcp','ws','httpupgrade','xhttp','grpc'):
                overrides.update(address='127.0.0.1',sni='alias.example.test',fingerprint='chrome',
                                 rejectUnknownSni=True)
                if net=='tcp':
                    overrides.update(alpn='h2,http/1.1')
                elif net=='grpc':
                    overrides.update(authority='rpc.example.test',multiMode=True)
                else:
                    overrides.update(host='transport.example.test')
            change('inbound',id=rid,name='Private',protocol=proto,port=port,network=net,
                   vision=proto=='vless' and net=='tcp',path='connect' if net=='grpc' else '/connect',
                   **overrides,**common)
            if net not in ('kcp','hysteria'):
                with socket.create_connection(('127.0.0.1',port),timeout=3) as raw:
                    with ctx.wrap_socket(raw,server_hostname='localhost') as sock:
                        assert sock.version()
            assert change('share',id=rid,client=uid)['link'].startswith(schemes.get(proto,proto)+'://')
            round_trip(store,folder,proto,net)
            print('PASS: TLS, authenticated traffic, counters, profile and QR for',proto,net)
    change('delete-client',id=rid,client=uid)
    change('inbound',id=rid,name='Private',protocol='trojan',port=port,network='tcp',**common)
    change('new-client',id=rid,name='Test',**common)
    uid=store.data['items'][0]['clients'][0]['id']
    with socket.socket() as reserved:
        reserved.bind(('127.0.0.1',0))
        reserved.listen()
        revision=store.data['revision']
        for net in ('tcp','grpc'):
            try:
                change('quick-create',name='Busy',network=net,port=reserved.getsockname()[1])
                raise AssertionError('quick creation left a partial record after port collision')
            except Invalid as exc:
                assert exc.code==503 and core.running() and store.data['revision']==revision
                assert len(store.data['items'])==len(core.applied['inbounds'])==1
        try:
            change('inbound',id=rid,name='Collision',protocol='trojan',port=reserved.getsockname()[1],network='tcp',**common)
            raise AssertionError('port collision did not roll back')
        except Invalid as exc:
            assert exc.code==503 and store.data['items'][0]['port']==port and core.running()
    change('client',id=rid,client=uid,name='Expired',enabled=True,expiry=1,limit=0)
    assert not core.applied['inbounds']
    print('PASS: rollback after occupied port, expiration')

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        core=Core(sys.argv[1],tmp,free())
        try:
            with patch.dict(os.environ,SSL_CERT_FILE=str(Path(tmp)/'fullchain.pem')):
                test(Path(tmp),core)
        finally:
            core.stop()

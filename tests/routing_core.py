"""Exercise Nodal routing with the pinned Xray. All live endpoints are loopback."""
import base64
from contextlib import ExitStack
import http.client
import http.server
import json
from pathlib import Path
import socketserver
import struct
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from diagnostics import observe
from engine import Core, Store, account, initial
from real_core import free
from routing import HTTPS_DNS, IP_STRATEGIES, PROBE_URL

LOCAL='127.0.0.1'


def check_native(binary):
    # Xray's -test builds the entire configuration without starting probes.
    for strategy in IP_STRATEGIES:
        state=initial()
        defaults=list(HTTPS_DNS)
        if strategy!='ForceIP':
            defaults.extend(['8.8.8.8','2606:4700:4700::1111'])
        state['routing']=dict(
            dns=defaults,ipStrategy=strategy,dnsCache=False,dnsFallback=False,
            dnsRules=[dict(domains=['domain:example.test','full:site.example.test'],server=HTTPS_DNS[1])],
            hosts={'local.example.test':LOCAL},
            outbounds=[dict(tag='alt',protocol='freedom',strategy='UseIPv6v4'),
                       dict(tag='proxy',protocol='socks',address='8.8.8.8',port=1080),
                       dict(tag='web',protocol='http',address='8.8.4.4',port=8080)],
            balancers=[dict(tag='fast',selector=['proxy','web'],strategy='leastPing'),
                       dict(tag='standby',selector=['alt'],strategy='roundRobin',fallbackTag='internet')],
            rules=[dict(network='tcp',balancerTag='fast'),dict(network='udp',balancerTag='standby')])
        cfg=Store.validate_state(state)
        assert cfg['observatory']['probeURL']==PROBE_URL
        proc=subprocess.run([binary,'run','-test','-c','stdin:'],input=json.dumps(cfg).encode(),
                            capture_output=True,timeout=6)
        assert proc.returncode==0,(strategy,proc.stdout,proc.stderr)
    print('PASS: native DNS, IP preferences, encrypted-only privacy and observatory configurations')


class Origin(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path=='/health':
            if not self.server.healthy.is_set():
                self.close_connection=True
                return
            self.send_response(204)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header('Content-Length',str(len(self.server.name)))
        self.end_headers()
        self.wfile.write(self.server.name)

    def log_message(self,*args):
        pass


class Resolver(socketserver.BaseRequestHandler):
    """Return a short-lived A record for the test names, with no recursion."""
    def handle(self):
        packet,udp=self.request
        end=packet.index(b'\0',12)
        pos=12
        labels=[]
        while pos<end:
            length=packet[pos]
            labels.append(packet[pos+1:pos+1+length])
            pos+=length+1
        self.server.names.add(b'.'.join(labels).decode('ascii').lower())
        question=packet[12:end+5]
        answer=b'\xc0\x0c'+struct.pack('!HHIH',1,1,30,4)+b'\x7f\x00\x00\x01'
        udp.sendto(packet[:2]+struct.pack('!HHHHH',0x8180,1,1,0,0)+question+answer,self.client_address)


def live(binary,stack):
    def start(server_type,handler,name):
        server=stack.enter_context(server_type((LOCAL,0),handler))
        server.name=name
        server.names=set()
        server.healthy=threading.Event()
        server.healthy.set()
        thread=threading.Thread(target=server.serve_forever,args=(.05,),daemon=True)
        thread.start()
        stack.callback(server.shutdown)
        return server

    primary=start(http.server.ThreadingHTTPServer,Origin,b'primary')
    backup=start(http.server.ThreadingHTTPServer,Origin,b'backup')
    default=start(socketserver.UDPServer,Resolver,'default')
    scoped=start(socketserver.UDPServer,Resolver,'scoped')
    primary_port=primary.server_port
    backup_port=backup.server_port
    dns_ports=[server.server_address[1] for server in (default,scoped)]
    folder=stack.enter_context(tempfile.TemporaryDirectory())
    core=Core(binary,folder,free())
    stack.callback(core.stop)
    store=Store(folder,core)
    users=[dict(id=char*24,secret='fixture-'+char) for char in 'ab']
    state=initial()
    state['items']=[dict(id='c'*24,enabled=False,clients=users)]
    methods=['leastPing','random','roundRobin']
    names=['exact.example.test','sub.zone.test','prefix-legacy.test']
    matches=['full:exact.example.test','domain:zone.test','legacy.test']
    state['routing']=dict(
        ipStrategy='ForceIPv4',dns=['1.1.1.1'],dnsFallback=False,
        dnsRules=[dict(server='8.8.8.8',domains=matches[:2])],
        outbounds=[dict(protocol='freedom',tag=tag) for tag in ('primary','backup')],
        balancers=[dict(tag=method,selector=['primary'],strategy=method,fallbackTag='backup')
                   for method in methods],
        rules=[dict(enabled=False,network='tcp',outboundTag='deny'),
               dict(clients=[users[1]['id']],outboundTag='deny'),
               *[dict(domain=[match],balancerTag=method) for match,method in zip(matches,methods)],
               dict(network='tcp',outboundTag='deny')])
    cfg=store.config(state)
    # Substitute only the isolated test process's upstream endpoints. Keep the
    # real matcher, client IDs, strategy, group and generated fallback settings.
    cfg['observatory'].update(probeURL=f'http://{LOCAL}:{primary_port}/health',probeInterval='200ms')
    for server in cfg['dns']['servers']:
        server.update(address=LOCAL,port=dns_ports[1 if 'domains' in server else 0])
    ports=','.join(map(str,dns_ports))
    cfg['routing']['rules'].insert(0,dict(type='field',ip=[LOCAL],network='udp',port=ports,
                                          outboundTag='internet'))
    for outbound in cfg['outbounds']:
        if outbound['protocol']!='freedom':
            continue
        tag=outbound['tag']
        if tag=='backup':
            outbound['settings']['redirect']=f'{LOCAL}:{backup_port}'
        network,allowed=('udp',ports) if tag=='internet' else ('tcp',str(primary_port if tag=='primary' else backup_port))
        outbound['settings']['finalRules']=[dict(action='allow',ip=[LOCAL],network=network,port=allowed),
                                            dict(action='block',ip=['0.0.0.0/0','::/0'])]
    accounts=[account(dict(protocol='http'),user) for user in users]
    port=free()
    cfg['inbounds']=[dict(tag='fixture',protocol='http',listen=LOCAL,port=port,
                          settings=dict(accounts=accounts))]
    core.apply(cfg)

    def request(name,client=0):
        auth=accounts[client]
        token=base64.b64encode((auth['user']+':'+auth['pass']).encode()).decode()
        conn=http.client.HTTPConnection(LOCAL,port,timeout=2)
        conn.set_tunnel(name,primary_port,headers={'Proxy-Authorization':'Basic '+token})
        try:
            conn.request('GET','/traffic')
            return conn.getresponse().read()
        except (http.client.RemoteDisconnected,ConnectionResetError):
            return b''
        finally:
            conn.close()

    def expect(target):
        deadline=time.monotonic()+5
        while True:
            responses=[request(name) for name in names]
            if responses==[target]*len(names):
                report=list(observe(core.socket_path))
                assert len(report)==1,report
                tag,stamp,alive,latency=report[0]
                assert tag=='primary' and stamp>0 and alive==(target==b'primary'),report
                assert (latency is not None)==alive,report
                return
            assert time.monotonic()<deadline,(target,responses,default.names,scoped.names)
            time.sleep(.05)

    expect(b'primary')
    assert default.names=={names[2]} and scoped.names==set(names[:2]),(default.names,scoped.names)
    assert request(names[0],1)==b'' and request('sub.'+names[0])==b'' and request('notzone.test')==b''
    print('PASS: scoped DNS, exact/suffix/legacy domain matching, disabled and per-client rules')
    primary.healthy.clear()
    expect(b'backup')
    primary.healthy.set()
    expect(b'primary')
    counters={row['name']:row['value'] for row in core.stats()}
    for tag in ('primary','backup'):
        for way in ('uplink','downlink'):
            assert counters.get(f'outbound>>>{tag}>>>traffic>>>{way}',0)>0,(tag,way,counters)
    print('PASS: live failure and recovery for leastPing, random and roundRobin, observer RPC and exit counters')


if __name__=='__main__':
    check_native(sys.argv[1])
    with ExitStack() as stack:
        live(sys.argv[1],stack)

"""Nodal's native service model and Xray process lifecycle."""
import base64
import copy
import json
import os
import re
import secrets
import socket
import ssl
import subprocess
import tempfile
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import quote, urlencode
from qrcodegen import QrCode

PROTOCOLS = ('vless','vmess','trojan')
NETWORKS = ('tcp','ws','grpc')
STRATEGIES = ('AsIs','IPIfNonMatch','IPOnDemand')
LEVELS = ('warning','error','info','debug','none')
RESERVED = ['0.0.0.0/8','10.0.0.0/8','100.64.0.0/10','127.0.0.0/8',
            '169.254.0.0/16','172.16.0.0/12','192.168.0.0/16','198.18.0.0/15',
            '224.0.0.0/3','::/128','::1/128','fc00::/7','fe80::/10','ff00::/8']


class Invalid(Exception):
    def __init__(self, message, code=400):
        super().__init__(message)
        self.code=code


def require(ok, msg='Check the submitted values.'):
    if not ok:
        raise Invalid(msg)


def integer(value, lo=0, hi=2**53-1):
    require(type(value) is int and lo<=value<=hi)
    return value


def label(value):
    require(isinstance(value,str) and 1<=len(value.strip())<=64 and value.isprintable(),
            'Enter a name with 1–64 printable characters.')
    return value.strip()


def find(rows, key):
    for item in rows:
        if item['id']==key:
            return item
    raise Invalid('Record no longer exists. Refresh the page.',409)


def atomic(path, obj):
    fd, tmp=tempfile.mkstemp(dir=path.parent,prefix='.pending-')
    try:
        with os.fdopen(fd,'w') as f:
            json.dump(obj,f,ensure_ascii=True,allow_nan=False,separators=(',',':'))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def reason(record, now):
    if not record['enabled']:
        return 'Disabled'
    if record['expiry'] and record['expiry']<=now:
        return 'Expired'
    if record['limit'] and record['up']+record['down']>=record['limit']:
        return 'Quota reached'
    return 'Active'


def encode(text):
    return base64.b64encode(text.encode()).decode()


def profile(row, client, domain):
    name=row['name']+' · '+client['name']
    network=row['network']
    protocol=row['protocol']
    secret=client['secret']
    path=row['path']
    if protocol=='vmess':
        data=dict(v='2',ps=name,add=domain,port=str(row['port']),id=secret,aid='0',scy='auto',
                  net=network,type='gun' if network=='grpc' else 'none',host=domain if network=='ws' else '',
                  path=path,tls='tls',sni=domain,alpn='h2' if network=='grpc' else 'http/1.1')
        return 'vmess://'+encode(json.dumps(data,separators=(',',':'),ensure_ascii=False))
    args=dict(security='tls',sni=domain,type=network)
    if protocol=='vless':
        args['encryption']='none'
    if row['vision']:
        args['flow']='xtls-rprx-vision'
    if network=='ws':
        args.update(host=domain,path=path,alpn='http/1.1')
    if network=='grpc':
        args.update(serviceName=path,mode='gun',alpn='h2')
    return f"{protocol}://{secret}@{domain}:{row['port']}?{urlencode(args)}#{quote(name,safe='')}"


def qr(text):
    matrix=QrCode.encode_text(text,QrCode.Ecc.MEDIUM)
    size=matrix.get_size()
    return [''.join('1' if matrix.get_module(x,y) else '0' for x in range(size)) for y in range(size)]


def initial():
    return dict(schema=1,revision=1,items=[],prefs=dict(level='warning',strategy='AsIs',
                pageSize=25,expireDiff=3,trafficDiff=2))


class Core:
    """Only the owned child is replaced. No shell commands or arbitrary file inputs."""
    def __init__(self, binary, folder, api_port=18765, public=False):
        self.binary=str(binary)
        self.file=Path(folder)/'runtime.json'
        self.port=api_port
        self.addr=f'127.0.0.1:{api_port}'
        self.listen='0.0.0.0' if public else '127.0.0.1'
        self.child=None
        self.applied=None
        self.journal=False

    def running(self):
        return self.child is not None and self.child.poll() is None

    def stats(self):
        result=subprocess.run([self.binary,'api','statsquery','--server='+self.addr,'-timeout','1','-reset'],
                              capture_output=True,timeout=3,check=True)
        return json.loads(result.stdout).get('stat',[])

    def stop(self):
        if self.running():
            self.child.terminate()
            try:
                self.child.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.child.kill()
                self.child.wait()
        self.child=None
        self.applied=None

    def launch(self,config):
        atomic(self.file,config)
        with socket.socket() as probe:
            probe.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
            probe.bind(('127.0.0.1',self.port))
        self.child=subprocess.Popen([self.binary,'run','-c',str(self.file)],stdin=subprocess.DEVNULL,
                                    stdout=None if self.journal else subprocess.DEVNULL,stderr=subprocess.STDOUT)
        for tick in range(30):
            time.sleep(.05)
            if not self.running():
                break
            try:
                with socket.create_connection(('127.0.0.1',self.port),timeout=.1):
                    pass
                self.stats()
                if self.running():
                    self.applied=config
                    return
            except (OSError,ValueError,subprocess.SubprocessError):
                continue
        self.stop()
        raise Invalid('Xray could not start. Check ports and the TLS certificate.',503)

    def apply(self,config,force=False):
        if not force and self.running() and config==self.applied:
            return
        candidate=self.file.with_suffix('.check.json')
        try:
            atomic(candidate,config)
            subprocess.run([self.binary,'run','-test','-c',str(candidate)],
                           capture_output=True,check=True,timeout=6)
        except (OSError,subprocess.SubprocessError):
            raise Invalid('Xray rejected the configuration. Check TLS files and protocol settings.',422)
        finally:
            candidate.unlink(missing_ok=True)
        old=self.applied
        self.stop()
        try:
            self.launch(config)
        except (Invalid,OSError,subprocess.SubprocessError):
            self.stop()
            if old is not None:
                self.launch(old)
            raise Invalid('Xray could not bind the new configuration. Check port availability.',503)


class Store:
    def __init__(self,folder,core,domain='',tls=Path('/etc/nodal/tls'),sub_port=0):
        self.path=Path(folder)/'state.json'
        self.lock=threading.RLock()
        self.core=core
        self.tls=Path(tls)
        self.domain=domain.lower()
        self.sub_port=sub_port
        self.warning=''
        if domain:
            require(len(domain)<=253 and all(re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?',p)
                                             for p in self.domain.split('.')), 'Invalid NODAL_DOMAIN.')
        if sub_port:
            require(domain and 1024<=sub_port<=65535 and sub_port not in (8765,core.port),
                    'Check the subscription port and domain.')
        if not self.path.exists():
            atomic(self.path,initial())
        self.data=json.loads(self.path.read_bytes())
        require(self.data['schema']==1,'Unsupported state version.')

    def context(self):
        ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version=ssl.TLSVersion.TLSv1_2
        ctx.load_cert_chain(self.tls/'fullchain.pem',self.tls/'privkey.pem')
        return ctx

    def config(self,state):
        now=int(time.time()*1000)
        prefs=state['prefs']
        result=dict(log=dict(loglevel=prefs['level'],access='none'),
            stats={},api=dict(tag='metrics',listen=self.core.addr,services=['StatsService']),
            policy=dict(levels={'0':dict(statsUserUplink=True,statsUserDownlink=True)},
                        system=dict(statsInboundUplink=True,statsInboundDownlink=True)),
            routing=dict(domainStrategy=prefs['strategy'],rules=[
                dict(type='field',ip=RESERVED,outboundTag='deny')]),
            inbounds=[],outbounds=[
                dict(tag='internet',protocol='freedom',streamSettings=dict(sockopt=dict(domainStrategy='UseIP')),settings=dict(
                     finalRules=[dict(action='block',ip=RESERVED)])),
                dict(tag='deny',protocol='blackhole')])
        for row in state['items']:
            if reason(row,now)!='Active':
                continue
            users=[]
            for user in row['clients']:
                if reason(user,now)!='Active':
                    continue
                account=dict(email=user['id']+'@nodal.local',level=0)
                account['password' if row['protocol']=='trojan' else 'id']=user['secret']
                if row['vision']:
                    account['flow']='xtls-rprx-vision'
                users.append(account)
            if not users:
                continue
            require(self.domain,'Configure TLS on the host before enabling clients.')
            require(row['port'] not in (self.sub_port,self.core.port,8765),'Port is reserved by Nodal.')
            settings=dict(clients=users)
            if row['protocol']=='vless':
                settings['decryption']='none'
            net=row['network']
            stream=dict(network=net,security='tls',tlsSettings=dict(minVersion='1.2',
                alpn=['h2'] if net=='grpc' else ['http/1.1'],
                certificates=[dict(certificateFile=str(self.tls/'fullchain.pem'),keyFile=str(self.tls/'privkey.pem'))]))
            if net=='ws':
                stream['wsSettings']=dict(path=row['path'])
            if net=='grpc':
                stream['grpcSettings']=dict(serviceName=row['path'])
            result['inbounds'].append(dict(tag=row['id'],protocol=row['protocol'],listen=self.core.listen,
                port=row['port'],settings=settings,streamSettings=stream,
                sniffing=dict(enabled=row['sniff'],destOverride=['http','tls'],routeOnly=True)))
        return result

    def collect(self):
        if not self.core.running():
            return
        targets={}
        for row in self.data['items']:
            targets[('inbound',row['id'])]=row
            for user in row['clients']:
                targets[('user',user['id']+'@nodal.local')]=user
        dirty=False
        for metric in self.core.stats():
            parts=metric['name'].split('>>>')
            if len(parts)!=4 or parts[2]!='traffic' or parts[3] not in ('uplink','downlink'):
                continue
            dest=targets.get(tuple(parts[:2]))
            amount=int(metric.get('value',0))
            if dest and amount>0:
                dest['up' if parts[3]=='uplink' else 'down']+=amount
                dirty=True
        if dirty:
            atomic(self.path,self.data)

    def tick(self):
        with self.lock:
            try:
                self.collect()
                self.core.apply(self.config(self.data))
                self.warning=''
            except (ValueError,OSError,Invalid,subprocess.SubprocessError):
                self.core.stop()
                self.warning='Engine paused. Check ports, certificate, storage and statistics service.'

    def view(self):
        with self.lock:
            now=int(time.time()*1000)
            result=copy.deepcopy(self.data)
            for row in result['items']:
                row['status']=reason(row,now)
                for user in row['clients']:
                    del user['secret'],user['token']
                    user['status']=reason(user,now) if row['status']=='Active' else 'Inbound unavailable'
                if row['status']=='Active' and not any(c['status']=='Active' for c in row['clients']):
                    row['status']='Waiting'
            result.update(state='ready',timestamp=now//1000,domain=self.domain,subscriptions=bool(self.sub_port),
                          running=self.core.running(),warning=self.warning,listen=self.core.listen)
            return result

    def subscription(self,token):
        with self.lock:
            now=int(time.time()*1000)
            if self.sub_port and self.core.running():
                for row in self.data['items']:
                    if reason(row,now)!='Active':
                        continue
                    for user in row['clients']:
                        if secrets.compare_digest(user['token'],token) and reason(user,now)=='Active':
                            return encode(profile(row,user,self.domain)).encode()
        return None

    def share(self,b):
        row=find(self.data['items'],b.get('id'))
        user=find(row['clients'],b.get('client'))
        now=int(time.time()*1000)
        require(self.core.running() and reason(row,now)==reason(user,now)=='Active',
                'Enable the inbound and client and check their quotas before sharing.')
        link=profile(row,user,self.domain)
        if b.get('subscription') is True:
            require(self.sub_port,'Enable HTTPS subscriptions on the host first.')
            link=f"https://{self.domain}:{self.sub_port}/s/{user['token']}"
        return dict(link=link,qr=qr(link))

    def change(self,b):
        with self.lock:
            action=b.get('action')
            if b.get('revision')!=self.data['revision']:
                raise Invalid('Configuration changed. Refresh and review your changes.',409)
            if action=='share':
                return self.share(b)
            require(b.get('confirmed') is True,'Confirm the change first.')
            self.collect()
            candidate=copy.deepcopy(self.data)
            if action=='prefs':
                require(b.get('strategy') in STRATEGIES and b.get('level') in LEVELS)
                candidate['prefs']=dict(strategy=b['strategy'],level=b['level'],
                    pageSize=integer(b.get('pageSize'),5,100),expireDiff=integer(b.get('expireDiff'),0,365),
                    trafficDiff=integer(b.get('trafficDiff'),0,100000))
            elif action!='restart':
                self.edit(candidate['items'],b,action)
            candidate['revision']+=1
            config=self.config(candidate)
            self.core.apply(config,force=action=='restart')
            try:
                atomic(self.path,candidate)
            except OSError:
                self.core.apply(self.config(self.data))
                raise
            self.data=candidate
            self.warning=''
            return dict(revision=candidate['revision'])

    def edit(self,rows,b,action):
        fresh=dict(id=secrets.token_hex(12),up=0,down=0)
        if action=='new-inbound':
            require(len(rows)<128,'Maximum of 128 inbounds.')
            row=dict(fresh,clients=[])
            rows.append(row)
        else:
            row=find(rows,b.get('id'))
        if action in ('new-inbound','inbound'):
            port=integer(b.get('port'),1024,65535)
            require(port not in (8765,self.core.port,self.sub_port) and
                    all(r is row or port!=r['port'] for r in rows),'Port is reserved or already assigned.')
            protocol,net=b.get('protocol'),b.get('network')
            require(protocol in PROTOCOLS and net in NETWORKS)
            require(not row['clients'] or protocol==row['protocol'],'Remove clients before changing protocol.')
            path=b.get('path','')
            if net=='ws':
                require(isinstance(path,str) and re.fullmatch(r'/[a-zA-Z0-9._/-]{0,95}',path),'Use a WebSocket path beginning with /.')
            elif net=='grpc':
                require(isinstance(path,str) and re.fullmatch(r'[a-zA-Z0-9_-]{1,64}',path),'Enter a gRPC service name.')
            else:
                path=''
            vision=b.get('vision') is True
            require(not vision or (net=='tcp' and protocol=='vless'),'Vision requires VLESS over TCP.')
            row.update(port=port,network=net,protocol=protocol,path=path,vision=vision,sniff=b.get('sniff') is True)
            target=row
        elif action=='delete-inbound':
            require(not row['clients'],'Remove clients before deleting an inbound.')
            rows.remove(row)
            return
        elif action=='new-client':
            require(len(row['clients'])<500,'Maximum of 500 clients per inbound.')
            target=dict(fresh,token=secrets.token_urlsafe(32),secret=self.new_secret(row))
            row['clients'].append(target)
        else:
            target=find(row['clients'],b.get('client'))
            if action=='delete-client':
                row['clients'].remove(target)
                return
            if action=='rotate':
                target.update(token=secrets.token_urlsafe(32),secret=self.new_secret(row))
                return
            require(action=='client')
        name=label(b.get('name'))
        group=rows if target is row else row['clients']
        require(all(t is target or t['name'].casefold()!=name.casefold() for t in group),'Name already exists.')
        require(type(b.get('enabled')) is bool)
        target.update(name=name,enabled=b['enabled'],limit=integer(b.get('limit')),expiry=integer(b.get('expiry'),0,253402300799999))
        if b.get('reset') is True:
            target.update(up=0,down=0)

    @staticmethod
    def new_secret(row):
        return secrets.token_urlsafe(24) if row['protocol']=='trojan' else str(uuid.uuid4())

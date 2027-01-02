"""Nodal's native service model and Xray process lifecycle."""
import base64
import copy
import ipaddress
import hotcore
from telemetry import Counters
import json
import os
import re
import secrets
import socket
import subprocess
import tempfile
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote, urlencode
from qrcodegen import QrCode, DataTooLongError
from access import tls_context, port_number, domain_name

PROTOCOLS = ('vless','vmess','trojan','shadowsocks','http','mixed','hysteria')
NETWORKS = ('tcp','ws','grpc','httpupgrade','xhttp','kcp','hysteria')
PATH_NETWORKS = ('ws','httpupgrade','xhttp')
FINGERPRINTS = ('','chrome','firefox','safari','ios','edge')
TCP_ALPNS = ('http/1.1','h2','h2,http/1.1')
CIPHERS = ('aes-256-gcm','aes-128-gcm','chacha20-ietf-poly1305')
INTERVALS = ('never','hourly','daily','weekly','monthly')
STRATEGIES = ('AsIs','IPIfNonMatch','IPOnDemand')
LEVELS = ('warning','error','info','debug','none')
RESERVED = ['0.0.0.0/8','10.0.0.0/8','100.64.0.0/10','127.0.0.0/8',
            '169.254.0.0/16','172.16.0.0/12','192.168.0.0/16','198.18.0.0/15',
            '224.0.0.0/3','::/128','::1/128','fc00::/7','fe80::/10','ff00::/8']
DAY = 86_400_000
MAX_TIME = 253402300799999
MAX_INBOUNDS = 128
MAX_CLIENTS = 500
SERVICE_PREFS = dict(sessionMinutes=15,subTitle='Nodal',subUpdateHours=12,subPath='s',subEncode=True)
COMMON = {'id','name','enabled','expiry','limit','resetInterval'}
CLIENT_FIELDS = COMMON | {'comment','startDays'}
INBOUND_FIELDS = COMMON | {'port','protocol','network','path','vision','sniff','clients',
                           'listen','tlsMin','rejectUnknownSni','method','udpIdleTimeout',
                           'address','sni','host','authority','multiMode','alpn','fingerprint','sessionResumption',
                           'sniffProtocols','sniffExcludedDomains','sniffExcludedIps','sniffMetadata','sniffRouteOnly'}
USAGE = {'up','down','totalUp','totalDown','firstUsed','lastOnline','createdAt','updatedAt','nextReset'}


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


def boolean(value):
    require(type(value) is bool)
    return value


def label(value):
    require(isinstance(value,str) and 1<=len(value.strip())<=64 and value.isprintable(),
            'Enter a name with 1–64 printable characters.')
    return value.strip()


def optional_text(value, maximum):
    require(isinstance(value,str) and len(value)<=maximum and (not value or value.isprintable()),
            f'Use at most {maximum} printable characters.')
    return value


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


def now_ms():
    return int(time.time()*1000)


def next_reset(interval, now):
    """The next UTC calendar boundary, even after a multi-period outage."""
    require(interval in INTERVALS,'Unknown reset interval.')
    if interval=='never':
        return 0
    dt=datetime.fromtimestamp(now//1000,timezone.utc).replace(minute=0,second=0)
    if interval=='hourly':
        result=dt+timedelta(hours=1)
    else:
        dt=dt.replace(hour=0)
        if interval=='daily':
            result=dt+timedelta(days=1)
        elif interval=='weekly':
            result=dt+timedelta(days=7-dt.weekday())
        else:
            result=(dt.replace(day=28)+timedelta(days=4)).replace(day=1)
    return int(result.timestamp())*1000


def usage_defaults(record):
    """Legacy counters are the minimum known lifetime usage. Unknown timestamps stay zero."""
    record.setdefault('totalUp',record['up'])
    record.setdefault('totalDown',record['down'])
    record.setdefault('resetInterval','never')
    for field in ('createdAt','updatedAt','firstUsed','lastOnline','nextReset'):
        record.setdefault(field,0)


def fresh_record(now):
    record=dict(id=secrets.token_hex(12),up=0,down=0,createdAt=now,updatedAt=now)
    usage_defaults(record)
    return record


def depleted(record, now):
    if record['expiry'] and record['expiry']<=now:
        return 'Expired'
    if record['limit'] and record['up']+record['down']>=record['limit']:
        return 'Quota reached'
    return ''


def reason(record, now):
    if not record['enabled']:
        return 'Disabled'
    return depleted(record,now) or 'Active'


def preferences(b):
    b={**SERVICE_PREFS,**b}
    require(b.get('strategy') in STRATEGIES and b.get('level') in LEVELS)
    title,path=b['subTitle'],b['subPath']
    require(isinstance(title,str) and title.strip() and len(title)<=64 and title.isprintable(),
            'Use a subscription title with 1–64 printable characters.')
    require(isinstance(path,str) and re.fullmatch(r'[a-zA-Z0-9_-]{1,32}',path) and path.lower()!='api',
            'Enter one subscription path segment of 1–32 letters, digits, dashes or underscores. API is reserved.')
    return dict(strategy=b['strategy'],level=b['level'],
                pageSize=integer(b.get('pageSize'),5,100),expireDiff=integer(b.get('expireDiff'),0,365),
                trafficDiff=integer(b.get('trafficDiff'),0,100000),
                sessionMinutes=integer(b['sessionMinutes'],5,60),subTitle=title,subPath=path,
                subUpdateHours=integer(b['subUpdateHours'],1,168),subEncode=boolean(b['subEncode']))


def encode(text):
    return base64.b64encode(text.encode()).decode()


def client_email(user):
    return user['id']+'@nodal.local'


def account(row, user):
    protocol=row['protocol']
    email=client_email(user)
    if protocol in ('http','mixed'):
        return {'user':email,'pass':user['secret']}
    result=dict(email=email,level=0)
    if protocol in ('trojan','shadowsocks'):
        result['password']=user['secret']
        if protocol=='shadowsocks':
            result['method']=row['method']
    elif protocol=='hysteria':
        result['auth']=user['secret']
    else:
        result['id']=user['secret']
    if row['vision']:
        result['flow']='xtls-rprx-vision'
    return result


def alpn(network):
    if network=='hysteria':
        return 'h3'
    if network in ('grpc','xhttp'):
        return 'h2'
    return 'http/1.1'


def endpoint_name(value,field,ipv6=False):
    """A profile contains a bare host. Ports, URL syntax and header values stay separate."""
    if value=='':
        return ''
    error=f'Enter a DNS name or {"IP" if ipv6 else "IPv4"} address for {field}, without a port.'
    require(isinstance(value,str) and value.isascii() and value.isprintable() and '%' not in value,error)
    try:
        ip=ipaddress.ip_address(value)
    except ValueError:
        try:
            return domain_name(value)
        except ValueError:
            raise Invalid(error) from None
    require((ipv6 or ip.version==4) and not ip.is_unspecified and not ip.is_multicast and
            str(ip)!='255.255.255.255',error)
    return str(ip)


def profile_names(row,domain):
    sni=row.get('sni') or domain
    # HTTPS proxy URLs have one hostname for both dialing and TLS verification.
    default=sni if row['protocol'] in ('http','mixed') else domain
    return row.get('address') or default,sni


def certificate_names(chain):
    """Suggestions only. OpenSSL still verifies the selected name on save."""
    if not chain.is_file():
        return []
    try:
        san=subprocess.run(['openssl','x509','-in',str(chain),'-noout','-ext','subjectAltName'],
                           check=True,capture_output=True,text=True,timeout=3).stdout
        names=[]
        for entry in re.findall(r'DNS:([^,\s]+)',san):
            star='*.' if entry.startswith('*.') else ''
            try:
                name=star+domain_name(entry.removeprefix('*.'))
            except ValueError:
                continue
            if name not in names:
                names.append(name)
            if len(names)>=100:
                break
        return names
    except (OSError,ValueError,subprocess.SubprocessError):
        return []


def verify_sni(chain,name):
    """Check an extra TLS identity with the same system trust store used during setup."""
    try:
        result=subprocess.run(['openssl','verify','-purpose','sslserver','-verify_hostname',name,
                               '-untrusted',str(chain),str(chain)],capture_output=True,timeout=8)
    except (OSError,subprocess.SubprocessError):
        raise Invalid('Could not verify the client certificate. Check the TLS files and OpenSSL.') from None
    require(result.returncode==0,
            f'The trusted client certificate must cover {name}. Use a covered DNS name or leave SNI blank.')


def sniff_settings(row,b):
    protocols=b.get('sniffProtocols',row.get('sniffProtocols',['http','tls']))
    require(isinstance(protocols,list) and len(protocols)<=3 and
            all(p in ('http','tls','quic') for p in protocols) and len(set(protocols))==len(protocols)
            and (protocols or not row['sniff']),'Select HTTP, TLS or QUIC for sniffing.')
    domains=b.get('sniffExcludedDomains',row.get('sniffExcludedDomains',[]))
    ips=b.get('sniffExcludedIps',row.get('sniffExcludedIps',[]))
    for values in (domains,ips):
        require(isinstance(values,list) and len(values)<=64 and all(isinstance(v,str) for v in values),
                'Enter up to 64 domain and 64 IP exclusions.')
    try:
        for name in domains:
            require(domain_name(name)==name,'Use lowercase DNS names for sniffing exclusions.')
        networks=[]
        for ip in ips:
            require('%' not in ip and len(ip)<=49,'Use a valid IPv4 or IPv6 address or CIDR.')
            parsed=ipaddress.ip_network(ip)
            networks.append(str(parsed if '/' in ip else parsed.network_address))
    except ValueError:
        raise Invalid('Check the DNS names, IP addresses and CIDRs in sniffing exclusions.') from None
    row.update(sniffProtocols=list(protocols),sniffExcludedDomains=list(domains),sniffExcludedIps=networks,
               sniffMetadata=boolean(b.get('sniffMetadata',row.get('sniffMetadata',False))),
               sniffRouteOnly=boolean(b.get('sniffRouteOnly',row.get('sniffRouteOnly',True))))


def stream_settings(row,server_name=None):
    net=row['network']
    tls=dict(minVersion=row.get('tlsMin','1.2'),alpn=(row.get('alpn') or alpn(net)).split(','))
    if row.get('sessionResumption'):
        tls['enableSessionResumption']=True
    if server_name is not None:
        tls['serverName']=server_name
        if row.get('sessionResumption'):
            # Xray's "unsafe" fingerprint selects Go's standard TLS stack.
            # Its default uTLS adapter drops ClientSessionCache. Verification stays on.
            tls['fingerprint']='unsafe'
        elif row.get('fingerprint'):
            tls['fingerprint']=row['fingerprint']
    stream=dict(network=net,security='tls',tlsSettings=tls)
    if net in PATH_NETWORKS:
        stream[net+'Settings']=dict(path=row['path'])
        # Bind an explicit Host on both ends. Keep old server listeners unrestricted by default.
        if row.get('host') or server_name:
            stream[net+'Settings']['host']=row.get('host') or server_name
    elif net=='grpc':
        stream['grpcSettings']=dict(serviceName=row['path'])
        if row.get('multiMode'):
            stream['grpcSettings']['multiMode']=True
        if server_name is not None:
            stream['grpcSettings']['authority']=row.get('authority') or server_name
    elif net=='kcp':
        stream['kcpSettings']={}
    elif net=='hysteria':
        stream['hysteriaSettings']=dict(version=2,udpIdleTimeout=row['udpIdleTimeout'])
    return stream


def xray_profile(row, user, domain):
    """Build a standalone loopback client without any server-side keys or paths."""
    proto=row['protocol']
    address,sni=profile_names(row,domain)
    stream=stream_settings(row,sni)
    settings=dict(address=address,port=row['port'])
    if proto=='hysteria':
        settings['version']=2
        stream['hysteriaSettings']['auth']=user['secret']
    else:
        fields=account(row,user)
        fields.pop('email',None)
        fields.pop('level',None)
        settings.update(fields)
        if proto=='vless':
            settings['encryption']='none'
    outbound=dict(protocol='socks' if proto=='mixed' else proto,settings=settings,streamSettings=stream)
    return dict(log=dict(loglevel='warning'),
                inbounds=[dict(listen='127.0.0.1',port=10808,protocol='mixed',settings=dict(udp=False))],
                outbounds=[outbound])


def clash_supported(row):
    protocol,net=row['protocol'],row['network']
    if net=='grpc' and (row.get('authority') or row.get('multiMode')):
        return False
    if protocol in ('http','mixed','hysteria'):
        return True
    return (protocol in ('vless','vmess','trojan') and net in ('tcp','ws','httpupgrade','grpc')
            or protocol=='vless' and net=='xhttp')


def clash_profile(row,user,domain):
    """One locally bound Mihomo profile. JSON flow values safely quote labels in YAML."""
    require(clash_supported(row),'These connection settings require an Xray profile.')
    protocol,net=row['protocol'],row['network']
    name=row['name']+' · '+user['name']
    address,sni=profile_names(row,domain)
    host=row.get('host') or sni
    proxy=dict(name=name,type=protocol,server=address,port=row['port'])
    proxy['skip-cert-verify']=False
    if protocol in ('http','mixed'):
        proxy.update(type='http',username=client_email(user),password=user['secret'],tls=True,sni=sni)
    elif protocol=='hysteria':
        proxy.update(type='hysteria2',password=user['secret'],sni=sni,alpn=['h3'])
    else:
        proxy.update(network=net,alpn=(row.get('alpn') or alpn(net)).split(','),udp=True)
        if row.get('fingerprint'):
            proxy['client-fingerprint']='iOS' if row['fingerprint']=='ios' else row['fingerprint']
        if protocol=='trojan':
            proxy.update(password=user['secret'],sni=sni)
        else:
            proxy.update(uuid=user['secret'],tls=True,servername=sni)
            if protocol=='vmess':
                proxy.update(alterId=0,cipher='auto')
            if row['vision']:
                proxy['flow']='xtls-rprx-vision'
        if net in ('ws','httpupgrade'):
            proxy['network']='ws'
            proxy['ws-opts']=dict(path=row['path'],headers=dict(Host=host))
            if net=='httpupgrade':
                proxy['ws-opts']['v2ray-http-upgrade']=True
        elif net=='grpc':
            proxy['grpc-opts']={'grpc-service-name':row['path']}
        elif net=='xhttp':
            proxy['xhttp-opts']=dict(path=row['path'],host=host,mode='stream-up')
    group=dict(name='Nodal',type='select',proxies=[name])
    return ('mixed-port: 7890\nallow-lan: false\nbind-address: "127.0.0.1"\nmode: rule\n'
            'proxies:\n  - '+json.dumps(proxy,ensure_ascii=False)+'\n'
            'proxy-groups:\n  - '+json.dumps(group,ensure_ascii=False)+'\n'
            'rules:\n  - "MATCH,Nodal"\n')


def split_targets(cfg):
    """Client-only exceptions. Never broaden an input string into a keyword match."""
    split=cfg.get('split',{})
    require(type(split) is dict and split.keys()<={'domains','ip'},'Invalid split tunnel settings.')
    domains,networks=split.get('domains',[]),split.get('ip',[])
    require(all(type(group) is list and len(group)<=256 and all(type(s) is str for s in group)
                for group in (domains,networks)),'Enter up to 256 direct domains and 256 networks.')
    try:
        names=[]
        for name in domains:
            raw=name.removeprefix('domain:') if not name.startswith('full:') else name[5:]
            require(domain_name(raw)==raw,'Use lowercase names for direct domains.')
            names.append(('full:' if name.startswith('full:') else 'domain:')+raw)
        ranges=[]
        for block in networks:
            require('%' not in block,'Remove interface identifiers from direct IPs.')
            ranges.append(str(ipaddress.ip_network(block)))
        return names,ranges
    except ValueError:
        raise Invalid('Check direct domains and IP networks. Use CIDR network boundaries.') from None


def profile(row, client, domain, format='uri', routing=None):
    if format in ('clash','xray'):
        names,networks=split_targets(routing or {})
        if format=='clash':
            text=clash_profile(row,client,domain)
            rules=[('DOMAIN' if n.startswith('full:') else 'DOMAIN-SUFFIX')+','+n.split(':',1)[1]+',DIRECT' for n in names]
            rules+=[('IP-CIDR6' if ':' in n else 'IP-CIDR')+','+n+',DIRECT,no-resolve' for n in networks]
            return text.replace('  - "MATCH,Nodal"', ''.join('  - '+json.dumps(rule)+'\n' for rule in rules)+'  - "MATCH,Nodal"')
        config=xray_profile(row,client,domain)
        if names or networks:
            # Proxy stays first, so unmatched traffic can never fall through to direct.
            config['outbounds'].append(dict(tag='direct',protocol='freedom'))
            rules=[dict(type='field',outboundTag='direct',**{key:values}) for key,values in
                   (('domain',names),('ip',networks)) if values]
            config['routing']=dict(domainStrategy='AsIs',rules=rules)
        return json.dumps(config,separators=(',',':'),ensure_ascii=False)
    require(format=='uri','Unknown profile format.')
    name=row['name']+' · '+client['name']
    network=row['network']
    protocol=row['protocol']
    secret=client['secret']
    path=row['path']
    address,sni=profile_names(row,domain)
    host=row.get('host') or sni
    authority=row.get('authority') or sni
    mode='multi' if row.get('multiMode') else 'gun'
    negotiated=row.get('alpn') or alpn(network)
    endpoint=(f'[{address}]' if ':' in address else address)+f":{row['port']}"
    suffix='#'+quote(name,safe='')
    if protocol=='vmess':
        data=dict(v='2',ps=name,add=address,port=str(row['port']),id=secret,aid='0',scy='auto',
                  net=network,type=mode if network=='grpc' else 'none',host=host if network in PATH_NETWORKS else '',
                  path=path,tls='tls',sni=sni,alpn=negotiated)
        if network=='grpc':
            data['authority']=authority
        if row.get('fingerprint'):
            data['fp']=row['fingerprint']
        return 'vmess://'+encode(json.dumps(data,separators=(',',':'),ensure_ascii=False))
    if protocol in ('http','mixed'):
        return f"https://{quote(client_email(client),safe='')}:{secret}@{endpoint}{suffix}"
    if protocol=='hysteria':
        return f"hysteria2://{secret}@{endpoint}/?sni={sni}&alpn=h3{suffix}"
    args=dict(security='tls',sni=sni,type=network)
    if row.get('fingerprint'):
        args['fp']=row['fingerprint']
    if row.get('alpn') or network in PATH_NETWORKS or network=='grpc':
        args['alpn']=negotiated
    if protocol=='shadowsocks':
        protocol='ss'
        secret=base64.urlsafe_b64encode((row['method']+':'+secret).encode()).decode().rstrip('=')
    if protocol=='vless':
        args['encryption']='none'
    if row['vision']:
        args['flow']='xtls-rprx-vision'
    if network in PATH_NETWORKS:
        args.update(host=host,path=path)
        if network=='xhttp':
            args['mode']='auto'
    if network=='grpc':
        args.update(serviceName=path,authority=authority,mode=mode)
    return f"{protocol}://{secret}@{endpoint}?{urlencode(args)}{suffix}"


def qr(text):
    try:
        matrix=QrCode.encode_text(text,QrCode.Ecc.MEDIUM)
    except DataTooLongError:
        matrix=QrCode.encode_text(text,QrCode.Ecc.LOW)
    size=matrix.get_size()
    return [''.join('1' if matrix.get_module(x,y) else '0' for x in range(size)) for y in range(size)]


def initial():
    return dict(schema=1,revision=1,items=[],paused=False,prefs=dict(level='warning',strategy='AsIs',
                pageSize=25,expireDiff=3,trafficDiff=2,**SERVICE_PREFS))


class Core:
    """Only the owned child is replaced. No shell commands or arbitrary file inputs."""
    def __init__(self, binary, folder, api_port=18765, public=False):
        self.binary=str(binary)
        self.file=Path(folder)/'runtime.json'
        self.port=api_port
        self.socket_path=self.file.absolute().with_name('xray.sock')
        self.api_listen=str(self.socket_path)+',0600'
        self.addr='unix://'+str(self.socket_path)
        self.counters=Counters(self.binary,self.addr)
        self.listen='0.0.0.0' if public else '127.0.0.1'
        self.child=None
        self.applied=None
        self.journal=False
        self.warp_guard=None

    def running(self):
        return self.child is not None and self.child.poll() is None

    def stats(self):
        return self.counters.sample()

    def stop(self):
        self.counters.close()
        if self.running():
            self.child.terminate()
            try:
                self.child.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.child.kill()
                self.child.wait()
        self.child=None
        self.applied=None

        if self.warp_guard is not None:
            self.warp_guard.close()
            self.warp_guard=None

    def _runtime(self,config,*,validate=False):
        # Keep credentials and the ephemeral local endpoint out of the state,
        # configuration preview, API and backups. Only Xray reads the runtime file.
        if config.get('_nodalTunnel'):
            import tunnel
            runtime=copy.deepcopy(config)
            runtime.pop('_nodalTunnel')
            target=next(item for item in runtime['outbounds'] if item['tag']=='warp')
            # Restoring a backup on a host without keys must still allow panel access.
            # Leave the placeholder deny outbound in place until setup is complete.
            if tunnel.provisioned():
                target.update(tunnel.outbound())
            return runtime
        if '_nodalWarp' not in config:
            return config
        runtime=copy.deepcopy(config)
        runtime.pop('_nodalWarp')
        if not validate:
            require(self.warp_guard is not None,'WARP stream guard is unavailable.')
            outbound=next(item for item in runtime['outbounds'] if item['tag']=='warp')
            outbound['settings']['servers']=[self.warp_guard.endpoint()]
        return runtime

    def launch(self,config):
        if '_nodalWarp' in config:
            from warp_guard import WarpGuard
            self.warp_guard=WarpGuard(config['_nodalWarp'], [row['port'] for row in config['inbounds']])
        atomic(self.file,self._runtime(config))
        # Xray binds gRPC in a goroutine. A failed listen can otherwise leave the
        # stats API healthy while a newly created profile is unreachable.
        # A stale filesystem socket can survive SIGKILL. Never replace a live
        # listener or a regular file. The service owns its private runtime dir.
        if self.socket_path.is_socket():
            with socket.socket(socket.AF_UNIX) as probe:
                probe.settimeout(.25)
                try:
                    probe.connect(str(self.socket_path))
                except ConnectionRefusedError:
                    self.socket_path.unlink()
                else:
                    raise OSError('Xray control socket is already in use.')
        require(config.get('api',{}).get('listen',self.api_listen)==self.api_listen,
                'Xray control requires a private Unix socket.')
        listeners=[]
        listeners.extend((item['listen'],item['port']) for item in config.get('inbounds',[])
                         if item.get('streamSettings',{}).get('network')=='grpc')
        for address in listeners:
            with socket.socket() as probe:
                probe.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
                probe.bind(address)
                probe.listen(1)
        self.child=subprocess.Popen([self.binary,'run','-c',str(self.file)],stdin=subprocess.DEVNULL,
                                    stdout=None if self.journal else subprocess.DEVNULL,stderr=subprocess.STDOUT)
        for tick in range(30):
            time.sleep(.05)
            if not self.running():
                break
            try:
                if not self.socket_path.is_socket():
                    continue
                self.counters.read()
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
        # Guard tuning doesn't change the Xray runtime or its SOCKS credentials.
        # Preserve the child, its open streams and the guard's counters.
        if (not force and self.warp_guard and self.running() and self.applied
                and '_nodalWarp' in self.applied and '_nodalWarp' in config
                and self._runtime(self.applied,validate=True)==self._runtime(config,validate=True)):
            self.warp_guard.reconfigure(config['_nodalWarp'])
            self.applied=config
            return 'live'
        candidate=self.file.with_suffix('.check.json')
        try:
            atomic(candidate,self._runtime(config,validate=True))
            subprocess.run([self.binary,'run','-test','-c',str(candidate)],
                           capture_output=True,check=True,timeout=6)
        except (OSError,subprocess.SubprocessError):
            raise Invalid('Xray rejected the configuration. Check TLS files and protocol settings.',422)
        finally:
            candidate.unlink(missing_ok=True)
        old=self.applied
        try:
            live=not force and old and self.running() and hotcore.apply(self,config) and self.running()
        except hotcore.ListenerUnavailable:
            raise Invalid('Xray could not bind the new listener. Check port availability.',503) from None
        if live:
            try:
                atomic(self.file,self._runtime(config))
            except OSError:
                self.stop()
                self.launch(old)
                raise
            self.applied=config
            return 'live'
        self.stop()
        try:
            self.launch(config)
            return 'restart' if old is not None else 'start'
        except (Invalid,OSError,subprocess.SubprocessError):
            self.stop()
            if old is not None:
                self.launch(old)
            raise Invalid('Xray could not bind the new configuration. Check port availability.',503)


class Store:
    def __init__(self,folder,core,domain='',tls=Path('/etc/nodal/tls'),sub_port=0,panel_port=0):
        self.path=Path(folder)/'state.json'
        self.lock=threading.RLock()
        self.warning=''
        self._settings(core,domain,tls,sub_port,panel_port)
        if not self.path.exists():
            atomic(self.path,initial())
        self.data=json.loads(self.path.read_bytes())
        self._check_state(self.data)
        self._dirty=False
        self._saved_at=time.monotonic()
        self._active=None
        from diagnostics import RouteMonitor
        from health import Health
        self.health=Health()
        self.routes=RouteMonitor()
        self.tls_names=certificate_names(self.tls/'fullchain.pem') if self.domain else []
        # The CLI checks the primary name at setup. Only custom aliases need extra checks.
        for name in {r['sni'] for r in self.data['items'] if r['sni'] and r['sni']!=self.domain}:
            verify_sni(self.tls/'fullchain.pem',name)

    def _settings(self,core,domain,tls,sub_port,panel_port):
        self.core=core
        self.tls=Path(tls)
        self.domain=domain.lower()
        self.sub_port=sub_port
        self.panel_port=port_number(panel_port,optional=True)
        require(not panel_port or self.panel_port not in (sub_port,core.port),'Conflicting panel port.')
        if domain:
            require(len(domain)<=253 and all(re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?',p)
                                             for p in self.domain.split('.')), 'Invalid NODAL_DOMAIN.')
        if sub_port:
            require(domain and 1024<=sub_port<=65535 and sub_port not in (8765,18765,core.port),
                    'Check the subscription port and domain.')

    def context(self):
        return tls_context(self.tls)

    @classmethod
    def validate_state(cls,state,domain='',tls=Path('/etc/nodal/tls'),sub_port=0,panel_port=0,
                       api_port=18765,public=False):
        """Check an untrusted backup in memory, without opening state files or starting an engine."""
        try:
            store=cls.__new__(cls)
            store._settings(Core('unused','.',api_port,public),domain,tls,sub_port,panel_port)
            candidate=copy.deepcopy(state)
            store._check_state(candidate)
            return store.config(candidate)
        except (ValueError,TypeError,KeyError,IndexError,AttributeError,OverflowError,RecursionError):
            raise Invalid('Malformed backup. Check the state structure and host settings.') from None

    def _check_state(self,state):
        import revisions
        require(isinstance(state,dict) and state.keys()<=set(initial())|{'routing','changes'},'Unknown state fields.')
        require(type(state.get('schema')) is int and state['schema']==1,'Unsupported state version.')
        integer(state.get('revision'),1)
        revisions.validate(state)
        boolean(state.setdefault('paused',False))
        prefs=state.get('prefs')
        require(isinstance(prefs,dict) and prefs.keys()<=initial()['prefs'].keys(),'Invalid preferences.')
        state['prefs']=preferences(prefs)
        if 'routing' in state:
            require(isinstance(state['routing'],dict),'Invalid routing settings.')
        rows=state.get('items')
        require(isinstance(rows,list) and len(rows)<=MAX_INBOUNDS,'Invalid inbound list.')
        ids=set()
        tokens=set()
        keys=set()
        names=set()
        ports=set()
        for row in rows:
            require(isinstance(row,dict) and row.keys()<=INBOUND_FIELDS|USAGE,'Invalid inbound fields.')
            self._check_record(row,ids,names,False)
            self._connection(row,row)
            require(row['port'] not in ports,'Duplicate inbound port.')
            ports.add(row['port'])
            users=row.get('clients')
            require(isinstance(users,list) and len(users)<=MAX_CLIENTS,'Invalid client list.')
            clients=set()
            for user in users:
                require(isinstance(user,dict) and user.keys()<=CLIENT_FIELDS|USAGE|{'secret','token'},
                        'Invalid client fields.')
                self._check_record(user,ids,clients,True)
                key,token=user.get('secret'),user.get('token')
                require(isinstance(token,str) and re.fullmatch(r'[A-Za-z0-9_-]{43}',token) and token not in tokens,
                        'Invalid or duplicated subscription token.')
                pattern=(r'[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}'
                         if row['protocol'] in ('vless','vmess') else r'[A-Za-z0-9_-]{32}')
                require(isinstance(key,str) and re.fullmatch(pattern,key) and key not in keys,
                        'Invalid or duplicated client credential.')
                tokens.add(token)
                keys.add(key)

    @staticmethod
    def _check_record(record,ids,names,client):
        identifier=record.get('id')
        require(isinstance(identifier,str) and re.fullmatch('[0-9a-f]{24}',identifier) and identifier not in ids,
                'Invalid or duplicated record identifier.')
        ids.add(identifier)
        name=label(record.get('name'))
        require(name==record['name'] and name.casefold() not in names,'Invalid or duplicated name.')
        names.add(name.casefold())
        boolean(record.get('enabled'))
        integer(record.get('limit'))
        integer(record.get('expiry'),0,MAX_TIME)
        for field in ('up','down'):
            integer(record.get(field),0,2**63-1)
        usage_defaults(record)
        for field in ('createdAt','updatedAt','firstUsed','lastOnline','nextReset'):
            integer(record[field],0,MAX_TIME)
        integer(record['totalUp'],record['up'],2**63-1)
        integer(record['totalDown'],record['down'],2**63-1)
        require(record['resetInterval'] in INTERVALS and
                bool(record['nextReset'])==(record['resetInterval']!='never'),'Invalid traffic reset schedule.')
        if client:
            optional_text(record.setdefault('comment',''),256)
            days=integer(record.setdefault('startDays',0),0,36500)
            if days:
                first=record['firstUsed']
                require(record['expiry']==(first+days*DAY if first else 0),'Invalid first-use expiration.')

    def _profile_settings(self,row,b,protocol,net):
        proxy=protocol in ('http','mixed')
        same=row.get('network')==net and row.get('protocol')==protocol
        previous=row if same else {}
        address=endpoint_name(b.get('address',row.get('address','') if not proxy else previous.get('address','')),
                              'the server address',ipv6=True)
        sni=b.get('sni',row.get('sni',''))
        require(isinstance(sni,str) and sni.isascii() and (not sni or sni.isprintable()),
                'Enter a DNS name for SNI or leave it blank.')
        if sni:
            try:
                sni=domain_name(sni) if sni!=self.domain else sni
            except ValueError:
                raise Invalid('Enter a DNS name for SNI without a URL, wildcard, IP address or port.') from None
            require(self.domain,'Configure client TLS before choosing an SNI name.')
        require(not proxy or not address or address==(sni or self.domain),
                'HTTP and Mixed require the same address and SNI in HTTPS links.')
        host=endpoint_name(b.get('host',previous.get('host','')),'Host')
        authority=endpoint_name(b.get('authority',previous.get('authority','')),'gRPC authority')
        multi=boolean(b.get('multiMode',previous.get('multiMode',False)))
        require(not host or net in PATH_NETWORKS,'Host requires WebSocket, HTTPUpgrade or XHTTP.')
        require(not (authority or multi) or net=='grpc','Authority and multi mode require gRPC.')
        fingerprint=b.get('fingerprint',previous.get('fingerprint',''))
        require(fingerprint in FINGERPRINTS,'Choose a supported TLS client fingerprint.')
        require(not fingerprint or not proxy and net not in ('kcp','hysteria'),
                'This connection does not support a TLS client fingerprint.')
        resume=boolean(b.get('sessionResumption',previous.get('sessionResumption',False) if not fingerprint else False))
        require(not resume or (protocol=='vless' and net=='tcp' and not fingerprint),
                'TLS session resumption requires VLESS over TCP with the default fingerprint.')
        if resume:
            row['sessionResumption']=True
        else:
            row.pop('sessionResumption',None)
        selected=b.get('alpn',previous.get('alpn',''))
        allowed=TCP_ALPNS if net=='tcp' and not proxy else (alpn(net),)
        require(selected=='' or selected in allowed,'Choose an ALPN compatible with this transport.')
        row.update(address=address,sni=sni,host=host,authority=authority,multiMode=multi,
                   fingerprint=fingerprint,alpn=selected)

    def _connection(self,row,b):
        port=integer(b.get('port'),1,65535)
        require(port not in (8765,18765,self.core.port,self.sub_port,self.panel_port),'Port is reserved by Nodal.')
        protocol,net=b.get('protocol'),b.get('network')
        require(protocol in PROTOCOLS and net in NETWORKS,'Select a supported protocol and transport.')
        require((protocol=='hysteria')==(net=='hysteria'),'Hysteria 2 requires the Hysteria UDP transport.')
        require(protocol not in ('http','mixed') or net=='tcp','HTTP and Mixed require TCP.')
        path=b.get('path','')
        if net in PATH_NETWORKS:
            require(isinstance(path,str) and re.fullmatch(r'/[a-zA-Z0-9._/-]{0,95}',path),
                    'Use a transport path beginning with /.')
        elif net=='grpc':
            require(isinstance(path,str) and re.fullmatch(r'[a-zA-Z0-9_.-]{1,64}',path),'Enter a gRPC service name.')
        else:
            path=''
        vision=boolean(b.get('vision',False))
        require(not vision or (net=='tcp' and protocol=='vless'),'Vision requires VLESS over TCP.')
        listen=b.get('listen',row.get('listen',''))
        require(isinstance(listen,str),'Enter an IPv4 address or leave it blank.')
        if listen:
            try:
                address=ipaddress.IPv4Address(listen)
            except ValueError:
                raise Invalid('Enter an IPv4 address or leave it blank.') from None
            require(not address.is_multicast and (self.core.listen=='0.0.0.0' or address.is_loopback),
                    'In local mode, choose a loopback address or leave the address blank.')
        tls_min=b.get('tlsMin',row.get('tlsMin','1.2'))
        require(tls_min in ('1.2','1.3'),'Choose TLS 1.2 or TLS 1.3.')
        if protocol=='hysteria':
            tls_min='1.3'
        method=b.get('method',row.get('method',CIPHERS[0]))
        require(method in CIPHERS,'Choose a supported Shadowsocks method.')
        timeout=integer(b.get('udpIdleTimeout',row.get('udpIdleTimeout',60)),2,600)
        self._profile_settings(row,b,protocol,net)
        row.update(port=port,network=net,protocol=protocol,path=path,vision=vision,listen=listen,tlsMin=tls_min,
                   method=method,udpIdleTimeout=timeout,sniff=boolean(b.get('sniff',False)),
                   rejectUnknownSni=boolean(b.get('rejectUnknownSni',row.get('rejectUnknownSni',False))))
        sniff_settings(row,b)

    def config(self,state):
        now=now_ms()
        prefs=state['prefs']
        result=dict(log=dict(loglevel=prefs['level'],access='none'),
            stats={},api=dict(tag='metrics',listen=self.core.api_listen,services=['StatsService','HandlerService']),
            policy=dict(levels={'0':dict(statsUserUplink=True,statsUserDownlink=True)},
                        system=dict(statsInboundUplink=True,statsInboundDownlink=True,
                                    statsOutboundUplink=True,statsOutboundDownlink=True)),
            routing=dict(domainStrategy=prefs['strategy'],rules=[
                dict(type='field',ip=RESERVED,outboundTag='deny')]),
            inbounds=[],outbounds=[
                dict(tag='internet',protocol='freedom',streamSettings=dict(sockopt=dict(domainStrategy='UseIP')),settings=dict(
                     finalRules=[dict(action='block',ip=RESERVED)])),
                dict(tag='deny',protocol='blackhole')])
        for row in state['items']:
            if reason(row,now)!='Active':
                continue
            users=[account(row,user) for user in row['clients'] if reason(user,now)=='Active']
            if not users:
                continue
            require(self.domain,'Run sudo nodal setup on the server and configure client TLS. Panel HTTPS alone does not enable clients.')
            require(row['port'] not in (self.sub_port,self.core.port,8765,18765,self.panel_port),'Port is reserved by Nodal.')
            protocol=row['protocol']
            settings=dict(clients=users)
            if protocol=='vless':
                settings['decryption']='none'
            elif protocol=='shadowsocks':
                settings['network']='tcp'
            elif protocol=='http':
                settings=dict(accounts=users,allowTransparent=False)
            elif protocol=='mixed':
                settings=dict(accounts=users,auth='password',udp=False)
            elif protocol=='hysteria':
                settings['version']=2
            stream=stream_settings(row)
            stream['tlsSettings'].update(rejectUnknownSni=row.get('rejectUnknownSni',False),
                certificates=[dict(certificateFile=str(self.tls/'fullchain.pem'),keyFile=str(self.tls/'privkey.pem'))])
            result['inbounds'].append(dict(tag=row['id'],protocol=protocol,listen=row.get('listen') or self.core.listen,
                port=row['port'],settings=settings,streamSettings=stream,
                sniffing=dict(enabled=row['sniff'],destOverride=row['sniffProtocols'],routeOnly=row['sniffRouteOnly'],
                              metadataOnly=row['sniffMetadata'],ipsExcluded=row['sniffExcludedIps'],
                              domainsExcluded=['domain:'+d for d in row['sniffExcludedDomains']])))
        from routing import configure
        configure(result,state)
        if any(o['protocol']=='warp' for o in state.get('routing',{}).get('outbounds',[])):
            import warp
            port=40001 if result.get('_nodalTunnel') else warp.PORT
            require(port not in (self.panel_port,self.sub_port,self.core.port)
                    and all(row['port']!=port for row in state['items']),
                    f'Cloudflare WARP needs local port {port}. Move the conflicting Nodal listener first.')
        split_targets(state.get('routing',{}))
        return result

    def _membership(self,state):
        # Only eligibility changes can affect runtime config between edits.
        now=now_ms()
        return frozenset(user['id'] for row in state['items'] if reason(row,now)=='Active'
                         for user in row['clients'] if reason(user,now)=='Active')

    def flush(self):
        if self._dirty:
            atomic(self.path,self.data)
            self._dirty=False
            self._saved_at=time.monotonic()

    def collect(self, *, background=False):
        now=now_ms()
        targets={}
        for row in self.data['items']:
            targets[('inbound',row['id'])]=row
            for user in row['clients']:
                targets[('user',client_email(user))]=user
        urgent=False
        for record in targets.values():
            if record['nextReset'] and record['nextReset']<=now:
                record.update(up=0,down=0,nextReset=next_reset(record['resetInterval'],now))
                self._dirty=urgent=True
        if self.core.running():
            metrics=self.core.stats()
            self.routes.sample(self.data.get('routing',{}),metrics)
            for metric in metrics:
                parts=metric['name'].split('>>>')
                if len(parts)!=4 or parts[2]!='traffic' or parts[3] not in ('uplink','downlink'):
                    continue
                dest=targets.get(tuple(parts[:2]))
                amount=int(metric.get('value',0))
                if dest and amount>0:
                    up=parts[3]=='uplink'
                    if parts[0]=='user':
                        self.routes.traffic(dest['id'], now//1000, up, amount)
                    dest['up' if up else 'down']+=amount
                    dest['totalUp' if up else 'totalDown']+=amount
                    dest['lastOnline']=now
                    urgent=urgent or bool(dest['limit']) or not dest['firstUsed']
                    if not dest['firstUsed']:
                        dest['firstUsed']=now
                        if dest.get('startDays'):
                            dest['expiry']=now+dest['startDays']*DAY
                    self._dirty=True
        # First use, resets and capped accounts are durable on every sample.
        if not background or urgent or time.monotonic()-self._saved_at>=30:
            self.flush()

    def tick(self):
        with self.lock:
            try:
                self.collect(background=True)
                if not self.data['paused']:
                    active=self._membership(self.data)
                    if self._active!=active or not self.core.running():
                        # Enforce automatic expiry and caps on established sessions too.
                        self._activate(self.data,force=bool(self._active and self._active-active))
                self.warning=''
            except (ValueError,OSError,Invalid,subprocess.SubprocessError):
                self.core.stop()
                self.warning='Engine paused. Check ports, certificate, storage and statistics service.'

    def readings(self,now,running):
        """Yield current client and inbound status under the store lock."""
        for i,row in enumerate(self.data['items']):
            status=reason(row,now)
            active=online=False
            for j,user in enumerate(row['clients']):
                state=reason(user,now) if status=='Active' else 'Inbound unavailable'
                connected=bool(running and state=='Active' and user['lastOnline'] and
                               0<=now-user['lastOnline']<60000)
                active |= state=='Active'
                online |= connected
                yield i,j,user,state,connected
            yield i,-1,row,'Waiting' if status=='Active' and not active else status,online

    def view(self):
        with self.lock:
            now=now_ms()
            from compatibility import advice
            result=copy.deepcopy({k:v for k,v in self.data.items() if k!='changes'})
            running=self.core.running()
            for i,j,_,status,online in self.readings(now,running):
                row=result['items'][i]
                if j<0:
                    row['clash']=clash_supported(row)
                    row['compatibility']=advice(row,self.domain,self.data.get('routing',{}))
                    item=row
                else:
                    item=row['clients'][j]
                    del item['secret'],item['token']
                item.update(status=status,online=online)
            result.update(state='ready',timestamp=now//1000,domain=self.domain,tlsNames=list(self.tls_names),subscriptions=bool(self.sub_port),
                          subscriptionPort=self.sub_port,running=running,warning=self.warning,listen=self.core.listen)
            return result

    def _subscriber(self,token):
        now=now_ms()
        if self.sub_port and self.core.running() and isinstance(token,str) and token.isascii():
            for row in self.data['items']:
                if reason(row,now)!='Active':
                    continue
                for user in row['clients']:
                    if secrets.compare_digest(user['token'],token) and reason(user,now)=='Active':
                        return row,user
        return None

    def subscription(self,token,format='uri'):
        with self.lock:
            match=self._subscriber(token)
            if match and (format in ('uri','xray') or format=='clash' and clash_supported(match[0])):
                try:
                    link=self._link(*match,dict(format=format))
                except Invalid:
                    return None
                return (encode(link) if format=='uri' and self.data['prefs']['subEncode'] else link).encode()
        return None

    def subscription_info(self,token):
        with self.lock:
            match=self._subscriber(token)
            if match:
                _,user=match
                return (f"upload={user['up']}; download={user['down']}; total={user['limit']}; "
                        f"expire={user['expiry']//1000}")
        return None

    def _link(self,row,user,b):
        from compatibility import preflight
        preflight(self,row,user)
        fmt=b.get('format','uri')
        require(fmt in ('uri','xray','clash'),'Unknown profile format.')
        require(fmt!='clash' or clash_supported(row),'These connection settings require an Xray profile.')
        if boolean(b.get('subscription',False)):
            require(self.sub_port,'Enable HTTPS subscriptions on the host first.')
            suffix='/'+fmt if fmt!='uri' else ''
            path=self.data['prefs']['subPath']
            return f"https://{self.domain}:{self.sub_port}/{path}/{user['token']}{suffix}"
        return profile(row,user,self.domain,fmt,self.data.get('routing'))

    def share(self,b):
        row=find(self.data['items'],b.get('id'))
        user=find(row['clients'],b.get('client'))
        now=now_ms()
        require(self.core.running() and reason(row,now)==reason(user,now)=='Active',
                'Enable the inbound and client and check their quotas before sharing.')
        link=self._link(row,user,b)
        return dict(link=link,qr=qr(link))

    @staticmethod
    def _scope(rows,b):
        # Only an omitted id selects all. An empty or stale id must never expand the scope.
        return [find(rows,b['id'])] if 'id' in b else rows

    @staticmethod
    def _client_template(user):
        result={k:v for k,v in user.items() if k in CLIENT_FIELDS}
        if result.get('startDays'):
            result['expiry']=0
        return result

    def _template(self,row,with_clients=True):
        result={k:copy.deepcopy(v) for k,v in row.items() if k in INBOUND_FIELDS and k!='clients'}
        result['clients']=[self._client_template(user) for user in row['clients']] if with_clients else []
        return result

    def _activate(self,state,force=False):
        active=self._membership(state)
        config=self.config(state)
        activation=None
        if state['paused']:
            self.core.stop()
        else:
            activation=self.core.apply(config,force=force)
        self._active=active
        return activation

    def change(self,b):
        with self.lock:
            action=b.get('action')
            if type(b.get('revision')) is not int or b['revision']!=self.data['revision']:
                raise Invalid('Configuration changed. Refresh and review your changes.',409)
            if action=='share':
                return self.share(b)
            require(b.get('confirmed') is True,'Confirm the change first.')
            if action=='export-inbound':
                return dict(inbound=self._template(find(self.data['items'],b.get('id'))))
            if action=='export-links':
                require(self.core.running(),'Resume the engine before exporting links.')
                now=now_ms()
                selected=self._scope(self.data['items'],b)
                if b.get('format')=='clash':
                    selected=[row for row in selected if clash_supported(row)]
                    require(selected,'No Mihomo-compatible inbounds in this selection.')
                links=[self._link(row,user,b) for row in selected if reason(row,now)=='Active'
                       for user in row['clients'] if reason(user,now)=='Active']
                require(links,'No active clients in the selection.')
                return dict(links=links)
            self.collect()
            candidate=copy.deepcopy(self.data)
            created={}
            import revisions
            scope,source=action,b
            if action=='rollback':
                scope,source=revisions.restore(self,candidate,b.get('target'))
            elif action=='prefs':
                candidate['prefs']=preferences({**candidate['prefs'],**b})
            elif action=='routing':
                require(isinstance(b.get('routing'),dict),'Invalid routing settings.')
                candidate['routing']=b.get('routing')
            elif action in ('pause','resume'):
                candidate['paused']=action=='pause'
            elif action=='restart':
                require(not candidate['paused'],'Resume the engine before restarting.')
            elif action=='quick-create':
                require(not candidate['paused'],'Resume the engine before creating a shareable profile.')
                created=self._quick_create(candidate['items'],b)
            else:
                self.edit(candidate['items'],b,action)
            def uses_tunnel(state):
                cfg=state.get('routing')
                settings=cfg.get('warpSettings') if isinstance(cfg,dict) else None
                return isinstance(settings,dict) and settings.get('mode')=='tunnel'
            if uses_tunnel(candidate) and not uses_tunnel(self.data):
                import tunnel
                require(tunnel.status()['ready'],'Verify the isolated gateway with sudo nodal tunnel status before switching.')
            candidate['revision']+=1
            revisions.record(self,candidate,action,scope,source)
            removed=(self._active or frozenset())-self._membership(candidate)
            # Only an explicit single deletion may let an existing stream drain.
            # Other revocations (disable, quota, expiry) terminate active streams.
            immediate=action=='delete-client' and boolean(b.get('disconnectNow',False))
            drain=action=='delete-client' and removed=={b.get('client')}
            activation=self._activate(candidate,force=action=='restart' or immediate or bool(removed and not drain))
            if activation in ('live','restart'):
                created['activation']=activation
            try:
                atomic(self.path,candidate)
            except OSError:
                # Never keep a new account live after a failed durable commit.
                try:
                    self._activate(self.data,force=True)
                except Exception:
                    self.core.stop()
                    raise
                raise
            self.data=candidate
            if action in ('delete-client','delete-depleted','rotate'):
                self.routes.prune(candidate['items'],b.get('client') if action=='rotate' else None)
            self.warning=''
            return dict(revision=candidate['revision'],**created)

    @staticmethod
    def _details(target,b,now,client):
        name=label(b.get('name'))
        enabled=boolean(b.get('enabled'))
        limit=integer(b.get('limit'))
        expiry=integer(b.get('expiry'),0,MAX_TIME)
        if client:
            comment=optional_text(b.get('comment',target.get('comment','')),256)
            days=integer(b.get('startDays',target.get('startDays',0)),0,36500)
            if days:
                first=target['firstUsed']
                derived=first+days*DAY if first else 0
                require(expiry in (0,derived),'Choose a fixed expiration or a duration from first use.')
                expiry=derived
            target.update(comment=comment,startDays=days)
        interval=b.get('resetInterval',target['resetInterval'])
        if interval!=target['resetInterval']:
            target.update(resetInterval=interval,nextReset=next_reset(interval,now))
        target.update(name=name,enabled=enabled,limit=limit,expiry=expiry,updatedAt=now)
        if boolean(b.get('reset',False)):
            target.update(up=0,down=0)

    def _add_clients(self,row,entries,now):
        users=row['clients']
        require(len(users)+len(entries)<=MAX_CLIENTS,'Maximum of 500 clients per inbound.')
        names={user['name'].casefold() for user in users}
        for entry in entries:
            user=fresh_record(now)
            self._details(user,entry,now,True)
            name=user['name'].casefold()
            require(name not in names,'Client name already exists. No clients were added.')
            names.add(name)
            user.update(token=secrets.token_urlsafe(32),secret=self.new_secret(row))
            users.append(user)

    def _set_inbound(self,rows,row,b,now):
        require(not row['clients'] or b.get('protocol')==row['protocol'],'Remove clients before changing protocol.')
        self._connection(row,b)
        self._details(row,b,now,False)
        for other in rows:
            if other is not row:
                require(row['port']!=other['port'],'Port is already assigned.')
                require(row['name'].casefold()!=other['name'].casefold(),'Inbound name already exists.')
        if row['sni'] and row['sni']!=self.domain:
            verify_sni(self.tls/'fullchain.pem',row['sni'])

    def _new_inbound(self,rows,entry,clients,now):
        require(len(rows)<MAX_INBOUNDS,'Maximum of 128 inbounds.')
        row=dict(fresh_record(now),clients=[])
        self._set_inbound(rows,row,entry,now)
        self._add_clients(row,clients,now)
        rows.append(row)
        return row

    def _free_port(self,rows,network):
        # Include inactive listeners and ports held by Nodal outside Xray.
        reserved={8765,18765,self.core.port,self.sub_port,self.panel_port}
        reserved.update(r['port'] for r in rows)
        if any(o['protocol']=='warp' for o in self.data.get('routing',{}).get('outbounds',[])):
            import warp
            reserved.update((warp.PORT,40001))
        kind=socket.SOCK_DGRAM if network in ('kcp','hysteria') else socket.SOCK_STREAM
        try:
            for _ in range(16):
                with socket.socket(socket.AF_INET,kind) as probe:
                    probe.bind((self.core.listen,0))
                    port=probe.getsockname()[1]
                    if port>=1024 and port not in reserved:
                        return port
        except OSError:
            pass
        raise Invalid('Could not select a free port. Enter an unused port and try again.')

    def _quick_create(self,rows,b):
        """Create both records on the candidate state. Only change() may apply or persist them."""
        require(self.domain,'Run sudo nodal setup on the server and configure client TLS first.')
        fields=(INBOUND_FIELDS-{'id','clients'})|{'action','revision','confirmed','clientName','client'}
        require(b.keys()<=fields,'Use one inbound and one client for quick creation.')
        client=b.get('client',{})
        require(isinstance(client,dict) and client.keys()<=CLIENT_FIELDS-{'id','name'},
                'Use clientName and valid client settings without credentials.')
        now=now_ms()
        defaults=dict(enabled=True,limit=0,expiry=0)
        entry={**defaults,**b}
        protocol=entry.setdefault('protocol','vless')
        net=entry.setdefault('network','hysteria' if protocol=='hysteria' else 'tcp')
        entry.setdefault('vision',protocol=='vless' and net=='tcp')
        entry.setdefault('path','connect' if net=='grpc' else '/')
        if integer(entry.get('port',0),0,65535)==0:
            entry['port']=self._free_port(rows,net)
        first=dict(defaults,name=b.get('clientName','Client 1'),**client)
        row=self._new_inbound(rows,entry,[first],now)
        user=row['clients'][0]
        require(reason(row,now)==reason(user,now)=='Active',
                'Enable both records and use a future expiry to create a shareable profile.')
        return dict(id=row['id'],client=user['id'],port=row['port'])

    @staticmethod
    def _bulk(b):
        count=integer(b.get('count'),1,MAX_CLIENTS)
        start=integer(b.get('start',1),0,999999)
        prefix=optional_text(b.get('prefix',''),32)
        postfix=optional_text(b.get('postfix',''),32)
        naming=b.get('naming','random')
        require(naming in ('random','prefix-random','prefix-random-number','prefix-random-number-postfix','number'),
                'Choose a naming method.')
        entries=[]
        for index in range(start,start+count):
            name='' if naming=='random' else prefix
            if naming!='number':
                name+=secrets.token_hex(4)
            if naming not in ('random','prefix-random'):
                name+=str(index)
            if naming in ('number','prefix-random-number-postfix'):
                name+=postfix
            entries.append(dict(b,name=name))
        return entries

    def _maintenance(self,rows,b,action,now):
        selected=self._scope(rows,b)
        if 'client' in b:
            require(action=='reset-clients' and 'id' in b,'Select one inbound and client.')
        for row in selected:
            if action=='delete-depleted':
                row['clients']=[c for c in row['clients'] if not depleted(c,now)]
            else:
                targets=[row] if action=='reset-inbounds' else row['clients']
                if 'client' in b:
                    targets=[find(targets,b['client'])]
                for target in targets:
                    target.update(up=0,down=0,updatedAt=now)

    def edit(self,rows,b,action):
        now=now_ms()
        if action in ('reset-inbounds','reset-clients','delete-depleted'):
            return self._maintenance(rows,b,action,now)
        if action=='new-inbound':
            return self._new_inbound(rows,b,[],now)
        if action=='import-inbound':
            entry=b.get('inbound')
            require(isinstance(entry,dict) and entry.keys()<=INBOUND_FIELDS,'Use an exported inbound template.')
            clients=entry.get('clients',[])
            require(isinstance(clients,list) and len(clients)<=MAX_CLIENTS and
                    all(isinstance(c,dict) and c.keys()<=CLIENT_FIELDS for c in clients),
                    'Import client settings without credentials, usage or runtime fields.')
            return self._new_inbound(rows,entry,clients,now)
        row=find(rows,b.get('id'))
        if action=='clone-inbound':
            entry=self._template(row,boolean(b.get('withClients',False)))
            entry.update(name=b.get('name'),port=b.get('port'))
            if 'sessionResumption' in b:
                entry['sessionResumption']=b['sessionResumption']
            return self._new_inbound(rows,entry,entry['clients'],now)
        if action=='inbound':
            return self._set_inbound(rows,row,b,now)
        if action=='delete-inbound':
            require(not row['clients'],'Remove clients before deleting an inbound.')
            rows.remove(row)
            return
        if action=='bulk-clients':
            return self._add_clients(row,self._bulk(b),now)
        if action=='copy-clients':
            source=find(rows,b.get('source'))
            require(source is not row,'Choose a different source inbound.')
            ids=b.get('clients')
            require(isinstance(ids,list) and 1<=len(ids)<=MAX_CLIENTS and
                    all(isinstance(i,str) for i in ids) and len(set(ids))==len(ids),
                    'Choose one or more distinct clients to copy.')
            entries=[self._client_template(find(source['clients'],i)) for i in ids]
            return self._add_clients(row,entries,now)
        if action=='new-client':
            return self._add_clients(row,[b],now)
        user=find(row['clients'],b.get('client'))
        if action=='delete-client':
            row['clients'].remove(user)
        elif action=='rotate':
            user.update(token=secrets.token_urlsafe(32),secret=self.new_secret(row),updatedAt=now)
        else:
            require(action=='client','Unknown client operation.')
            self._details(user,b,now,True)
            require(all(c is user or c['name'].casefold()!=user['name'].casefold() for c in row['clients']),
                    'Client name already exists.')

    @staticmethod
    def new_secret(row):
        return str(uuid.uuid4()) if row['protocol'] in ('vless','vmess') else secrets.token_urlsafe(24)

"""Private administration and an isolated optional HTTPS subscription listener."""
import base64
import os, hashlib, secrets, time, json, re, threading, getpass, sys, stat
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import ssl, signal, subprocess, ipaddress
from access import allowed_networks, domain_name, panel_path, tls_context, VERSION
from engine import Store, Core, Invalid
from metrics import Monitor
from dashboard import Dashboard
from control import SetupServer
from routing import redacted

class Activity:
    """Shared by both administration listeners. Never store payloads or credentials."""
    def __init__(self):
        self.rows=deque(maxlen=500)
        self.lock=threading.Lock()
    def record(self,action,ok=True):
        with self.lock:
            self.rows.appendleft(dict(time=int(time.time()),action=action,ok=ok))
    def recent(self,count=500):
        with self.lock:
            return list(self.rows)[:count]


def expiry(folder):
    try:
        output=subprocess.check_output(['/usr/bin/openssl','x509','-noout','-enddate',
            '-in',str(Path(folder)/'fullchain.pem')],timeout=3,stderr=subprocess.DEVNULL)
        return int(ssl.cert_time_to_seconds(output.decode().strip().split('=',1)[1]))
    except (OSError,ValueError,IndexError,subprocess.SubprocessError):
        return 0


ROOT=Path(__file__).resolve().parent
TTL=900
PIN_PATH=Path(os.environ.get("CREDENTIALS_DIRECTORY","/etc/nodal"))/'pin'

def private_pin(fd, path):
    """Keep disk copies owner-only. Account for the named-user ACL on LoadCredential files."""
    import struct
    info=os.fstat(fd)
    if not stat.S_ISREG(info.st_mode) or info.st_uid not in (0,os.geteuid()):
        return False
    mode=stat.S_IMODE(info.st_mode)
    if mode in (0o400,0o600):
        return True
    if (path!=Path('/run/credentials/nodal.service/pin') or mode!=0o440
            or info.st_uid!=0 or os.geteuid()==0):
        return False
    # With a POSIX ACL the group bits show the mask, not the group entry.
    # Linux ACL v2: owner, named service UID, owning group, mask, other.
    try:
        acl=os.getxattr(fd,'system.posix_acl_access')
    except OSError:
        return False
    if len(acl)!=44 or acl[:4]!=struct.pack('<I',2):
        return False
    entries=list(struct.iter_unpack('<HHI',acl[4:]))
    unnamed=0xffffffff
    return entries==[(1,4,unnamed),(2,4,os.geteuid()),(4,0,unnamed),
                     (16,4,unnamed),(32,0,unnamed)]


def load_verifier(path):
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as f:
        if not private_pin(f.fileno(),path):
            sys.exit('PIN verifier permissions are too broad.')
        key=f.read(49)
    if len(key)!=48:
        sys.exit('Invalid PIN verifier length.')
    return key


def derive(pin,salt):
    return hashlib.scrypt(pin.encode('ascii'),salt=salt,n=32768,r=8,p=1,maxmem=64*1024*1024,dklen=32)

def set_pin(path):
    pin=getpass.getpass('New six-digit Nodal PIN: ')
    if not re.fullmatch('[0-9]{6}',pin) or pin in ('293000','123456','654321') or len(set(pin))==1:
        sys.exit('Choose six digits. Avoid common codes, sequences and repeated digits.')
    if getpass.getpass('Confirm PIN: ')!=pin:
        sys.exit('PINs differ.')
    salt=secrets.token_bytes(16)
    tmp=path.with_name('.pin-'+secrets.token_hex(8))
    try:
        with os.fdopen(os.open(tmp,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),'wb') as f:
            f.write(salt+derive(pin,salt))
        os.replace(tmp,path)
    finally:
        tmp.unlink(missing_ok=True)

class Sessions:
    def __init__(self,key):
        if len(key)!=48:
            raise ValueError('Invalid PIN verifier')
        self.key=key
        self.failures=deque()
        self.tokens={}
        self.lock=threading.Lock()
    def login(self,pin,seconds=TTL):
        with self.lock:
            now=time.monotonic()
            while self.failures and now-self.failures[0]>=300:
                self.failures.popleft()
            if len(self.failures)>=5:
                return 429,{}
            if not isinstance(pin,str) or not re.fullmatch('[0-9]{6}',pin) or not secrets.compare_digest(derive(pin,self.key[:16]),self.key[16:]):
                self.failures.append(now)
                return 401,{}
            self.failures.clear()
            token=secrets.token_hex(32)
            self.tokens={k:v for k,v in self.tokens.items() if v>now}
            if len(self.tokens)>=8:
                del self.tokens[next(iter(self.tokens))]
            self.tokens[token]=now+seconds
            return 200,dict(token=token,seconds=seconds)
    def check(self,token,logout=False):
        with self.lock:
            expiry=self.tokens.get(token,0)
            if logout or expiry<=time.monotonic():
                self.tokens.pop(token,None)
            return expiry>time.monotonic()

class Handler(BaseHTTPRequestHandler):
    wbufsize=8192
    server_version='Nodal'
    sys_version=''
    def log_message(self,*args):
        pass
    def setup(self):
        super().setup()
        self.connection.settimeout(6)
    def send(self,status,data=None,mime='application/json',*,location=None):
        if mime=='application/json':
            data=json.dumps(data or {},separators=(',',':')).encode()
        self.send_response(status)
        if location is not None:
            self.send_header('Location',location)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'self' 'unsafe-inline'; script-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(data)
        # Linux may reset a closing socket if the TLS record carrying a rejected
        # POST body is still pending. Flush the response and discard at most one
        # small record without parsing untrusted input or delaying the response.
        if status>=400 and self.command=='POST' and not getattr(self,'body_started',False):
            self.wfile.flush()
            length=self.headers.get('Content-Length','')
            if re.fullmatch(r'[0-9]{1,5}',length) and 0<int(length)<=16384:
                self.connection.settimeout(0.25)
                try:
                    self.rfile.read1(int(length))
                except OSError:
                    pass
    def allowed(self):
        host=self.headers.get('Host','')
        if len(self.headers.get_all('Host',[]))!=1 or len(self.headers.get_all('Origin',[]))>1:
            return False
        if isinstance(self.connection,ssl.SSLSocket):
            expected='https://'+self.server.authority
            valid=host.lower()==self.server.authority
        else:
            expected='http://'+host
            # SSH may map a different loopback port on the operator's computer.
            local=re.fullmatch(r'(?:127\.0\.0\.1|localhost):([0-9]{1,5})',host)
            valid=bool(local and 1<=int(local[1])<=65535)
        return (valid and self.headers.get('Origin',expected)==expected
                and self.headers.get('Sec-Fetch-Site','none') in ('none','same-origin'))
    def token(self):
        value=self.headers.get('Authorization','')
        return value[7:] if value.startswith('Bearer ') else ''
    def panel_route(self):
        """Match the configured prefix exactly, after the usual host and origin checks."""
        base=self.server.base_path
        if base=='/':
            return self.path
        # BaseHTTPRequestHandler collapses multiple leading slashes. Reject aliases
        # and never derive a redirect target from request headers or the request URI.
        if self.path!=self.requestline.split()[1]:
            self.send(404)
        elif self.command=='GET' and self.path==base[:-1]:
            self.send(308,location=base)
        elif self.path.startswith(base):
            return '/'+self.path[len(base):]
        else:
            self.send(404)
        return None
    def do_GET(self):
        if not self.allowed():
            return self.send(403)
        path=self.panel_route()
        if path is None:
            return
        if path in self.server.assets:
            data,mime=self.server.assets[path]
            return self.send(200,data,mime)
        if not self.server.auth.check(self.token()):
            return self.send(401)
        if path=='/api/ping':
            return self.send(200,dict(ok=True))
        live=re.fullmatch(r'/api/live/([0-9]{1,16})/([0-9]{1,16})/([0-9]{1,12})',path)
        if path=='/api/status' or live:
            status=dict(host=self.server.monitor.snapshot(),version=VERSION,
                events=self.server.activity.recent(20),xrayVersion=self.server.xray_version,
                certificates=self.server.certificates,
                panel=self.server.panel_url,secure=isinstance(self.connection,ssl.SSLSocket))
            if live:
                revision,cursor,since=map(int,live.groups())
                host=status['host']
                if host and since:
                    history=host['history']
                    for pos in range(len(history)-1,-1,-1):
                        if history[pos][0]==since:
                            host['history']=history[pos+1:]
                            host['since']=since
                            break
                return self.send(200,dict(status=status,inventory=self.server.dashboard.read(revision,cursor)))
            return self.send(200,status)
        if path=='/api/events':
            return self.send(200,dict(events=self.server.activity.recent()))
        if path=='/api/config':
            store=self.server.store
            with store.lock:
                config=redacted(store.config(store.data))
            return self.send(200,config)
        store=self.server.store
        if path=='/api/changes':
            import revisions
            return self.send(200,revisions.view(store))
        if path=='/api/health':
            return self.send(200,dict(store.routes.health_view(store),quality=self.server.dashboard.quality()))
        if path=='/api/report':
            return self.send(200,store.routes.report(store))
        if path=='/api/routing':
            return self.send(200,self.server.store.routes.view(self.server.store))
        if path=='/api/inbounds':
            return self.send(200,self.server.dashboard.read())
        return self.send(404)
    def do_POST(self):
        if not self.allowed() or self.headers.get_content_type()!='application/json':
            return self.send(403)
        path=self.panel_route()
        if path is None:
            return
        diagnostic=path in ('/api/diagnose','/api/warp','/api/probe','/api/health','/api/client-history')
        manage=path=='/api/manage' or diagnostic
        if manage and not self.server.auth.check(self.token()):
            return self.send(401)
        if not manage and path not in ('/api/unlock','/api/lock'):
            return self.send(404)
        try:
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<=(2*1024*1024 if manage else 128):
                return self.send(400)
            self.body_started=True
            body=json.loads(self.rfile.read(size))
            if not isinstance(body,dict):
                return self.send(400)
        except (ValueError,OSError,RecursionError):
            return self.send(400)
        if path=='/api/lock':
            if self.server.auth.check(self.token(),logout=True):
                self.server.activity.record('lock')
            return self.send(200)
        if diagnostic:
            if not self.server.auth.check(self.token()):
                return self.send(401)
            try:
                store=self.server.store
                result=store.routes.run(store,path,body)
                if path=='/api/health':
                    result['quality']=self.server.dashboard.quality()
                if not self.server.auth.check(self.token()):
                    return self.send(401)
                return self.send(200,result)
            except Invalid as exc:
                return self.send(exc.code,dict(message=str(exc)))
            except (ValueError,TypeError,KeyError,RecursionError,OverflowError):
                return self.send(400,dict(message='Check the supplied routing fields.'))
        if manage:
            action=body.get('action')
            if not isinstance(action,str) or not re.fullmatch('[a-z-]{1,40}',action):
                return self.send(400)
            try:
                with self.server.store.lock:
                    if not self.server.auth.check(self.token()):
                        return self.send(401)
                    data=self.server.store.change(body)
                self.server.activity.record(action)
                return self.send(200,data)
            except Invalid as exc:
                self.server.activity.record('rejected-change',False)
                return self.send(exc.code,dict(message=str(exc)))
            except (OSError,ValueError,subprocess.SubprocessError):
                self.server.activity.record('engine-error',False)
                return self.send(503,dict(message='Check engine health and storage, then refresh.'))
        seconds=60*self.server.store.data['prefs'].get('sessionMinutes',15)
        result=self.server.auth.login(body.get('pin'),seconds)
        if result[0]!=429:
            self.server.activity.record('unlock',result[0]==200)
        return self.send(*result)

def make_server(key,store,port=8765):
    assets={}
    for path,name,mime in [('/','index.html','text/html'),('/app.js','app.js','text/javascript'),('/style.css','style.css','text/css')]:
        assets[path]=((ROOT/'web'/name).read_bytes(),mime+'; charset=utf-8')
    auth=Sessions(key)
    srv=ThreadingHTTPServer(('127.0.0.1',port),Handler)
    srv.dashboard=Dashboard(store)
    srv.panel_url=''
    srv.base_path='/'
    srv.activity=Activity()
    srv.activity.record('startup')
    srv.certificates=dict(panel=0,clients=expiry(store.tls) if store.domain else 0)
    srv.xray_version=''
    if Path(store.core.binary).is_file():
        try:
            srv.xray_version=subprocess.check_output([store.core.binary,'version'],timeout=3,
                stderr=subprocess.DEVNULL,text=True).splitlines()[0].split()[1]
        except (IndexError,OSError,subprocess.SubprocessError):
            pass
    srv.auth,srv.assets,srv.monitor,srv.store=auth,assets,Monitor(),store
    return srv

class Subscription(BaseHTTPRequestHandler):
    server_version='Nodal'
    sys_version=''
    def log_message(self,*args):
        pass
    def do_GET(self):
        match=re.fullmatch(r'/([a-zA-Z0-9_-]{1,32})/([a-zA-Z0-9_-]{43})(/xray|/clash)?',self.path)
        fmt=match[3][1:] if match and match[3] else 'uri'
        payload=usage=None
        if match:
            store=self.server.store
            with store.lock:
                prefs=store.data['prefs']
                if prefs.get('subPath','s')==match[1]:
                    payload=store.subscription(match[2],fmt)
                    if payload:
                        usage=store.subscription_info(match[2])
        self.send_response(200 if payload else 404)
        self.send_header('Cache-Control','private, no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        if usage:
            self.send_header('Subscription-Userinfo',usage)
            title=base64.b64encode(prefs.get('subTitle','Nodal').encode('utf-8')).decode('ascii')
            self.send_header('Profile-Title','base64:'+title)
            self.send_header('Profile-Update-Interval',str(prefs.get('subUpdateHours',12)))
        self.send_header('Content-Type',{'xray':'application/json','clash':'application/yaml; charset=utf-8'}.get(fmt,'text/plain; charset=utf-8'))
        self.send_header('Content-Length',str(len(payload or b'')))
        self.end_headers()
        if payload:
            self.wfile.write(payload)


class TLSServer(ThreadingHTTPServer):
    def __init__(self,address,handler,context):
        self.context=context
        self.slots=threading.BoundedSemaphore(12)
        super().__init__(address,handler)
    def process_request(self,request,address):
        if not self.slots.acquire(False):
            self.shutdown_request(request)
            return
        super().process_request(request,address)
    def process_request_thread(self,request,address):
        try:
            request.settimeout(5)
            with self.context.wrap_socket(request,server_side=True) as tls:
                self.finish_request(tls,address)
        except OSError:
            pass
        finally:
            self.slots.release()
            request.close()


class FeedServer(TLSServer):
    def __init__(self,store):
        self.store=store
        super().__init__((store.core.listen,store.sub_port),Subscription,store.context())


class PanelServer(TLSServer):
    def __init__(self,local,domain,networks,folder,bind='0.0.0.0',*,base_path=''):
        self.base_path=panel_path(base_path)
        self.store=local.store
        self.dashboard=local.dashboard
        self.auth=local.auth
        self.assets=local.assets
        self.monitor=local.monitor
        self.activity=local.activity
        self.xray_version=local.xray_version
        self.certificates=local.certificates
        self.certificates['panel']=expiry(folder)
        self.networks=allowed_networks(networks)
        port=self.store.panel_port
        self.authority=domain_name(domain)+':'+str(port)
        if not port:
            raise ValueError('Choose an HTTPS port first.')
        super().__init__((bind,port),Handler,tls_context(folder))
        self.panel_url=local.panel_url='https://'+self.authority+(self.base_path if base_path else '')

    def verify_request(self,request,address):
        # Authorize the TCP peer before accepting TLS. Ignore forwarding headers.
        peer=ipaddress.IPv4Address(address[0])
        return any(peer in network for network in self.networks)


if __name__=='__main__':
    if sys.argv[1:]==['set-pin']:
        set_pin(PIN_PATH)
        sys.exit()
    if not sys.platform.startswith('linux'):
        sys.exit('Host telemetry requires Linux /proc.')
    verifier=load_verifier(PIN_PATH)
    core=Core(ROOT/'xray',Path('/run/nodal'),public=os.getenv('NODAL_PUBLIC')=='1')
    core.journal=True
    store=Store('/var/lib/nodal',core,os.getenv('NODAL_DOMAIN',''),sub_port=int(os.getenv('NODAL_SUB_PORT','0')),
                panel_port=int(os.getenv('NODAL_PANEL_PORT','0')))
    server=make_server(verifier,store)
    stop=threading.Event()
    def sample():
        child=core.child
        pid=child.pid if child and child.poll() is None else -1
        if server.monitor.managed!=pid:
            server.monitor.last_scan=-60
            server.monitor.managed=pid
        server.monitor.sample()
    wake=threading.Event()
    def observe_routes():
        # A stalled control socket must never delay accounting or quota enforcement.
        while not stop.wait(5):
            try:
                store.routes.observe(store)
            except (Invalid,OSError,ValueError,subprocess.SubprocessError):
                server.activity.record('route-monitor',False)
    def benchmark():
        while not stop.wait(10):
            with store.lock:
                cfg=store.data.get('routing',{})
                paused=store.data['paused']
            if not paused:
                try:
                    store.health.tick(cfg)
                except (Invalid,OSError,ValueError,subprocess.SubprocessError):
                    server.activity.record('network-check',False)
    def collect():
        while not stop.is_set():
            signalled=wake.wait(5)
            wake.clear()
            if stop.is_set():
                break
            previous=store.warning
            if signalled:
                try:
                    with store.lock:
                        action='resume' if store.data.get('paused') else 'restart'
                        store.change(dict(action=action,confirmed=True,revision=store.data['revision']))
                    server.activity.record('cli-restart')
                except (Invalid,OSError,ValueError,subprocess.SubprocessError):
                    server.activity.record('cli-restart',False)
            store.tick()
            if store.warning!=previous:
                server.activity.record('engine-health',not bool(store.warning))
            sample()
    def shutdown(*_):
        stop.set()
        threading.Thread(target=server.shutdown,daemon=True).start()
    store.tick()
    sample()
    if store.warning:
        print(store.warning,file=sys.stderr)
    listeners=[SetupServer(store,server.activity)]
    if store.sub_port:
        listeners.append(FeedServer(store))
    if store.panel_port:
        listeners.append(PanelServer(server,os.getenv('NODAL_PANEL_DOMAIN',''),
                                     os.getenv('NODAL_PANEL_ALLOW',''),Path('/etc/nodal/panel-tls'),
                                     base_path=os.getenv('NODAL_PANEL_PATH','')))
    for listener in listeners:
        threading.Thread(target=listener.serve_forever,daemon=True).start()
    signal.signal(signal.SIGTERM,shutdown)
    signal.signal(signal.SIGUSR1,lambda *_:wake.set())
    threading.Thread(target=collect,daemon=True).start()
    threading.Thread(target=benchmark,daemon=True).start()
    threading.Thread(target=observe_routes,daemon=True).start()
    try:
        server.serve_forever()
    finally:
        stop.set()
        for listener in listeners:
            listener.shutdown()
            listener.server_close()
        with store.lock:
            try:
                store.collect()
            finally:
                core.stop()

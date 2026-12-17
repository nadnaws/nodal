"""Private administration and an isolated optional HTTPS subscription listener."""
import os, hashlib, secrets, time, json, re, threading, getpass, sys, stat
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import ssl, signal, subprocess
from engine import Store, Core, Invalid
from metrics import Monitor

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
    def login(self,pin):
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
            self.tokens[token]=now+TTL
            return 200,dict(token=token,seconds=TTL)
    def check(self,token,logout=False):
        with self.lock:
            expiry=self.tokens.get(token,0)
            if logout or expiry<=time.monotonic():
                self.tokens.pop(token,None)
            return expiry>time.monotonic()

class Handler(BaseHTTPRequestHandler):
    server_version='Nodal'
    sys_version=''
    def log_message(self,*args):
        pass
    def setup(self):
        super().setup()
        self.connection.settimeout(6)
    def send(self,status,data=None,mime='application/json'):
        if mime=='application/json':
            data=json.dumps(data or {},separators=(',',':')).encode()
        self.send_response(status)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'self' 'unsafe-inline'; script-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(data)
    def allowed(self):
        host=self.headers.get('Host','')
        port=self.server.server_port
        return host in ('127.0.0.1:'+str(port),'localhost:'+str(port)) and self.headers.get('Origin','http://'+host)=='http://'+host and self.headers.get('Sec-Fetch-Site','none') in ('none','same-origin')
    def token(self):
        value=self.headers.get('Authorization','')
        return value[7:] if value.startswith('Bearer ') else ''
    def do_GET(self):
        if not self.allowed():
            return self.send(403)
        if self.path in self.server.assets:
            data,mime=self.server.assets[self.path]
            return self.send(200,data,mime)
        if not self.server.auth.check(self.token()):
            return self.send(401)
        if self.path=='/api/status':
            return self.send(200,dict(host=self.server.monitor.snapshot()))
        if self.path=='/api/inbounds':
            return self.send(200,self.server.store.view())
        return self.send(404)
    def do_POST(self):
        if not self.allowed() or self.headers.get_content_type()!='application/json':
            return self.send(403)
        if self.path=='/api/lock':
            self.server.auth.check(self.token(),logout=True)
            return self.send(200)
        manage=self.path=='/api/manage'
        if manage and not self.server.auth.check(self.token()):
            return self.send(401)
        if not manage and self.path!='/api/unlock':
            return self.send(404)
        try:
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<=(4096 if manage else 128):
                return self.send(400)
            body=json.loads(self.rfile.read(size))
            if not isinstance(body,dict):
                return self.send(400)
        except (ValueError,OSError,RecursionError):
            return self.send(400)
        if manage:
            try:
                with self.server.store.lock:
                    if not self.server.auth.check(self.token()):
                        return self.send(401)
                    data=self.server.store.change(body)
                return self.send(200,data)
            except Invalid as exc:
                return self.send(exc.code,dict(message=str(exc)))
            except (OSError,ValueError,subprocess.SubprocessError):
                return self.send(503,dict(message='Check engine health and storage, then refresh.'))
        return self.send(*self.server.auth.login(body.get('pin')))

def make_server(key,store,port=8765):
    assets={}
    for path,name,mime in [('/','index.html','text/html'),('/app.js','app.js','text/javascript'),('/style.css','style.css','text/css')]:
        assets[path]=((ROOT/'web'/name).read_bytes(),mime+'; charset=utf-8')
    auth=Sessions(key)
    srv=ThreadingHTTPServer(('127.0.0.1',port),Handler)
    srv.auth,srv.assets,srv.monitor,srv.store=auth,assets,Monitor(),store
    return srv

class Subscription(BaseHTTPRequestHandler):
    server_version='Nodal'
    sys_version=''
    def log_message(self,*args):
        pass
    def do_GET(self):
        match=re.fullmatch(r'/s/([a-zA-Z0-9_-]{43})',self.path)
        payload=self.server.store.subscription(match[1]) if match else None
        self.send_response(200 if payload else 404)
        self.send_header('Cache-Control','private, no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Type','text/plain; charset=utf-8')
        self.send_header('Content-Length',str(len(payload or b'')))
        self.end_headers()
        if payload:
            self.wfile.write(payload)


class FeedServer(ThreadingHTTPServer):
    def __init__(self,store):
        self.store=store
        self.context=store.context()
        self.slots=threading.BoundedSemaphore(12)
        super().__init__((store.core.listen,store.sub_port),Subscription)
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


if __name__=='__main__':
    if sys.argv[1:]==['set-pin']:
        set_pin(PIN_PATH)
        sys.exit()
    if not sys.platform.startswith('linux'):
        sys.exit('Host telemetry requires Linux /proc.')
    verifier=load_verifier(PIN_PATH)
    core=Core(ROOT/'xray',Path('/run/nodal'),public=os.getenv('NODAL_PUBLIC')=='1')
    core.journal=True
    store=Store('/var/lib/nodal',core,os.getenv('NODAL_DOMAIN',''),sub_port=int(os.getenv('NODAL_SUB_PORT','0')))
    server=make_server(verifier,store)
    stop=threading.Event()
    def sample():
        child=core.child
        pid=child.pid if child and child.poll() is None else -1
        if server.monitor.managed!=pid:
            server.monitor.last_scan=-60
            server.monitor.managed=pid
        server.monitor.sample()
    def collect():
        while not stop.wait(5):
            store.tick()
            sample()
    def shutdown(*_):
        stop.set()
        threading.Thread(target=server.shutdown,daemon=True).start()
    store.tick()
    sample()
    if store.warning:
        print(store.warning,file=sys.stderr)
    feed=FeedServer(store) if store.sub_port else None
    if feed:
        threading.Thread(target=feed.serve_forever,daemon=True).start()
    signal.signal(signal.SIGTERM,shutdown)
    threading.Thread(target=collect,daemon=True).start()
    try:
        server.serve_forever()
    finally:
        stop.set()
        with store.lock:
            try:
                store.collect()
            finally:
                core.stop()

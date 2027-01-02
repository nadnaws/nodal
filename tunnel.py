"""Optional isolated WARP gateway. Leave host routes and host WARP alone."""
import base64
import grp
import json
import os
from pathlib import Path
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time

ROOT = Path('/etc/nodal/tunnel')
PEER = ROOT/'xray'
STATUS = Path('/run/nodal-tunnel/health.json')
ENDPOINT = '127.0.0.1:40001'
APP = Path('/opt/nodal')
UNIT = Path('/etc/systemd/system/nodal-tunnel.service')
IMAGE = 'localhost/nodal-gateway:0.9.0'
NAME = 'nodal-warp-gateway'
PODMAN = '/usr/bin/podman'
SERVICE = """[Unit]
Description=Nodal isolated WARP gateway
Wants=network-online.target
After=network-online.target
StartLimitIntervalSec=0

[Service]
Type=simple
RuntimeDirectory=nodal-tunnel
RuntimeDirectoryMode=0755
ExecStart=/usr/bin/python3 -EsB /opt/nodal/tunnel.py run
Restart=always
RestartSec=10
TimeoutStopSec=35
KillMode=mixed
UMask=0077
LimitCORE=0

[Install]
WantedBy=multi-user.target
"""


def _read_key(path):
    info=path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_mode & 0o027 or info.st_size>64
            or info.st_nlink!=1):
        raise ValueError('Check tunnel key permissions.')
    value=path.read_text('ascii').strip()
    raw=base64.b64decode(value,validate=True)
    if len(raw)!=32 or not any(raw):
        raise ValueError('Invalid tunnel key.')
    return value


def outbound():
    # Only local transport keys, never Cloudflare credentials.
    return dict(tag='warp',protocol='wireguard',settings=dict(
        secretKey=_read_key(PEER/'client.key'),address=['10.197.0.2','fd71:7a::2'],
        noKernelTun=True,mtu=1280,peers=[dict(endpoint=ENDPOINT,
            publicKey=_read_key(PEER/'server.pub'),allowedIPs=['0.0.0.0/0','::/0'])]))


def provisioned():
    try:
        outbound()
        return True
    except (OSError,ValueError):
        return False


def status():
    # Status crosses the container boundary. Return only bounded numeric fields.
    empty=dict(ready=False,uploadMbps=0,latencyMs=None,jitterMs=None,lossPct=None,
               checkedAt=0,history=[],recoveries=0,shapingError=False)
    def number(x, maximum=1_000_000):
        if type(x) not in (float,int) or not 0<=x<=maximum:
            raise ValueError
        return x
    def optional(x,maximum=1_000_000):
        return None if x is None else number(x,maximum)
    try:
        fd=os.open(STATUS,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(fd,'rb') as f:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                return empty
            data=json.loads(f.read(16384))
        now=int(time.time()*1000)
        at=number(data['checkedAt'],now+1000)
        history=[dict(at=number(row['at'],now+1000),latencyMs=optional(row['latencyMs']))
                 for row in data['history'][-60:]]
        return dict(ready=data['ready'] is True and now-at<30000 and provisioned(),
                    uploadMbps=number(data['uploadMbps'],10000),checkedAt=at,history=history,
                    recoveries=number(data['recoveries']),shapingError=data.get('shapingError') is True,
                    latencyMs=optional(data['latencyMs']),jitterMs=optional(data['jitterMs']),
                    lossPct=optional(data['lossPct'],100))
    except (KeyError,TypeError,ValueError,OSError,RecursionError):
        return empty


def _write(path, data, group=-1, mode=0o600):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        try:
            f.write(data)
            f.flush()
            os.fchown(f.fileno(),-1,group)
            os.fchmod(f.fileno(),mode)
            os.replace(f.name,path)
        finally:
            Path(f.name).unlink(missing_ok=True)


def _keys():
    gid=grp.getgrnam('nodal').gr_gid
    for folder in (ROOT,PEER,ROOT/'gateway',ROOT/'registration'):
        folder.mkdir(mode=0o700,exist_ok=True)
        info=folder.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid or info.st_mode&0o022:
            raise ValueError('Check root ownership of the tunnel directory.')
        if folder in (ROOT,PEER):
            os.chown(folder,0,gid)
            folder.chmod(0o750)
    for name,private,public in [('client',PEER,ROOT/'gateway'),('server',ROOT/'gateway',PEER)]:
        key=private/(name+'.key')
        if not key.exists():
            _write(key,subprocess.check_output(['wg','genkey']),gid if private==PEER else -1,
                   0o640 if private==PEER else 0o600)
        pub=subprocess.check_output(['wg','pubkey'],input=(_read_key(key)+'\n').encode())
        _write(public/(name+'.pub'),pub,gid if public==PEER else -1,0o640 if public==PEER else 0o600)
    if not (ROOT/'gateway/upload').exists():
        _write(ROOT/'gateway/upload',b'0\n')


def _build():
    # Never copy host settings, keys or enrollments into the image.
    with tempfile.TemporaryDirectory() as folder:
        for name in ('tunnel.py','gateway.py','warp.py','warp_setup.py'):
            shutil.copyfile(APP/name,Path(folder)/name)
        (Path(folder)/'Containerfile').write_text("""FROM docker.io/library/ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive
WORKDIR /opt
COPY tunnel.py gateway.py warp.py warp_setup.py ./
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl python3 iproute2 nftables wireguard-tools gpg procps dbus && python3 -B -c 'import warp_setup; warp_setup._install("noble")' && rm -rf /var/lib/apt/lists/*
ENTRYPOINT ["/usr/bin/python3","-EsB","/opt/tunnel.py","inside"]
""")
        subprocess.run([PODMAN,'build','--pull=always','--tag',IMAGE,folder],check=True,timeout=900)


def _command():
    return [PODMAN,'run','--rm','--pull=never','--name',NAME,
            '--env',f'NODAL_HOST_NETNS={os.stat("/proc/self/ns/net").st_ino}',
            '--sysctl=net.ipv4.conf.all.rp_filter=2',
            '--network=slirp4netns:allow_host_loopback=false,port_handler=rootlesskit',
            '--publish',ENDPOINT+':51820/udp','--device=/dev/net/tun','--cap-add=NET_ADMIN',
            '--sysctl=net.ipv4.ip_forward=1','--sysctl=net.ipv6.conf.all.forwarding=1',
            '--sysctl=net.ipv6.conf.all.disable_ipv6=0','--sysctl=net.ipv6.conf.default.disable_ipv6=0',
            '-v',f'{ROOT}/registration:/var/lib/cloudflare-warp:rw',
            '-v',f'{ROOT}/gateway:/etc/nodal-peer:ro',
            '-v',f'{STATUS.parent}:/run/nodal-status:rw',IMAGE]


def _client():
    if (not Path('/run/.containerenv').exists() or not Path('/etc/nodal-peer/server.key').is_file()
            or not os.environ.get('NODAL_HOST_NETNS','').isdigit()
            or int(os.environ['NODAL_HOST_NETNS'])==os.stat('/proc/self/ns/net').st_ino):
        raise ValueError('Gateway requires its dedicated container.')
    from functools import partial
    import warp_setup
    return partial(warp_setup._client,accept=True)


def _inside():
    import warp_setup as ws
    client=_client()
    # Python is PID 1 here. Honor Podman's stop request even during enrollment.
    signal.signal(signal.SIGTERM,lambda *_: sys.exit(0))
    Path('/run/dbus').mkdir(exist_ok=True)
    subprocess.run(['dbus-daemon','--system','--fork'],check=True)
    daemon=subprocess.Popen(['warp-svc'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    # A new Free registration can appear before WARP+ activation finishes.
    # The host approves this setup only after the enrollment command succeeds.
    approval=Path('/etc/nodal-peer/approved')
    while daemon.poll() is None:
        try:
            expected=approval.read_text().strip()
            if expected in ('consumer','plus'):
                plan=ws._account(client)
                if plan=='plus' or (plan=='free' and expected=='consumer'):
                    break
        except (FileNotFoundError,ValueError):
            pass
        time.sleep(2)
    else:
        raise ValueError('Gateway daemon exited.')
    client('mode','warp+doh')
    client('tunnel','protocol','set','MASQUE')
    client('connect')
    monitor=subprocess.Popen(['/usr/bin/python3','-EsB','/opt/gateway.py'])
    while daemon.poll() is None and monitor.poll() is None:
        time.sleep(1)
    raise ValueError('Gateway process stopped. Restarting the isolated container.')


def _enroll():
    import warp_setup as ws
    client=_client()
    for _ in range(30):
        try:
            client('status',timeout=4)
            break
        except ValueError:
            time.sleep(1)
    else:
        raise ValueError('Isolated warp-svc unavailable.')
    try:
        plan=ws._account(client)
    except ValueError:
        if (ws.ROOT/'reg.json').exists():
            raise ValueError('Existing registration unavailable. Retry setup later.') from None
        client('registration','new')
        plan=ws._account(client)
    secret=sys.stdin.readline(257).strip()
    if secret and plan!='plus':
        import re
        if not re.fullmatch('[A-Za-z0-9][A-Za-z0-9-]{7,255}',secret):
            raise ValueError('Invalid WARP+ license format.')
        client('registration','license',secret)
        for _ in range(10):
            if ws._account(client)=='plus':
                plan='plus'
                break
            time.sleep(1)
        else:
            raise ValueError('WARP+ activation unconfirmed.')
    if plan not in ('free','plus'):
        raise ValueError('Gateway registration unavailable.')
    print('Isolated gateway plan', 'WARP+ Unlimited' if plan=='plus' else 'Free')


def _owned():
    if UNIT.is_symlink() or (UNIT.exists() and (UNIT.stat().st_uid or UNIT.read_text()!=SERVICE)):
        raise ValueError('Refusing to change an unrelated gateway unit.')
    return UNIT.exists()


def _running():
    if not _owned():
        return None
    cmd=[PODMAN,'inspect','--type','container','--format','{{.Id}} {{.ImageName}} {{.State.Running}}',NAME]
    p=subprocess.run(cmd,capture_output=True,text=True,timeout=8)
    if p.returncode:
        return None
    data=p.stdout.strip().split()
    if len(data)!=3 or data[1]!=IMAGE or data[2]!='true':
        return None
    return data[0]


def setup(confirm):
    import warp_setup
    _owned()
    if not Path('/dev/net/tun').exists():
        raise ValueError('This server needs /dev/net/tun and kernel WireGuard support.')
    print('Experimental. Installs Podman, slirp4netns, WireGuard tools and a separate Ubuntu gateway.')
    print('Uses a separate consumer registration. The host proxy and its registration stay intact.')
    print('Cloudflare terms and privacy policy at https://www.cloudflare.com/application/terms/')
    if not confirm('Accept those terms and install or refresh this isolated WARP gateway?'):
        return
    plus=confirm('Activate WARP+ here as well? This can use another device slot.')
    if not all(shutil.which(p) for p in ('podman','slirp4netns','wg','fuse-overlayfs')):
        subprocess.run(['apt-get','update'],check=True)
        subprocess.run(['apt-get','install','--no-install-recommends','--no-remove','-y',
                        'podman','slirp4netns','wireguard-tools','fuse-overlayfs'],check=True)
    _build()
    _keys()
    if not _owned():
        if subprocess.run([PODMAN,'container','exists',NAME]).returncode!=1:
            raise ValueError('Check for an existing nodal-warp-gateway container.')
        _write(UNIT,SERVICE.encode(),mode=0o644)
    subprocess.run(['systemctl','daemon-reload'],check=True)
    subprocess.run(['systemctl','enable',UNIT.name],check=True)
    approval=ROOT/'gateway/approved'
    approval.unlink(missing_ok=True)
    subprocess.run(['systemctl','restart',UNIT.name],check=True)
    for _ in range(30):
        cid=_running()
        if cid:
            break
        time.sleep(1)
    else:
        raise ValueError('Gateway startup failed. Check journalctl -u nodal-tunnel.')
    secret=''
    if plus:
        print('The Cloudflare CLI briefly exposes the key to privileged process monitors.')
        secret=warp_setup._private('WARP+ license key (hidden): ')
        if not secret:
            raise ValueError('No key provided. Run setup again to activate WARP+.')
    subprocess.run([PODMAN,'exec','-i',cid,'/usr/bin/python3','-EsB','/opt/tunnel.py','enroll'],
                   input=(secret+'\n').encode(),check=True,timeout=180)
    _write(approval,b'plus\n' if plus else b'consumer\n')
    for _ in range(60):
        if status()['ready']:
            print('WARP trace verified in the gateway. Review TCP and UDP rules in Routing → Outbounds.')
            return
        time.sleep(1)
    raise ValueError('Gateway unverified. No panel routes were changed. Check sudo nodal tunnel status.')


def remove():
    if not _owned():
        return
    subprocess.run(['systemctl','disable','--now',UNIT.name],check=True,timeout=60)
    if Path(PODMAN).exists():
        subprocess.run([PODMAN,'image','rm','--ignore',IMAGE],check=True,timeout=90)
    UNIT.unlink()


def manage(action,mbps,confirm):
    if action!='upload' and mbps is not None:
        raise ValueError('Only tunnel upload takes a rate in Mbps.')
    if action=='setup':
        return setup(confirm)
    if action=='status':
        s=status()
        print('Isolated WARP gateway', 'ready' if s['ready'] else 'unavailable')
        print('Last HTTPS probe (ms)',s['latencyMs'],'Jitter (ms)',s['jitterMs'],
              'Failed probes (%)',s['lossPct'],'Recoveries',s['recoveries'])
        print('Upload setting (Mbps)',s['uploadMbps'] or 'off','CAKE error',s['shapingError'])
        return
    if not _owned():
        raise ValueError('Run sudo nodal tunnel setup first.')
    if action=='upload':
        if type(mbps) is not int or not 0<=mbps<=10000:
            raise ValueError('Choose 1–10000 Mbps or 0 for off.')
        _write(ROOT/'gateway/upload',f'{mbps}\n'.encode())
        print('Gateway upload setting saved. Check sudo nodal tunnel status after the next probe.')
    elif action=='stop':
        if confirm('Stop the gateway? All tunnel routes will fail closed.'):
            subprocess.run(['systemctl','disable','--now',UNIT.name],check=True)
    elif action=='start':
        subprocess.run(['systemctl','enable','--now',UNIT.name],check=True)


if __name__=='__main__':
    if sys.argv[1:]==['run']:
        os.execv(PODMAN,_command())
    elif sys.argv[1:]==['inside']:
        _inside()
    elif sys.argv[1:]==['enroll']:
        _enroll()
    else:
        sys.exit('Use sudo nodal tunnel --help.')

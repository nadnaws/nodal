"""System-level acceptance. Restricted to a clean GitHub runner with disposable data."""
import base64
import fcntl
import http.client
import json
import os
import pty
import secrets
import select
import signal
import socket
import ssl
import hashlib
import struct
import subprocess
import tempfile
import termios
import time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

if (os.geteuid()!=0 or os.getenv('NODAL_TEST_RUNNER')!='github-hosted'
        or os.getenv('GITHUB_ACTIONS')!='true' or Path('/opt/nodal').exists()):
    raise SystemExit('Only run on a fresh GitHub-hosted runner.')

def new_pin(*excluded):
    while True:
        value=str(secrets.randbelow(900000)+100000)
        if len(set(value))>=4 and value not in ('123456','654321','293000',*excluded):
            return value

repo=Path(__file__).resolve().parents[1]
pin=new_pin()
host='console.nodal.test'
client='clients.nodal.test'
local='127.0.0.1'
cli='/usr/local/bin/nodal'
token=''
def run(*args,ok=True,stdin=None):
    p=subprocess.run(list(map(str,args)),capture_output=True,input=stdin,text=True,timeout=70)
    if (p.returncode==0)!=ok:
        print('Command error',args[:2],p.returncode,p.stderr[-360:].replace(pin,'***'),flush=True)
        raise AssertionError('Unexpected exit code')
    return p.stdout.strip()

def tty(args,answers):
    pid,fd=pty.fork()
    if not pid:
        os.execv(args[0],args)
    pending=b''
    deadline=time.monotonic()+300
    try:
        while time.monotonic()<deadline:
            if not select.select([fd],[],[],1)[0]:
                continue
            try:
                packet=os.read(fd,8192)
            except OSError:
                break
            if not packet:
                break
            pending=(pending+packet)[-2000:]
            if answers and answers[0][0] in pending:
                _,answer=answers.pop(0)
                os.write(fd,answer.encode()+b'\n')
                pending=b''
        else:
            os.kill(pid,signal.SIGKILL)
            raise AssertionError('Timeout waiting for installer')
    finally:
        os.close(fd)
        _,status=os.waitpid(pid,0)
    if status or answers:
        print('Expected next prompt',answers[0][0] if answers else 'exit')
        print(pending.decode(errors='replace').replace(pin,'***').split('vless://')[0])
        raise AssertionError('Interactive command failed')

def dashboard():
    # The acceptance runner already runs under sudo. Keep the slave open to check restoration.
    master,slave=pty.openpty()
    try:
        fcntl.ioctl(slave,termios.TIOCSWINSZ,struct.pack('HHHH',28,90,0,0))
        before=termios.tcgetattr(slave)
        env=dict(os.environ,TERM='xterm-256color',COLUMNS='90',LINES='28')
        with subprocess.Popen([cli],stdin=slave,stdout=slave,stderr=slave,env=env) as proc:
            def expect(*labels,either=()):
                pending=b''
                deadline=time.monotonic()+12
                while time.monotonic()<deadline:
                    if select.select([master],[],[],0.2)[0]:
                        pending=(pending+os.read(master,8192).lower())[-65536:]
                        if all(s in pending for s in labels) and (not either or any(s in pending for s in either)):
                            return
                    elif proc.poll() is not None:
                        break
                raise AssertionError(('Dashboard did not show',labels,either,proc.poll()))
            try:
                expect(b'\x1b[?1049h',b'\x1b[?25l',b'service status')
                os.write(master,b'\x1b[C')
                expect(b'settings & backups')
                os.write(master,b'19\r')
                expect(b'view certificates')
                os.write(master,b'\x1b')
                expect(b'sections',b'commands',either=(b'settings & backups',b'tls certificates'))
                os.write(master,b'q')
                expect(b'\x1b[?25h',b'\x1b[?1049l')
                assert proc.wait(timeout=5)==0
                assert termios.tcgetattr(slave)==before,'Dashboard left terminal attributes changed'
            finally:
                if proc.poll() is None:
                    proc.kill()
    finally:
        os.close(master)
        os.close(slave)

def install(first=True,any_ip=False,bootstrap=False):
    prompts=[(b'Nodal PIN:',pin),(b'Confirm PIN:',pin),
             (b'customize the Panel Port', ''),(b'Choose an option or enter', '0')]
    if first or any_ip or bootstrap:
        # Exercise the public bootstrap against this exact branch, without fetching the old main.
        with tempfile.TemporaryDirectory() as tmp:
            curl=Path(tmp)/'curl'
            curl.write_text('#!/bin/sh\nset -eu\nwhile [ "$1" != "-o" ]; do shift; done\ncp /tmp/nodal-source.tar.gz "$2"\n')
            curl.chmod(0o700)
            script=repo/'get.sh'
            # Match the README's piped stdin. Interactive prompts must use /dev/tty.
            pipeline='cat "$1" | /bin/bash -s -- "${@:2}"'
            args=['/usr/bin/env','PATH='+tmp+':'+os.environ['PATH'],'/bin/bash','-o','pipefail',
                  '-c',pipeline,'nodal-bootstrap',str(script)]
            tty(args+(['--any-ip'] if any_ip else []),prompts if first else [])
    else:
        tty(['/bin/bash','/tmp/nodal-install.sh'],[])
    assert 'certbot' in run('certbot','--version').lower()
    assert run('systemctl','is-active','certbot.timer')=='active'
    assert run('systemctl','is-enabled','certbot.timer')=='enabled'
    assert run('systemctl','is-active','nodal')=='active'
    assert run('systemctl','is-enabled','nodal')=='enabled'
    assert run('stat','-c','%a:%U','/etc/nodal/pin')=='600:root'
    assert run('stat','-c','%a:%U','/etc/nodal/nodal.conf')=='600:root'
    assert '0.9.0' in run(cli,'version')
    assert int(run('systemctl','show','nodal','-p','LimitNOFILESoft','--value'))>=8192
    assert 'setup' in run(cli,'warp','--help')
    assert 'unavailable' in run(cli,'tunnel','status')
    assert not Path('/etc/systemd/system/nodal-tunnel.service').exists()
    assert 'guard is inactive' in run(cli,'warp','stats')
    assert 'Listening on 127.0.0.1:40000' in run(cli,'warp','health')
    assert all(Path('/opt/nodal',module).is_file() for module in ('warp.py','warp_guard.py','warp_setup.py'))
    assert 'Daily updates: disabled' in run(cli,'geo','status')
    assert run('systemctl','is-enabled','nodal-geo-update.timer',ok=False)=='disabled'
    control=Path('/run/nodal/xray.sock')
    assert control.is_socket() and control.stat().st_mode & 0o777 == 0o600
    assert run('stat','-c','%a:%U','/run/nodal')=='700:nodal'
    run('runuser','-u','nobody','--','test','-w',str(control),ok=False)
    run(cli,'status')

def dns_fixture():
    folder=Path('/etc/letsencrypt/nodal-dns')
    folder.mkdir(mode=0o700,exist_ok=True)
    path=folder/(hashlib.sha256(host.encode()).hexdigest()+'.ini')
    with os.fdopen(os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),'w') as stream:
        stream.write('dns_cloudflare_api_token = disposable-test-token\n')
    return path

def check_geo_updates():
    # Run the installed oneshot with a local data source inside its normal
    # systemd sandbox. No scheduled or manual test may fetch live releases.
    timer='nodal-geo-update.timer'
    service='nodal-geo-update.service'
    dropin=Path('/run/systemd/system')/(service+'.d')
    dropin.mkdir()
    override=dropin/'fixture.conf'
    with tempfile.TemporaryDirectory(dir='/run') as directory:
        script=Path(directory)/'offline.py'
        script.write_text("""import sys
sys.path.insert(0, '/opt/nodal')
import cli, geo_updates
samples = {'geoip': '0a0e0a02555312080a04080808001018',
           'geosite': '0a150a025553120f0802120b6578616d706c652e636f6d'}
geo_updates.fetch = lambda kind, installed: bytes.fromhex(samples[kind])
cli.main()
""")
        override.write_text(f'[Service]\nExecStart=\nExecStart=/usr/bin/python3 -IsB {script} geo update --yes\n')
        run('systemctl','daemon-reload')
        try:
            run(cli,'geo','enable',ok=False)
            run(cli,'geo','enable','--yes')
            assert run('systemctl','is-active',timer)=='active'
            assert run('systemctl','is-enabled',timer)=='enabled'
            assert 'Daily updates: enabled' in run(cli,'geo','status')
            run('systemctl','start',service)
            for name in ('geoip.dat','geosite.dat','geo-updates.json'):
                assert run('stat','-c','%a:%U','/opt/nodal/'+name)=='644:root'
            record=run('runuser','-u','nodal','--','cat','/opt/nodal/geo-updates.json')
            assert json.loads(record)['lastSuccess']>0
        finally:
            run(cli,'geo','disable','--yes')
            override.unlink()
            dropin.rmdir()
            run('systemctl','daemon-reload')
        assert run('systemctl','is-active',timer,ok=False)=='inactive'
        assert 'Daily updates: disabled' in run(cli,'geo','status')

def assert_geo_removed():
    for name in ('nodal-geo-update.service','nodal-geo-update.timer','timers.target.wants/nodal-geo-update.timer'):
        assert not os.path.lexists('/etc/systemd/system/'+name), name

def assert_purged(credential):
    assert_geo_removed()
    for path in (cli,'/opt/nodal','/etc/nodal','/var/lib/nodal','/var/backups/nodal',
                 credential,'/run/nodal','/run/credentials/nodal.service','/etc/systemd/system/nodal.service',
                 '/etc/systemd/system/multi-user.target.wants/nodal.service'):
        assert not os.path.lexists(path),path
    run('systemctl','is-active','nodal.service',ok=False)
    run('systemctl','is-enabled','nodal.service',ok=False)
    for database in ('passwd','group'):
        run('getent',database,'nodal',ok=False)
    assert run('systemctl','is-active','certbot.timer')=='active'

def api(path,body=None,status=200,port=54321,source=local,name=host):
    connection=http.client.HTTPSConnection(name,port,source_address=(source,0),timeout=6) if port!=8765 else http.client.HTTPConnection(local,port,timeout=5)
    try:
        headers={'Content-Type':'application/json','X-Forwarded-For':local}
        if token and name==host:
            headers['Authorization']='Bearer '+token
        connection.request('GET' if body is None else 'POST',path,
            None if body is None else json.dumps(body),headers)
        r=connection.getresponse()
        data=r.read()
        if r.status!=status:
            raise AssertionError((path.split('/')[1],r.status,status, json.loads(data).get('message') if r.status>=400 and data else ''))
        if name==client and status==200:
            assert r.getheader('Subscription-Userinfo')
            if path.startswith('/plans/'):
                assert r.getheader('Profile-Update-Interval')=='8'
                assert r.getheader('Profile-Title')=='base64:'+base64.b64encode('Nodal QA'.encode()).decode()
        return json.loads(data) if r.getheader('Content-Type','').startswith('application/json') else data
    finally:
        connection.close()

def login(port=54321,source=local):
    global token
    token=api('/api/unlock',dict(pin=pin),port=port,source=source)['token']
    return api('/api/status',port=port,source=source)

def assert_panel_denied(source):
    try:
        api('/',source=source)
    except OSError:
        return
    raise AssertionError('Unexpected HTTPS access from excluded address')

def manage(action,*,status=200,**fields):
    revision=api('/api/inbounds')['revision']
    return api('/api/manage',dict(action=action,revision=revision,confirmed=True,**fields),status=status)

def check_bind_privileges():
    # A runner can already allow low ports for every UID. Verify the actual
    # systemd process and its Xray child independently of the host sysctl.
    uid=run('id','-u','nodal')
    assert uid!='0'
    main=run('systemctl','show','--property=MainPID','--value','nodal')
    child=next(line.split()[-1] for line in run(cli,'status').splitlines() if line.startswith('Xray PID'))
    assert Path('/proc',child,'exe').samefile('/opt/nodal/xray')
    for pid in (main,child):
        fields=dict(line.split(':',1) for line in Path('/proc',pid,'status').read_text().splitlines())
        assert set(fields['Uid'].split())=={uid} and fields['NoNewPrivs'].strip()=='1'
        if pid==child:
            assert fields['PPid'].strip()==main
        for key in ('CapInh','CapPrm','CapEff','CapBnd','CapAmb'):
            assert int(fields[key],16)==1<<10,(pid,key,fields[key])  # CAP_NET_BIND_SERVICE only

def check_low_inbounds(created):
    check_bind_privileges()
    view=api('/api/inbounds')
    assert view['running'] and view['listen']==local and view['subscriptionPort']==9443
    rows={row['id']:row for row in view['items']}
    context=ssl.create_default_context(cafile='root.crt')
    for port,record in created.items():
        row=rows[record['id']]
        assert row['port']==port and row['protocol']=='vless' and row['status']=='Active'
        link=urlsplit(manage('share',id=row['id'],client=record['client'])['link'])
        assert (link.scheme,link.hostname,link.port)==('vless',client,port)
        params=parse_qs(link.query)
        assert params['security']==['tls'] and params['sni']==[client]
        with socket.create_connection((local,port),timeout=5) as raw:
            with context.wrap_socket(raw,server_hostname=client) as tls:
                assert tls.version()

def create_low_inbounds():
    print('Checking VLESS TLS on TCP 80 and 443, least privilege and occupied-port recovery',flush=True)
    # Panel and subscription settings must reject these ports even when free.
    assert api('/api/inbounds')['listen']==local
    for port in (80,443):
        run(cli,'port',port,ok=False)
        run(cli,'subscriptions',port,ok=False)
    first=manage('quick-create',name='VLESS 443',protocol='vless',port=443)
    manage('quick-create',name='Duplicate',port=443,status=400)
    with socket.socket() as busy:
        busy.bind((local,80))
        busy.listen()
        manage('quick-create',name='VLESS 80',protocol='vless',port=80,status=503)
        assert api('/api/inbounds')['revision']==first['revision']
        check_low_inbounds({443:first})
    second=manage('quick-create',name='VLESS 80',protocol='vless',port=80)
    created={443:first,80:second}
    check_low_inbounds(created)
    print('Checking kernel TCP measurements on a real non-root Xray socket',flush=True)
    time.sleep(5.1)  # Expire the idle snapshot before starting a short TLS session.
    context=ssl.create_default_context(cafile='root.crt')
    with socket.create_connection((local,443),timeout=5) as raw:
        with context.wrap_socket(raw,server_hostname=client):
            reading=api('/api/health')['quality']['items'][first['id']]
            assert reading['status']=='ok' and reading['connections']>=1,reading
            assert reading['rttMs'] is not None and reading['cwnd']>0
    return created

def remove_low_inbounds(created):
    for record in created.values():
        manage('delete-client',id=record['id'],client=record['client'])
        manage('delete-inbound',id=record['id'])

def issue(name,suffix=''):
    key=name+suffix+'.key'
    cert=name+suffix+'.pem'
    run('openssl','req','-new','-nodes','-newkey','rsa:2048','-subj','/CN='+name,
        '-keyout',key,'-out','request.csr')
    Path('extensions').write_text('subjectAltName=DNS:'+name+'\nextendedKeyUsage=serverAuth\nbasicConstraints=CA:FALSE\n')
    run('openssl','x509','-req','-in','request.csr','-CA','root.crt','-CAkey','root.key',
        '-CAcreateserial','-days','8','-extfile','extensions','-out',cert)
    return str(Path(cert).resolve()),str(Path(key).resolve())

print('Checking first installation and systemd PIN credentials',flush=True)
install()
assert not login(8765)['secure']
screen=run(cli,stdin='0\n')
assert 'Panel state: Running' in screen and 'Start automatically: Yes' in screen
assert 'xray state: Running' in screen and 'Please enter your selection [0-26]' in screen
tty(['/usr/bin/env','TERM=dumb',cli],[(b'[0-26]', '15'), (b'Press Enter to return', ''), (b'[0-26]', '0')])
print('Checking dashboard navigation and terminal restoration',flush=True)
dashboard()
run(cli,'disable')
run(cli,'enable')
run(cli,'stop')
run(cli,'start')
run(cli,'restart')
with tempfile.TemporaryDirectory() as tmp:
    os.chdir(tmp)
    with Path('/etc/hosts').open('a') as f:
        f.write('\n127.0.0.1 '+host+' '+client+'\n')
    run('openssl','req','-newkey','rsa:2048','-x509','-nodes','-days','10',
        '-subj','/CN=Nodal Disposable CA','-keyout','root.key','-out','root.crt')
    run('install','-m','0644','root.crt','/usr/local/share/ca-certificates/nodal-fixture.crt')
    run('update-ca-certificates')
    admin=issue(host)
    data=issue(client)
    print('Verifying certificate rejection, allowed and denied peers, PIN and API isolation',flush=True)
    run(cli,'panel',host,*data,'--allow',local,ok=False)
    run(cli,'panel',host,admin[0],data[1],'--allow',local,ok=False)
    run(cli,'panel',host,*admin,'--allow','0.0.0.0/0',ok=False)
    print('Checking guided setup, separate listeners, and client certificate reuse',flush=True)
    tty([cli,'setup'],[
        (b'Choose an option or enter', '3'), (b'DNS hostname:',host),
        (b'Full chain PEM path:',admin[0]),(b'Private key PEM path:',admin[1]),
        (b'Allowed admin IPv4',local),(b'HTTPS panel port',''),(b'HTTPS subscription port',''),
        (b'Allow public IPv4 clients?',''),(b'Apply settings?', 'y'),
        (b'Create first VLESS client on TCP 8443','y')])
    assert run('stat','-c','%a:%U','/run/nodal/setup.sock')=='600:nodal'
    assert Path('/etc/nodal/tls/fullchain.pem').read_bytes()==Path(admin[0]).read_bytes()
    assert 'NODAL_CLIENT_FROM_PANEL=1' in Path('/etc/nodal/nodal.conf').read_text()
    run(cli,'panel-off',ok=False)
    token=''
    api('/api/status',status=401)
    peer='127.0.0.2'
    assert_panel_denied(peer)
    info=login()
    assert info['secure'] and info['panel']=='https://'+host+':54321'
    assert info['certificates']['panel']>time.time() and info['xrayVersion']
    view=api('/api/inbounds')
    assert view['domain']==host and view['listen']==local and not view['subscriptions']
    assert len(view['items'])==1
    row=view['items'][0]
    assert row['port']==8443 and row['protocol']=='vless' and row['vision'] and len(row['clients'])==1
    shared,uid=row['id'],row['clients'][0]['id']
    assert urlsplit(manage('share',id=shared,client=uid)['link']).hostname==host
    tty([cli,'setup'],[])
    assert len(api('/api/inbounds')['items'])==1
    install(first=False,any_ip=True)
    token=''
    api('/api/status',status=401,source=peer)
    assert login(source=peer)['secure']
    assert api('/api/inbounds',source=peer)['items'][0]['id']==shared
    run(cli,'allow',local)
    assert login()['secure']
    assert_panel_denied(peer)
    manage('delete-client',id=shared,client=uid)
    manage('delete-inbound',id=shared)
    assert info['host']['threads'] and len(info['host']['load'])==3
    api('/api/lock',{})
    api('/api/status',status=401)
    run(cli,'base-path','invalid/path',ok=False)
    run(cli,'base-path','testConsole')
    api('/',status=404)
    api('/testConsole/api/inbounds',status=401)
    assert not login(8765)['secure']
    run(cli,'base-path','/')
    assert login()['secure']
    run(cli,'port','54322')
    login(54322)
    run(cli,'port','54321')
    print('Checking unrestricted HTTPS access, PIN protection and restored IP filtering',flush=True)
    run(cli,'allow','any')
    for source in (local,peer):
        token=''
        assert api('/',source=source)
        api('/api/status',status=401,source=source)
        api('/api/unlock',dict(pin=new_pin(pin)),status=401,source=source)
        assert login(source=source)['secure']
    assert not login(8765)['secure']
    try:
        with socket.create_connection((peer,8765),timeout=5):
            raise AssertionError('Private listener is reachable beyond 127.0.0.1')
    except ConnectionRefusedError:
        pass
    run(cli,'allow','127.0.0.1,192.0.2.5')
    assert login()['secure']
    assert_panel_denied(peer)
    with socket.socket() as busy:
        busy.bind((local,0))
        busy.listen()
        run(cli,'port',busy.getsockname()[1],ok=False)
    login()
    run(cli,'clients',client,*data,54321,'local',ok=False)
    run(cli,'clients',client,*data,9443,'local')
    run(cli,'certs')
    assert login()['certificates']['clients']>time.time()
    print('Checking real core config, bulk clients, subscriptions, quota reset and pause',flush=True)
    manage('new-inbound',name='QA',protocol='vless',network='tcp',port=10443,enabled=True,limit=0,expiry=0)
    rid=api('/api/inbounds')['items'][0]['id']
    manage('bulk-clients',id=rid,count=3,naming='number',start=1,prefix='',postfix='',enabled=True,limit=0,expiry=0)
    row=api('/api/inbounds')['items'][0]
    assert len(row['clients'])==3
    user=row['clients'][0]['id']
    share=manage('share',id=rid,client=user,subscription=True)
    path=urlsplit(share['link']).path
    assert share['qr'] and base64.b64decode(api(path,port=9443,name=client)).startswith(b'vless://')
    assert api(path+'/xray',port=9443,name=client)
    assert b'proxies' in api(path+'/clash',port=9443,name=client)
    api('/api/inbounds',status=404,port=9443,name=client)
    original=api('/api/inbounds')['prefs']
    manage('prefs',**dict(original,sessionMinutes=10,subPath='plans',subTitle='Nodal QA',subUpdateHours=8,subEncode=False))
    api(path,status=404,port=9443,name=client)
    newpath=urlsplit(manage('share',id=rid,client=user,subscription=True)['link']).path
    assert newpath.startswith('/plans/') and api(newpath,port=9443,name=client).startswith(b'vless://')
    api('/api/lock',{})
    session=api('/api/unlock',dict(pin=pin))
    assert session['seconds']==600
    token=session['token']
    history=api('/api/changes')
    prefs_edit=history['changes'][0]
    assert prefs_edit['action']=='prefs' and prefs_edit['canRollback']
    assert 'changes' not in api('/api/inbounds') and 'before' not in prefs_edit
    manage('rollback',target=prefs_edit['revision'])
    assert api('/api/inbounds')['prefs']==original
    assert api('/api/changes')['changes'][0]['action']=='rollback'
    assert 'Shadowrocket' in api('/api/inbounds')['items'][0]['compatibility']['note']
    assert 'sessions' in api('/api/client-history',dict(id=rid,client=user))
    assert api('/api/health')['checkedAt']==0
    api('/api/health',dict(server='127.0.0.1'),status=400)
    api('/api/report',status=404,port=9443,name=client)
    api(newpath,status=404,port=9443,name=client)
    manage('routing',routing=dict(outbounds=[dict(tag='warp',protocol='warp')]))
    assert 'base=32 max=1000' in run(cli,'warp','max','1000')
    assert 'base=32 max=1000' in run(cli,'warp','stats')
    assert api('/api/inbounds')['routing']['warpSettings']['burstLimit']==1000
    run(cli,'warp','max','1001',ok=False)
    assert 'base=32 max=1000' in run(cli,'warp','stats')
    print('PASS: installed CLI, panel and running guard agree on the 1000-stream maximum')
    manage('routing',routing=dict(dns=['1.1.1.1'],hosts={'example.org':'192.0.2.1'},
        outbounds=[dict(tag='secondary',protocol='freedom',strategy='UseIPv4'),
                   dict(tag='via',protocol='http',address='8.8.8.8',port=8080),
                   dict(tag='alt',protocol='socks',address='1.1.1.1',port=1080)],
        balancers=[dict(tag='pool',selector=['internet','secondary'],strategy='roundRobin')],
        rules=[dict(domain=['domain:example.org'],outboundTag='deny'),dict(network='tcp',balancerTag='pool')]))
    cfg=api('/api/config')
    assert cfg['inbounds'][0]['settings']['clients'][0]['id']=='[redacted]'
    assert cfg['routing']['rules'][0]['outboundTag']=='deny'
    report=json.dumps(api('/api/report'))
    assert all(value not in report for value in (rid,user,host,client,'secondary','8.8.8.8',token))
    print('PASS: authenticated health, private reporting and durable preference rollback')
    manage('reset-clients',id=rid)
    manage('pause')
    assert not api('/api/inbounds')['running']
    manage('resume')
    assert api('/api/inbounds')['running']
    assert api('/api/events')['events'][0]['action']=='resume'
    run(cli,'restart-xray')
    run(cli,'doctor')
    run(cli,'logs','-n','5')
    time.sleep(6)
    load=api('/api/status')['host']
    ram={k:round(v['rss']/1048576,1) for k,v in load['services'].items() if v['rss']}
    print('Test fixture RSS in MiB',ram,'install size in KiB',run('du','-sk','/opt/nodal').split()[0],flush=True)
    low_inbounds=create_low_inbounds()
    print('Checking recovery, upgrades, retained credentials and TLS deployment hook',flush=True)
    backup=Path(run(cli,'backup'))
    assert backup.is_file() and backup.stat().st_mode&0o777==0o600
    remove_low_inbounds(low_inbounds)
    manage('rotate',id=rid,client=user)
    api(path,port=9443,name=client,status=404)
    run(cli,'restore',backup,'--yes')
    assert api(path,port=9443,name=client)
    assert login()['secure']
    check_low_inbounds(low_inbounds)
    install(False)
    assert login()['secure'] and api(path,port=9443,name=client)
    check_low_inbounds(low_inbounds)
    remove_low_inbounds(low_inbounds)
    renewed=issue(host,'renew')
    folder=Path('/etc/letsencrypt/live')/('nodal-panel-'+host)
    folder.mkdir(parents=True)
    run('install','-m','0644',renewed[0],folder/'fullchain.pem')
    run('install','-m','0600',renewed[1],folder/'privkey.pem')
    os.environ['RENEWED_LINEAGE']=str(folder)
    run(cli,'deploy')
    target=Path('/etc/nodal/panel-tls/fullchain.pem')
    assert target.read_bytes()==Path(admin[0]).read_bytes()
    conf=Path('/etc/nodal/nodal.conf')
    config=[line for line in conf.read_text().splitlines() if not line.startswith('NODAL_PANEL_ACME=')]
    conf.write_text('\n'.join(config+['NODAL_PANEL_ACME=1','']))
    run(cli,'deploy')
    assert target.read_bytes()==Path(renewed[0]).read_bytes()
    assert Path('/etc/nodal/tls/fullchain.pem').read_bytes()==Path(data[0]).read_bytes()
    run(cli,'clients-from-panel')
    next_pair=issue(host,'next')
    run('install','-m','0644',next_pair[0],folder/'fullchain.pem')
    run('install','-m','0600',next_pair[1],folder/'privkey.pem')
    run(cli,'deploy')
    assert target.read_bytes()==Path(next_pair[0]).read_bytes()==Path('/etc/nodal/tls/fullchain.pem').read_bytes()
    run(cli,'clients',client,*data,9443,'local')
    assert login()['secure']
    print('Checking typed geography rules, verified update, uninstall and retained state',flush=True)
    geo_rule=dict(ip=['geoip:us'],outboundTag='deny')
    site_rule=dict(domain=['geosite:us'],outboundTag='deny')
    for kind,blob in [('geoip','0a0e0a02555312080a04010203001018'),
                      ('geosite','0a150a025553120f0802120b6578616d706c652e6f7267')]:
        data_file=Path(tmp)/(kind+'.dat')
        data_file.write_bytes(bytes.fromhex(blob))
        run(cli,'geo','install',kind,data_file,'--sha256','0'*64,'--yes',ok=False)
        run(cli,'geo','install',kind,data_file,'--sha256',hashlib.sha256(data_file.read_bytes()).hexdigest(),'--yes')
    login()
    previous=api('/api/inbounds')['routing']
    manage('routing',routing=dict(rules=[geo_rule,site_rule]))
    assert api('/api/diagnose',dict(ip='1.2.3.10',port=443))['index']==0
    check_geo_updates()
    login()
    assert api('/api/routing')['geo']['updatedAt']>0
    assert api('/api/diagnose',dict(domain='www.example.com',port=443))['index']==1
    assert api('/api/diagnose',dict(ip='1.2.3.10',port=443))['target']=='internet'
    assert api('/api/diagnose',dict(ip='8.8.8.8',port=443))['index']==0
    api('/api/probe',dict(tag='unknown'),status=400)
    run(cli,'geo','remove','geoip','--yes',ok=False)
    manage('routing',routing=previous)
    for kind in ['geoip','geosite']:
        run(cli,'geo','remove',kind,'--yes')
    install_file='/tmp/nodal-install.sh'
    digest=hashlib.sha256(Path(install_file).read_bytes()).hexdigest()
    tty([cli,'update',install_file,'--sha256',digest,'--yes'],[])
    assert login()['secure']
    run(cli,'uninstall','--yes')
    assert_geo_removed()
    assert not Path(cli).exists() and not Path('/etc/systemd/system/nodal.service').exists()
    assert Path('/var/lib/nodal/state.json').exists() and Path('/etc/nodal/pin').exists()
    print('Reinstalling from the public bootstrap with retained settings and clients',flush=True)
    install(first=False,bootstrap=True)
    assert login()['secure'] and api(path,port=9443,name=client)
    run(cli,'panel-off')
    assert not login(8765)['panel']
    assert api(path,port=9443,name=client)
    old=pin
    pin=new_pin(old)
    tty([cli,'reset-pin'],[(b'Nodal PIN:',pin),(b'Confirm PIN:',pin)])
    api('/api/unlock',dict(pin=old),status=401,port=8765)
    assert not login(8765)['secure']
    print('Checking confirmed purge with existing clients and backups',flush=True)
    unrelated=folder.parent/'unrelated.nodal.test'
    unrelated.mkdir(mode=0o700)
    run('install','-m','0644',data[0],unrelated/'fullchain.pem')
    run('install','-m','0600',data[1],unrelated/'privkey.pem')
    credential=dns_fixture()
    run(cli,'uninstall','--purge',ok=False,stdin='')
    assert credential.is_file() and backup.is_file() and api(path,port=9443,name=client)
    assert api('/api/inbounds',port=8765)['items'][0]['clients']
    run(cli,'uninstall','--purge','--yes')
    assert_purged(credential)

    print('Checking fresh setup rejects old credentials and starts empty',flush=True)
    previous_pin=pin
    pin=new_pin(old,previous_pin)
    install()
    api('/api/status',port=8765,status=401)
    api('/api/unlock',dict(pin=previous_pin),status=401,port=8765)
    info=login(8765)
    assert not info['secure'] and not info['panel']
    fresh=api('/api/inbounds',port=8765)
    assert fresh['items']==[] and not fresh['domain'] and not fresh['subscriptions']

    print('Checking standalone purge of retained state from a different directory',flush=True)
    credential=dns_fixture()
    run(cli,'uninstall','--yes')
    standalone=('/usr/bin/python3','-I','-B',repo/'purge.py')
    run(*standalone,ok=False,stdin='')
    assert not os.path.lexists(cli) and Path('/opt/nodal/.standalone').is_file()
    assert Path('/etc/nodal/pin').is_file() and Path('/var/lib/nodal/state.json').is_file()
    assert credential.is_file() and any(Path('/var/backups/nodal').glob('*.json'))
    run('/usr/bin/python3','-I','-','--yes',stdin=(repo/'purge.py').read_text())
    assert_purged(credential)
    # The manual TLS fixture has no Certbot renewal record tying it to Nodal.
    assert (folder/'fullchain.pem').read_bytes()==Path(next_pair[0]).read_bytes()
    assert (folder/'privkey.pem').read_bytes()==Path(next_pair[1]).read_bytes()
    assert (unrelated/'fullchain.pem').read_bytes()==Path(data[0]).read_bytes()
    assert (unrelated/'privkey.pem').read_bytes()==Path(data[1]).read_bytes()
    os.chdir('/')
print('System service, CLI, TLS and authenticated panel acceptance passed.',flush=True)

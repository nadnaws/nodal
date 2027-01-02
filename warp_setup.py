"""Host-only enrollment and diagnostics for the local Cloudflare WARP proxy."""
from functools import partial
import getpass
import os
from pathlib import Path
import platform
import re
import shutil
import stat
import socket
import subprocess
import sys
import tempfile
import time
import warnings
from xml.sax.saxutils import escape

import warp

ROOT = Path('/var/lib/cloudflare-warp')
KEY = Path('/usr/share/keyrings/cloudflare-warp-archive-keyring.gpg')
REPO = Path('/etc/apt/sources.list.d/cloudflare-client.list')
URL = 'https://pkg.cloudflareclient.com/'


def _create(path, data, mode):
    # Publish only a complete file. Never follow or replace an existing path.
    with tempfile.NamedTemporaryFile(dir=path.parent) as tmp:
        tmp.write(data)
        tmp.flush()
        os.fchmod(tmp.fileno(), mode)
        os.fsync(tmp.fileno())
        os.link(tmp.name, path)


def _suite(confirm=None):
    release = platform.freedesktop_os_release()
    distro = release.get('ID')
    version = release.get('VERSION_ID')
    code = release.get('VERSION_CODENAME') or release.get('UBUNTU_CODENAME')
    arch = platform.machine().lower()
    if distro == 'ubuntu' and arch in ('x86_64', 'aarch64', 'arm64'):
        supported = {'22.04': 'jammy', '24.04': 'noble', '26.04': 'resolute'}
        if version in supported and code in (None, supported[version]):
            return supported[version]
        if (version, code, arch) == ('26.10', 'stonking', 'x86_64') and confirm:
            print('Ubuntu 26.10 is outside Cloudflare’s supported releases.')
            print('Experimental setup uses Cloudflare’s signed 26.04 (resolute) repository for the client and its updates.')
            print('Ubuntu package sources stay on 26.10. Decline to leave the server unchanged.')
            return 'resolute' if confirm('Use this compatibility option?') else None
    raise ValueError(f'WARP setup unavailable on {distro} {version} ({code}, {arch}). '
                     'Use Ubuntu 22.04, 24.04 or 26.04 LTS on AMD64 or ARM64.')


def _install(code=None):
    if code is None:
        code = _suite()
    if code not in ('jammy', 'noble', 'resolute'):
        raise ValueError('Unknown Cloudflare package suite.')
    apt = ['apt-get','-o','DPkg::Lock::Timeout=120','-o','Acquire::Retries=3']
    install = [*apt,'install','--no-install-recommends','--no-remove','-y']
    source = f'deb [signed-by={KEY}] {URL} {code} main\n'.encode()
    if REPO.is_symlink() or (REPO.exists() and REPO.read_bytes()!=source):
        raise ValueError('Existing Cloudflare APT configuration found. Install the client separately.')
    if not shutil.which('gpg'):
        subprocess.run([*apt,'update'],check=True)
        subprocess.run([*install,'gpg'],check=True)
    key = subprocess.check_output(['/usr/bin/curl','-qfsSL','--max-redirs','3','--proto','=https','--max-time','30',
                                   '--retry','2',URL+'pubkey.gpg'], timeout=100)
    binary = subprocess.check_output(['gpg','--batch','--dearmor'],input=key,timeout=15)
    if not binary or KEY.is_symlink() or (KEY.exists() and KEY.read_bytes()!=binary):
        raise ValueError('Check the Cloudflare package signing key. No existing key was replaced.')
    if not KEY.exists():
        _create(KEY,binary,0o644)
    if not REPO.exists():
        _create(REPO,source,0o644)
    subprocess.run([*apt,'update'],check=True)
    subprocess.run([*install,'cloudflare-mesh'],check=True)


def _profile(team, client_id, secret):
    if not re.fullmatch('[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?',team):
        raise ValueError('Enter only the Cloudflare Zero Trust team name.')
    for value in (client_id,secret):
        if not 1<=len(value)<=1024 or not all(33<=ord(c)<=126 for c in value):
            raise ValueError('Enter the Client ID and Client Secret of the enrollment service token.')
    return f'''<dict>
<key>organization</key><string>{team}</string>
<key>service_mode</key><string>proxy</string>
<key>proxy_port</key><integer>{warp.PORT}</integer>
<key>warp_tunnel_protocol</key><string>masque</string>
<key>auto_connect</key><integer>1</integer>
<key>onboarding</key><false/>
<key>auth_client_id</key><string>{escape(client_id)}</string>
<key>auth_client_secret</key><string>{escape(secret)}</string>
</dict>
'''.encode()


def _save(data):
    ROOT.mkdir(mode=0o700,exist_ok=True)
    info=ROOT.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid!=0 or info.st_mode & 0o022:
        raise ValueError('Cloudflare state directory must be owned and writable only by root.')
    _create(ROOT/'mdm.xml',data,0o600)


def check():
    print('Comparing HTTPS exits through Cloudflare trace…')
    result=warp.compare()
    for label, key in [('Host','direct'),('Local proxy','warp')]:
        row=result[key]
        if row['ok']:
            marker='WARP on' if row['warp'] else 'WARP off'
            print(f"{label}  {row['ip']}  {row['country']}  {row['ms']} ms  {marker}")
        else:
            print(label,' unavailable')
    proxy=result['warp']
    if not proxy['ok'] or not proxy['warp']:
        raise ValueError('WARP unverified. Run sudo nodal warp health to check for stream limits and tunnel errors. '
                         'Verify Local proxy mode, outbound UDP and enrollment before applying WARP rules.')
    direct=result['direct']
    if not direct['ok'] or direct['warp'] or direct['ip']==proxy['ip']:
        raise ValueError('The host exit is unavailable or already proxied. Check host routing before applying rules.')
    print('WARP verified. In Routing → Outbounds choose Add WARP, then review and apply your draft.')


def _private(prompt):
    with warnings.catch_warnings():
        warnings.simplefilter('error',getpass.GetPassWarning)
        try:
            return getpass.getpass(prompt).strip()
        except getpass.GetPassWarning:
            raise ValueError('Could not hide input. Use an interactive SSH terminal.') from None


def _client(*args, accept=False, timeout=35):
    # Never return the vendor's stderr, command line or account dump to a caller's log.
    cmd=['/usr/bin/warp-cli','--no-ansi','--no-paginate']
    step = {('registration','new'):'device registration', ('registration','show'):'account lookup',
            ('registration','license'):'WARP+ activation', ('mode','proxy'):'local proxy mode',
            ('proxy','port'):'proxy port', ('tunnel','protocol'):'tunnel protocol',
            ('settings',):'settings lookup', ('connect',):'proxy connection',
            ('status',):'status lookup'}.get(args[:2], 'client request')
    if accept:
        cmd.append('--accept-tos')
    try:
        result=subprocess.run([*cmd,*args],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL,timeout=timeout,env={'PATH':'/usr/bin:/bin','LC_ALL':'C','HOME':'/root'})
    except (OSError,subprocess.SubprocessError):
        raise ValueError(f'Cloudflare {step} timed out or is unavailable. Check warp-svc and try again.') from None
    if result.returncode:
        if args[:2]==('registration','license'):
            raise ValueError('Cloudflare rejected the WARP+ activation. Check your key and device limit, then rerun setup.')
        raise ValueError(f'Cloudflare {step} failed (exit {result.returncode}). '
                         'Run sudo warp-cli status in your terminal, then retry sudo nodal warp setup.')
    return result.stdout.decode('utf-8','replace')


def _account(client):
    # registration show can include the full license. Return only a known plan.
    result=client('registration','show')
    match=re.search(r'(?im)^\s*Account type:\s*(Free|Unlimited|WARP\+ Unlimited)\s*$',result)
    if not match:
        return None
    return 'free' if match[1].lower()=='free' else 'plus'


def _read_health(*args):
    """Use only local read-only tools. Unavailable observations must stay distinct from zero."""
    try:
        result = subprocess.run(list(args), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, timeout=4,
                                env={'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','LC_ALL':'C'})
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode:
        return None
    return result.stdout.decode('utf-8', 'replace').splitlines()


def health():
    """Summarize local observations without opening a stream or printing account or log data."""
    client = partial(_client, timeout=4)
    status = plan = 'unavailable'
    try:
        match = re.search(r'(?im)^Status update:[ \t]*(Connected|Disconnected|Connecting|Disconnecting|Paused)\b',
                          client('status'))
        status = match[1].capitalize() if match else 'unknown'
    except ValueError:
        pass
    try:
        plan = {'free':'WARP Free', 'plus':'WARP+ Unlimited'}.get(_account(client), 'unknown')
    except ValueError:
        pass
    print(f'WARP status  {status}    Plan  {plan}')

    # Filter in ss so neither the accepted ends of local connections nor unrelated sockets count.
    target = f'{warp.HOST}:{warp.PORT}'
    listeners = _read_health('ss', '-Hnlt4', 'src', target)
    sockets = _read_health('ss', '-Hnt4', 'state', 'established', 'dst', target)
    listening = 'unavailable' if listeners is None else 'yes' if listeners else 'no'
    active = 'unavailable' if sockets is None else len(sockets)
    print(f'Listening on {target}  {listening}')
    print(f'Established TCP connections to {target} (all processes)  {active}')

    lines = _read_health('journalctl', '-u', 'warp-svc.service', '--since', '10 minutes ago',
                         '-n', '2000', '--no-pager', '--quiet', '-o', 'cat')
    print('warp-svc in the last 10 minutes (up to 2,000 recent entries)')
    if lines is None:
        print('  Journal unavailable')
    else:
        # The same failure can also be mentioned in follow-up traces.
        fatal = 'Socks greeting failed and connection error is fatal error=Fatal(StreamLimitHit)'
        limits = sum(fatal in line for line in lines)
        timeouts = sum('connect to upstream timed out' in line.lower() for line in lines)
        disconnects = sum('Disconnected(InternalTunnelError)' in line for line in lines)
        print(f'  Fatal SOCKS greetings (StreamLimitHit)  {limits}')
        print(f'  Upstream connection timeouts  {timeouts}')
        print(f'  Tunnel disconnect messages (InternalTunnelError)  {disconnects}')
        if limits:
            print('WARP refused new streams. In Routing → Outbounds → Configure WARP, '
                  'lower both Regular stream limit and Adaptive maximum. Review and apply, then run sudo nodal warp check.')
        if timeouts or disconnects:
            print('Check outbound UDP and MASQUE connectivity from this host.')
    if listening == 'no' or status == 'Disconnected':
        print('Verify warp-svc is running and Local proxy mode uses port 40000.')


def _proxy_mode(settings):
    modes=re.findall(r'(?im)^[ \t]*(?:\([^\r\n)]*\)[ \t]*)?mode:[ \t]*([^\r\n]*)',settings)
    return len(modes)==1 and bool(re.fullmatch(r'(?:warp)?proxy\s+on\s+port\s+40000',modes[0].strip(),re.I))


def _activate_plus(client):
    key=_private('WARP+ license key (hidden): ')
    if not re.fullmatch('[A-Za-z0-9][A-Za-z0-9-]{7,255}',key):
        raise ValueError('Invalid license format. Use your WARP+ account key and rerun setup.')
    client('registration','license',key)
    if _account(client)!='plus':
        raise ValueError('Unlimited account status was not verified. Check your subscription and rerun setup.')
    print('Cloudflare confirmed WARP+ Unlimited.')


def _existing_mode():
    if not shutil.which('warp-cli') or not ROOT.is_dir() or ROOT.is_symlink() or os.path.lexists(ROOT/'mdm.xml'):
        return None
    settings=_client('settings')
    if _account(_client) not in ('free','plus'):
        return None
    if _proxy_mode(settings):
        return 'proxy'
    if (re.search(r'(?im)^\s*\(default\)\s+Mode:\s*Warp\s*$',settings)
            and re.search(r'(?im)^Status update:\s*Disconnected\s*$',_client('status'))):
        return 'resume'
    return None


def _consumer(plan,mode,suite):
    # --accept-tos applies to one process. Scope consent to the confirmed fresh setup.
    client = _client if mode else partial(_client,accept=True)
    if not mode:
        _install(suite)
        subprocess.run(['systemctl','enable','--now','warp-svc'],check=True)
        client('registration','new')
    elif mode=='resume':
        if _existing_mode()!='resume':
            raise ValueError('Cloudflare state changed. Rerun setup before changing proxy mode.')
        with socket.socket() as probe:
            try:
                probe.bind((warp.HOST,warp.PORT))
            except OSError:
                raise ValueError('Local port 40000 is unavailable. Cloudflare settings are unchanged.') from None
    if mode!='proxy':
        client('mode','proxy')
        client('proxy','port',str(warp.PORT))
        client('tunnel','protocol','set','MASQUE')
    if not _proxy_mode(client('settings')):
        raise ValueError('Local proxy mode on 40000 was not confirmed. Refusing to connect. Check warp-cli settings.')
    if plan=='plus':
        if _account(client)!='plus':
            _activate_plus(client)
        else:
            print('Cloudflare confirmed WARP+ Unlimited.')
        if not _proxy_mode(client('settings')):
            raise ValueError('Proxy mode changed after activation. Verify the local proxy before connecting.')
    client('connect')


def setup(confirm):
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise ValueError('Use an interactive SSH terminal for WARP setup.')
    existing=bool(shutil.which('warp-cli') or os.path.lexists(ROOT))
    mode = None
    if existing:
        mode = _existing_mode()
        if not mode:
            print('Existing Cloudflare installation or data found. Settings and credentials are unchanged.')
            print('Use Local proxy mode with MASQUE on 127.0.0.1:40000, then run sudo nodal warp check.')
            return
        if mode=='resume':
            print('Disconnected consumer registration found in default WARP mode.')
            print('Resume setup using the same registration and switch to Local proxy on 127.0.0.1:40000.')
        else:
            print('Existing consumer proxy detected. Keep its registration and reconnect or activate WARP+.')
    print('1  WARP Free' if not existing else '1  Reconnect with current plan')
    print('2  WARP+ Unlimited')
    if not existing:
        print('3  Zero Trust (service token)')
    choice=input('Select a plan (Enter to cancel): ').strip()
    if not choice or choice=='0':
        return
    plan={'1':'free','2':'plus','3':'team'}.get(choice)
    if not plan or (existing and plan=='team'):
        raise ValueError('Choose a listed option.')
    suite = None
    if not existing:
        suite = _suite(confirm)
        if not suite:
            return
        print('This installs the signed Cloudflare client in Local proxy mode on 127.0.0.1:40000.')
        print('Cloudflare is managed separately and survives Nodal uninstall and purge. No Nodal route changes.')
    if plan=='team':
        print('Requires a Cloudflare Zero Trust team and a Service Auth enrollment policy for one service token.')
        print('The enrollment token stays in /var/lib/cloudflare-warp/mdm.xml (root only).')
        if not confirm('Install and enroll the Cloudflare One Client on this server?'):
            return
        team=input('Zero Trust team name: ').strip().lower()
        data=_profile(team,_private('Service token Client ID: '),_private('Service token Client Secret: '))
        _install(suite)
        _save(data)
        subprocess.run(['systemctl','enable','warp-svc'],check=True)
        subprocess.run(['systemctl','restart','warp-svc'],check=True)
    else:
        if plan=='plus':
            print('Use the key from the 1.1.1.1 app under Settings → Account. Keep it private.')
            print('Cloudflare CLI requires a key argument. Local process monitors may briefly see it.')
        if not existing:
            print('Review Cloudflare’s consumer terms at https://www.cloudflare.com/application/terms/')
            if not confirm('Accept the Cloudflare terms and register this server as a WARP device?'):
                return
        elif mode=='resume':
            if not confirm('Switch this disconnected device to Local proxy with MASQUE and connect it?'):
                return
        elif not confirm('Continue with this consumer registration and connect the local proxy?'):
            return
        _consumer(plan,mode,suite)
    print('Waiting for local proxy enrollment…')
    for _ in range(30):
        try:
            with socket.create_connection((warp.HOST,warp.PORT),timeout=1):
                break
        except OSError:
            time.sleep(1)
    check()


def stats(watch=False):
    import control
    fields = ('active','effectiveLimit','limit','burstLimit','queued','peak','rejected',
              'rejectedLastMinute','retries','rescued','disconnects','recoveries')
    if watch:
        print('Live WARP streams · Ctrl+C to stop')
    try:
        while True:
            row = control.warp_stats()
            if row is None:
                print('WARP stream guard is inactive. Check Xray and the WARP outbound.')
                return
            if (not isinstance(row,dict)
                    or row.get('state') not in ('checking','ready','busy','recovering','offline')
                    or not all(type(row.get(key)) is int and row[key]>=0 for key in fields)):
                raise ValueError('Invalid local WARP statistics.')
            print(time.strftime('%H:%M:%S'), row['state'],
                  '{active}/{effectiveLimit} base={limit} max={burstLimit} queued={queued} peak={peak} '
                  'rejected={rejected} rejected_60s={rejectedLastMinute} retries={retries} '
                  'rescued={rescued} disconnects={disconnects} recoveries={recoveries}'.format_map(row),
                  flush=True)
            if not watch:
                return
            time.sleep(2)
    except KeyboardInterrupt:
        print()

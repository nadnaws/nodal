"""Host-only enrollment for a fresh Cloudflare One Local proxy installation."""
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


def _install():
    release = platform.freedesktop_os_release()
    code = release.get('VERSION_CODENAME')
    if release.get('ID') != 'ubuntu' or code not in ('jammy','noble'):
        raise ValueError('Use the official Cloudflare One Client installer on this OS.')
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
        raise ValueError('WARP unverified. Check warp-cli status, Local proxy mode, outbound UDP and enrollment.')
    direct=result['direct']
    if not direct['ok'] or direct['warp'] or direct['ip']==proxy['ip']:
        raise ValueError('The host exit is unavailable or already proxied. Check host routing before applying rules.')
    print('WARP verified. In Routing → Outbounds choose Add WARP, then review and apply your draft.')


def setup(confirm):
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise ValueError('Use an interactive SSH terminal for WARP setup.')
    if shutil.which('warp-cli') or ROOT.is_symlink() or ROOT.exists():
        print('Existing Cloudflare installation or data found. Settings and credentials are unchanged.')
        print('Use Local proxy mode with MASQUE on 127.0.0.1:40000, then run sudo nodal warp check.')
        return
    print('Requires a Cloudflare Zero Trust team and a Service Auth enrollment policy for one service token.')
    print('This installs Cloudflare’s signed headless package and starts warp-svc in Local proxy mode.')
    print('The enrollment token stays in /var/lib/cloudflare-warp/mdm.xml (root only).')
    print('Cloudflare is managed separately and survives Nodal uninstall and purge. No Nodal route changes.')
    if not confirm('Install and enroll the Cloudflare One Client on this server?'):
        return
    team=input('Zero Trust team name: ').strip().lower()
    with warnings.catch_warnings():
        warnings.simplefilter('error',getpass.GetPassWarning)
        try:
            data=_profile(team,getpass.getpass('Service token Client ID: ').strip(),
                          getpass.getpass('Service token Client Secret: ').strip())
        except getpass.GetPassWarning:
            raise ValueError('Could not hide input. Use an interactive SSH terminal.') from None
    _install()
    _save(data)
    subprocess.run(['systemctl','enable','warp-svc'],check=True)
    subprocess.run(['systemctl','restart','warp-svc'],check=True)
    print('Waiting for local proxy enrollment…')
    for _ in range(30):
        try:
            with socket.create_connection((warp.HOST,warp.PORT),timeout=1):
                break
        except OSError:
            time.sleep(1)
    check()

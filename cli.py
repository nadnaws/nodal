"""Root-only administration of a local Nodal installation."""
import argparse
import base64
import contextlib
import datetime
import fcntl
import grp
import hashlib
import http.client
import io
import ipaddress
import json
import os
from pathlib import Path
import pwd
import re
import secrets
import shutil
import socket
import stat
import ssl
import subprocess
import sys
import tempfile
import time

import control
import geo_updates
import hostmenu
import purge
import server
import terminal_ui
from access import (VERSION, DEFAULT_PANEL, PRIVATE, STATS, TLS_NAMES,
                    allowed_networks, domain_name, panel_path, port_number, tls_context)
from engine import Invalid, Store, verify_sni

APP = Path('/opt/nodal')
ETC = Path('/etc/nodal')
STATE = Path('/var/lib/nodal/state.json')
BACKUPS = Path('/var/backups/nodal')
LIVE = Path('/etc/letsencrypt/live')
UNIT = 'nodal.service'
UNIT_PATH = Path('/etc/systemd/system') / UNIT
COMMAND = Path('/usr/local/bin/nodal')
PROGRAM = ('access.py', 'routing.py', 'diagnostics.py', 'health.py', 'dashboard.py', 'quality.py',
           'warp.py', 'warp_setup.py', 'warp_guard.py', 'gateway.py', 'tunnel.py', 'sticky.py', 'compatibility.py', 'revisions.py', 'geo_updates.py', 'cli.py', 'purge.py',
           'hostmenu.py', 'terminal_ui.py', 'hotcore.py', 'telemetry.py', 'control.py', 'server.py',
           'engine.py', 'metrics.py',
           'qrcodegen.py', 'configure-tls.sh', 'prerequisites.sh', 'xray', 'LICENSE-Xray',
           'web/index.html', 'web/app.js', 'web/style.css')
DATABASES = {'geoip': 'ip', 'geosite': 'domain'}
GEO_FILES = tuple(f'{name}.dat' for name in DATABASES)
GEO_PUBLIC = (*GEO_FILES, geo_updates.STATUS_FILE.name)
MAX_ASSET = 256 * 1024 * 1024
CONFIG = 'nodal.conf'
DEFAULTS = dict(DOMAIN='', SUB_PORT='0', PUBLIC='0', PANEL_DOMAIN='', PANEL_PORT='0',
                PANEL_ALLOW='', PANEL_PATH='', PANEL_ACME='0', CLIENT_ACME='0', CLIENT_FROM_PANEL='0')
FOLDERS = {'panel': 'panel-tls', 'clients': 'tls'}
ACME = {'panel': 'PANEL_ACME', 'clients': 'CLIENT_ACME'}
DOMAINS = {'panel': 'PANEL_DOMAIN', 'clients': 'DOMAIN'}
REQUIRED = (CONFIG, 'pin', 'state.json')
FILES = REQUIRED + tuple(f'{folder}/{name}' for folder in FOLDERS.values() for name in TLS_NAMES)
FAILURES = (OSError, ValueError, Invalid, subprocess.SubprocessError,
            http.client.HTTPException, RecursionError)
MAX_STATE = 64 * 1024 * 1024


def check(ok, message):
    if not ok:
        raise ValueError(message)


def read_file(path, limit=1024*1024, *, private=False, follow=False):
    flags = os.O_RDONLY | os.O_NONBLOCK | (0 if follow else os.O_NOFOLLOW)
    with os.fdopen(os.open(path, flags), 'rb') as stream:
        info = os.fstat(stream.fileno())
        check(stat.S_ISREG(info.st_mode), f'Expected a regular file at {path}.')
        if private:
            check(info.st_uid == os.geteuid() and not info.st_mode & 0o077,
                  f'Secure {path} with root ownership and mode 0600.')
        data = stream.read(limit + 1)
        check(len(data) <= limit, f'File too large at {path}.')
        return data


def parse_config(raw):
    settings = DEFAULTS.copy()
    seen = set()
    for line in raw.decode('ascii').splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        name, sep, value = line.partition('=')
        key = name.removeprefix('NODAL_')
        check(sep and name.startswith('NODAL_') and key in settings and key not in seen,
              'Unknown or duplicate setting in nodal.conf.')
        seen.add(key)
        settings[key] = value
    return settings


def config_bytes(settings):
    return ''.join(f'NODAL_{key}={settings[key]}\n' for key in DEFAULTS).encode('ascii')


def linked(settings):
    check(settings['CLIENT_FROM_PANEL'] in ('0', '1'), 'Invalid client TLS source.')
    if settings['CLIENT_FROM_PANEL'] == '0':
        return False
    check(settings['PANEL_PORT'] != '0' and settings['DOMAIN']
          and settings['DOMAIN'] == settings['PANEL_DOMAIN'] and settings['CLIENT_ACME'] == '0',
          'Client TLS follows the panel. Before disabling it or changing its domain, '
          'use sudo nodal option 19 → 2 and choose import or certbot for independent client TLS.')
    return True


def validate(settings, state):
    for name in ('PUBLIC', 'PANEL_ACME', 'CLIENT_ACME'):
        check(settings[name] in ('0', '1'), 'Invalid listener flag.')
    panel_path(settings['PANEL_PATH'])
    sub = port_number(settings['SUB_PORT'], optional=True)
    panel = port_number(settings['PANEL_PORT'], optional=True)
    check(not panel or panel != sub, 'The panel and subscription ports must differ.')
    if panel:
        settings['PANEL_DOMAIN'] = domain_name(settings['PANEL_DOMAIN'])
        ranges = allowed_networks(settings['PANEL_ALLOW'])
        settings['PANEL_ALLOW'] = 'any' if ranges[0].prefixlen == 0 else ','.join(
            str(n.network_address) if n.prefixlen == 32 else str(n) for n in ranges)
    else:
        check(not settings['PANEL_DOMAIN'] and not settings['PANEL_ALLOW']
              and settings['PANEL_ACME'] == '0', 'Panel settings require an HTTPS port.')
    if settings['DOMAIN']:
        settings['DOMAIN'] = domain_name(settings['DOMAIN'])
    else:
        check(not sub and settings['PUBLIC'] == settings['CLIENT_ACME'] == '0',
              'Configure the client domain first.')
    settings.update(SUB_PORT=str(sub), PANEL_PORT=str(panel))
    linked(settings)
    Store.validate_state(json.loads(state), domain=settings['DOMAIN'], tls=ETC / 'tls',
                         sub_port=sub, panel_port=panel, public=settings['PUBLIC'] == '1')
    return settings


def current():
    return parse_config(read_file(ETC / CONFIG))


def location(key):
    if key in GEO_PUBLIC:
        return APP / key
    return STATE if key == 'state.json' else ETC / key


def snapshot(keys):
    result = {}
    for key in keys:
        try:
            limit = MAX_ASSET if key in GEO_FILES else MAX_STATE if key == 'state.json' else 1024*1024
            result[key] = read_file(location(key), limit)
        except FileNotFoundError:
            result[key] = None
    return result


def replace_file(key, data):
    path = location(key)
    if data is None:
        path.unlink(missing_ok=True)
        return
    cert = '/' in key
    uid = pwd.getpwnam('nodal').pw_uid if key == 'state.json' else 0
    gid = grp.getgrnam('nodal').gr_gid if cert or uid else 0
    fd, name = tempfile.mkstemp(dir=path.parent, prefix='.nodal-')
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fchown(fd, uid, gid)
            os.fchmod(fd, 0o644 if key in GEO_PUBLIC else 0o640 if cert else 0o600)
            os.fsync(fd)
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


@contextlib.contextmanager
def exclusive():
    fd = os.open(ETC, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError('Another Nodal command is in progress. Try again shortly.') from None
        yield
    finally:
        os.close(fd)


def system(*args, query=False):
    result = subprocess.run(['systemctl', *args, UNIT], timeout=45, check=not query,
                            capture_output=query, text=True)
    return result.stdout.strip() if query else None


def child_pid():
    main = system('show', '--property=MainPID', '--value', query=True)
    if not main.isdigit() or main == '0':
        return None
    for children in Path('/proc', main, 'task').glob('*/children'):
        try:
            for pid in children.read_text().split():
                argv = Path('/proc', pid, 'cmdline').read_bytes().split(b'\0')
                if argv[:3] == [os.fsencode(APP / 'xray'), b'run', b'-c']:
                    return pid
        except FileNotFoundError:
            continue
    return None


def paused():
    return json.loads(read_file(STATE, MAX_STATE)).get('paused') is True


def health(previous_pid=None):
    check(system('is-active', query=True) == 'active', 'Nodal is not active.')
    with contextlib.closing(http.client.HTTPConnection('127.0.0.1', PRIVATE, timeout=2)) as conn:
        conn.request('GET', '/')
        response = conn.getresponse()
        check(response.status == 200 and b'Nodal' in response.read(), 'Private console unavailable.')
        conn.request('GET', '/api/inbounds')
        check(conn.getresponse().status == 401, 'Private API authentication check failed.')
    if paused():
        check(previous_pid is None, 'Waiting for Xray to resume.')
        return
    if previous_pid is not None:
        check(child_pid() not in (None, previous_pid), 'Waiting for Xray to restart.')
    subprocess.run([str(APP / 'xray'), 'api', 'statsquery', '--server=unix:///run/nodal/xray.sock',
                    '-timeout', '1'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   timeout=3, check=True)


def ready(previous_pid=None):
    until = time.monotonic() + 15
    while True:
        try:
            health(previous_pid)
            return
        except FAILURES as exc:
            if time.monotonic() >= until:
                raise ValueError(f'Startup check failed. {exc} See sudo nodal logs.') from exc
            time.sleep(.4)


def apply(changes, *, restoring=False, restart=True):
    """Stop writers for a restore. Roll back every changed file if startup fails."""
    if changes.get('tls/fullchain.pem'):
        check_client_names(changes)
    state = system('is-active', query=True)
    active = state in ('active', 'activating', 'reloading')
    check(active or state in ('inactive', 'failed'), 'Unable to determine the Nodal service state.')
    restart = active and (restart or restoring)
    written = []
    try:
        if restoring and active:
            system('stop')
        before = snapshot(changes)
        if restoring and all(before[k] is not None for k in REQUIRED):
            print('Pre-restore backup', backup(files=before))
        for key, data in changes.items():
            replace_file(key, data)
            written.append(key)
        if restart:
            system('restart')
            ready()
    except BaseException as exc:
        try:
            if restart and written:
                system('stop')
            for key in reversed(written):
                replace_file(key, before[key])
            if restart and (written or restoring):
                system('restart')
                ready()
        except BaseException as failure:
            raise ValueError(f'Change failed ({exc}). Check rollback manually ({failure}).') from failure
        raise ValueError(f'Change rolled back. {exc}') from exc
    if not active:
        print('Settings saved. The service remains stopped.')


def certificate(role, domain, paths):
    pair = {f'{FOLDERS[role]}/{name}': read_file(path, follow=True)
            for name, path in zip(TLS_NAMES, paths)}
    return verify_pair(role, domain, pair)


def verify_pair(role, domain, files):
    # Verify the exact bytes to be installed, even when Certbot switches symlinks.
    folder = FOLDERS[role]
    pair = {f'{folder}/{name}': files.get(f'{folder}/{name}') for name in TLS_NAMES}
    check(all(pair.values()), f'Missing TLS files for {role}.')
    with tempfile.TemporaryDirectory() as tmp:
        for key, data in pair.items():
            (Path(tmp) / Path(key).name).write_bytes(data)
        chain = str(Path(tmp) / TLS_NAMES[0])
        try:
            tls_context(tmp)
        except OSError as exc:
            raise ValueError('Use PEM certificates and a matching, unencrypted PEM key.') from exc
        result = subprocess.run(['openssl', 'verify', '-purpose', 'sslserver',
                                 '-verify_hostname', domain, '-untrusted', chain, chain],
                                capture_output=True, timeout=8)
        check(result.returncode == 0,
              f'Check the system trust chain, certificate dates and DNS name for {domain}.')
    return pair


def client_copy(panel):
    return {f'tls/{name}': panel[f'panel-tls/{name}'] for name in TLS_NAMES}


def tls_updates(settings, role, paths):
    files = certificate(role, settings[DOMAINS[role]], paths)
    if role == 'panel' and linked(settings):
        files.update(client_copy(files))
    return files


def check_client_names(changes):
    """Test all extra SNI names against the new chain, even if the service is stopped."""
    raw = changes.get('state.json') or read_file(STATE, MAX_STATE)
    settings = parse_config(changes[CONFIG]) if CONFIG in changes else current()
    validate(settings, raw)
    names = {row.get('sni') for row in json.loads(raw)['items']} - {None, '', settings['DOMAIN']}
    if names:
        with tempfile.TemporaryDirectory() as tmp:
            chain = Path(tmp) / 'fullchain.pem'
            chain.write_bytes(changes['tls/fullchain.pem'])
            for name in sorted(names):
                verify_sni(chain, domain_name(name))


def backup(path=None, *, files=None):
    if files is None:
        files = snapshot(FILES)
    check(all(files.get(k) for k in REQUIRED), 'Missing configuration, PIN or state.')
    if path is None:
        BACKUPS.mkdir(mode=0o700, parents=True, exist_ok=True)
        info = BACKUPS.lstat()
        check(stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid()
              and not info.st_mode & 0o077, 'Secure the backup directory with mode 0700.')
        now = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        path = BACKUPS / f'nodal-{now}-{secrets.token_hex(4)}.json'
    path = Path(path).absolute()
    payload = {key: base64.b64encode(data).decode('ascii')
               for key, data in files.items() if data is not None}
    raw = json.dumps(payload, sort_keys=True).encode()
    body = json.dumps(dict(format='nodal-1', sha256=hashlib.sha256(raw).hexdigest(),
                           files=payload), indent=2).encode() + b'\n'
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(body)
            stream.flush()
            os.fsync(fd)
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return path


def restore(path):
    doc = json.loads(read_file(path, MAX_STATE * 2, private=True))
    check(isinstance(doc, dict) and doc.get('format') == 'nodal-1', 'Unsupported backup format.')
    payload = doc.get('files')
    check(isinstance(payload, dict) and set(REQUIRED) <= payload.keys() <= set(FILES)
          and all(isinstance(v, str) for v in payload.values()), 'Unexpected backup contents.')
    raw = json.dumps(payload, sort_keys=True).encode()
    check(hashlib.sha256(raw).hexdigest() == doc.get('sha256'), 'Backup checksum mismatch.')
    files = {k: base64.b64decode(payload[k], validate=True) if k in payload else None for k in FILES}
    check(len(files['pin']) == 48, 'Invalid PIN verifier.')
    for key, data in files.items():
        check(not data or len(data) <= (MAX_STATE if key == 'state.json' else 1024*1024),
              'Oversized backup entry.')
    settings = validate(parse_config(files[CONFIG]), files['state.json'])
    files[CONFIG] = config_bytes(settings)
    if linked(settings):
        check(all(files[key] == value for key, value in client_copy(files).items()),
              'Linked panel and client TLS copies in this backup do not match.')
    for role, name in DOMAINS.items():
        if settings[name]:
            verify_pair(role, settings[name], files)
        else:
            for key in TLS_NAMES:
                files[f'{FOLDERS[role]}/{key}'] = None
    apply(files, restoring=True)


def lineage(role, domain):
    suffix = domain if len(domain) <= 200 else hashlib.sha256(domain.encode()).hexdigest()
    return LIVE / f'nodal-{role}-{suffix}'


def certbot(*args):
    check(shutil.which('certbot'), 'Install Certbot first with sudo apt install certbot.')
    subprocess.run(['certbot', *args, '--non-interactive'], check=True, timeout=300)


def managed(settings):
    linked(settings)
    for role, flag in ACME.items():
        if settings[flag] == '1':
            domain = domain_name(settings[DOMAINS[role]])
            yield role, domain, lineage(role, domain)


def deploy(directory):
    with exclusive():
        settings = current()
        for role, domain, expected in managed(settings):
            if str(expected) != directory:
                continue
            pair = tls_updates(settings, role, (expected / name for name in TLS_NAMES))
            if pair != snapshot(pair):
                apply(pair)
                target = 'panel and client' if role == 'panel' and linked(settings) else role
                print(f'Updated {target} TLS for {domain}.')


def use_panel(settings, sub_port, visibility):
    check(settings['PANEL_PORT'] != '0' and settings['PANEL_DOMAIN'],
          'Set up the HTTPS panel first with sudo nodal option 19 → 1.')
    settings.update(DOMAIN=settings['PANEL_DOMAIN'], CLIENT_FROM_PANEL='1', CLIENT_ACME='0',
                    SUB_PORT=str(sub_port), PUBLIC='1' if visibility == 'public' else '0')


def update_settings(args, baseline=None):
    settings = current()
    check(baseline is None or settings == baseline, 'Settings changed during setup. Run sudo nodal setup again.')
    command = args.command
    if command == 'clients-from-panel':
        use_panel(settings, args.sub_port, args.visibility)
    elif command in ('panel', 'clients', 'certbot'):
        role = args.role if command == 'certbot' else command
        settings[DOMAINS[role]] = domain_name(args.domain)
        settings[ACME[role]] = '1' if command == 'certbot' else '0'
        if role == 'panel':
            settings.update(PANEL_ALLOW=args.allow, PANEL_PORT=str(port_number(args.port)))
            if getattr(args, 'share_panel', False):
                use_panel(settings, args.sub_port, args.visibility)
            elif command == 'certbot' and settings['CLIENT_ACME'] == '1':
                check(settings['PANEL_DOMAIN'] != settings['DOMAIN'],
                      'Certbot already manages this client domain. Choose a separate panel domain.')
        else:
            check(command != 'certbot' or settings['DOMAIN'] != settings['PANEL_DOMAIN'],
                  'This domain already has a panel certificate. Use sudo nodal clients-from-panel '
                  'with your desired --sub-port and --visibility, or choose a different domain.')
            settings.update(CLIENT_FROM_PANEL='0', SUB_PORT=str(args.sub_port),
                            PUBLIC='1' if args.visibility == 'public' else '0')
    elif command == 'panel-off':
        settings.update(PANEL_DOMAIN='', PANEL_ALLOW='', PANEL_PATH='', PANEL_PORT='0', PANEL_ACME='0')
    elif command == 'base-path':
        check(settings['PANEL_PORT'] != '0', 'Set up panel HTTPS first with sudo nodal setup.')
        settings['PANEL_PATH'] = '' if args.slug == '/' else args.slug
    elif command in ('port', 'allow'):
        check(settings['PANEL_PORT'] != '0', 'Configure panel HTTPS with sudo nodal setup first.')
        if command == 'port':
            settings['PANEL_PORT'] = str(port_number(args.port))
        else:
            settings['PANEL_ALLOW'] = args.allow
    elif command == 'visibility':
        settings['PUBLIC'] = '1' if args.visibility == 'public' else '0'
    elif command == 'subscriptions':
        settings['SUB_PORT'] = str(args.sub_port)
    return validate(settings, read_file(STATE, MAX_STATE))


def contact_email(value):
    message = 'Enter a contact email address, for example admin@example.org.'
    check(len(value) <= 254 and re.fullmatch(r'[^@\s-][^@\s]*@[^@\s]+', value), message)
    try:
        domain_name(value.split('@')[1])
    except ValueError:
        raise ValueError(message) from None
    return value


def configure(args, baseline=None):
    if args.command == 'certbot':
        # A successful certonly or renew may invoke our deploy hook synchronously.
        # Keep the administration lock free while Certbot runs.
        domain = update_settings(args, baseline)[DOMAINS[args.role]]
        contact_email(args.email)
        directory = lineage(args.role, domain)
        dns = getattr(args, 'cloudflare', False)
        options = cloudflare_options(domain) if dns else ['--standalone']
        print('Requesting a certificate using', 'Cloudflare DNS.' if dns else 'TCP port 80.')
        certbot('certonly', *options, '--agree-tos', '--email', args.email,
                '--cert-name', directory.name, '-d', domain, '--keep-until-expiring',
                '--deploy-hook', '/usr/local/bin/nodal deploy')
    with exclusive():
        settings = update_settings(args, baseline)
        changes = {CONFIG: config_bytes(settings)}
        if args.command == 'certbot':
            changes.update(tls_updates(settings, args.role, (directory / name for name in TLS_NAMES)))
        elif args.command in FOLDERS:
            changes.update(tls_updates(settings, args.command, [args.fullchain, args.key]))
        elif args.command == 'clients-from-panel':
            panel = snapshot(f'panel-tls/{name}' for name in TLS_NAMES)
            changes.update(client_copy(verify_pair('panel', settings['PANEL_DOMAIN'], panel)))
        elif args.command == 'panel-off':
            changes.update({f'panel-tls/{name}': None for name in TLS_NAMES})
        apply(changes)
        if baseline is None:
            describe(settings)
        if args.command == 'certbot':
            print('Certbot will deploy renewals automatically.')
            print('Keep the DNS token available.' if dns else 'Keep TCP 80 available for renewal.')
        return settings


def access_label(settings):
    return 'Any IPv4 address' if settings['PANEL_ALLOW'] == 'any' else settings['PANEL_ALLOW']


def describe(settings):
    print(f'Private console   http://127.0.0.1:{PRIVATE}/  (SSH forwarding)')
    if settings['PANEL_PORT'] != '0':
        print(f"HTTPS panel       https://{settings['PANEL_DOMAIN']}:{settings['PANEL_PORT']}{panel_path(settings['PANEL_PATH'])}")
        print('Allowed peers    ', access_label(settings), '(PIN required)')
        if settings['PANEL_ALLOW'] == 'any':
            print('Public login     ', 'Anyone who can reach this port can attempt the PIN.')
            print('Firewall         ', 'Check provider rules and host rules. Nodal menu 22 manages active UFW.')
        print('Panel TLS        ', 'Certbot' if settings['PANEL_ACME'] == '1' else 'manual import')
    else:
        print('HTTPS panel       off')
    if settings['DOMAIN']:
        scope = 'public IPv4' if settings['PUBLIC'] == '1' else 'loopback only'
        print(f"Clients           {settings['DOMAIN']}  ({scope})")
        if linked(settings):
            print('Client TLS        uses the panel certificate and follows its renewals')
        else:
            print('Client TLS       ', 'Certbot' if settings['CLIENT_ACME'] == '1' else 'manual import')
        print('Subscription port', settings['SUB_PORT'] if settings['SUB_PORT'] != '0' else 'off')
    else:
        print('Client TLS        off. Run sudo nodal setup to enable clients.')
        if settings['PANEL_PORT'] != '0':
            print('                  To reuse panel TLS locally, run sudo nodal clients-from-panel.')


def certificates(settings):
    panel = None
    for role in FOLDERS:
        domain = settings[DOMAINS[role]]
        if not domain:
            print(f'{role.capitalize()} TLS is off.')
            continue
        domain = domain_name(domain)
        folder = ETC / FOLDERS[role]
        pair = certificate(role, domain, (folder / name for name in TLS_NAMES))
        source = 'Certbot' if settings[ACME[role]] == '1' else 'manual import'
        if role == 'panel':
            panel = pair
        elif linked(settings):
            check(panel and pair == client_copy(panel),
                  'Client TLS differs from the panel. Choose option 19 → 2 to reapply panel TLS.')
            source = 'linked to panel'
        end = subprocess.run(['openssl', 'x509', '-in', str(folder / TLS_NAMES[0]),
                              '-noout', '-enddate'], check=True, capture_output=True,
                             text=True, timeout=8).stdout.strip().partition('=')[2]
        print(f'{role.capitalize()} TLS   {domain}   {source}   Valid until {end}')


def status():
    print('Nodal', VERSION)
    print('Service          ', system('is-active', query=True))
    print('Autostart        ', system('is-enabled', query=True))
    if STATE.is_file() and paused():
        print('Xray              paused by administrator')
    else:
        print('Xray PID         ', child_pid() or 'stopped')
    describe(current())


def doctor():
    status()
    settings = validate(current(), read_file(STATE, MAX_STATE))
    check(len(read_file(ETC / 'pin', private=True)) == 48, 'Invalid PIN verifier.')
    certificates(settings)
    health()
    print('State, credentials, private console and PIN gate passed.')
    print('Xray paused. Statistics skipped.' if paused() else 'Xray statistics passed.')
    print('Check external DNS, firewall and access from an allowed address separately.')


def _panel_ip(host):
    # Resolve once through the host's resolver. Pin the connection to a checked IP.
    result = subprocess.run(['getent', 'ahosts', host + '.'], capture_output=True, timeout=3)
    addresses = [ipaddress.ip_address(row.split()[0].decode('ascii'))
                 for row in result.stdout.splitlines() if row.strip()]
    check(not result.returncode and addresses, 'Panel DNS lookup failed.')
    for ip in addresses:
        public = ip.is_global and not ip.is_multicast and not ip.is_reserved
        if ip.version == 6:
            public = (public and ip in ipaddress.ip_network('2000::/3') and not ip.scope_id
                      and not ip.ipv4_mapped and not ip.sixtofour and not ip.teredo
                      and ip not in ipaddress.ip_network('3fff::/20'))
        else:
            public = public and not str(ip).startswith(('192.0.0.', '192.88.99.'))
        check(public, 'Panel DNS includes a non-public or special address. No request sent.')
    return addresses[0]


def _panel_headers(host, port, ip):
    # Direct TLS avoids proxy environment variables, cookies and redirects.
    context = ssl.create_default_context()
    deadline = time.monotonic() + 6

    def remaining():
        seconds = deadline - time.monotonic()
        if seconds <= 0:
            raise TimeoutError
        return seconds

    with socket.socket(socket.AF_INET if ip.version == 4 else socket.AF_INET6) as raw:
        raw.settimeout(remaining())
        raw.connect((str(ip), port))
        raw.settimeout(remaining())
        with context.wrap_socket(raw, server_hostname=host) as conn:
            conn.settimeout(remaining())
            conn.sendall(f'GET / HTTP/1.1\r\nHost: {host}:{port}\r\nConnection: close\r\n\r\n'.encode('ascii'))
            data = bytearray()
            while b'\r\n\r\n' not in data:
                conn.settimeout(remaining())
                chunk = conn.recv(4096)
                check(chunk and len(data) + len(chunk) <= 32768, 'Incomplete or oversized HTTPS headers.')
                data.extend(chunk)
    status, _, headers = bytes(data).partition(b'\r\n')
    match = re.match(rb'HTTP/1\.[01] ([1-5][0-9]{2})(?: |$)', status)
    check(match, 'Invalid HTTPS status line.')
    return int(match[1]), http.client.parse_headers(io.BytesIO(headers))


def cloudflare_check():
    settings = current()
    print('Certbot Cloudflare DNS-01 verifies domain ownership. It does not enable proxying.')
    if settings['PANEL_PORT'] == '0' or not settings['PANEL_DOMAIN']:
        print('HTTPS panel is off or has no domain. No request sent.')
        return
    host = domain_name(settings['PANEL_DOMAIN'])
    port = port_number(settings['PANEL_PORT'])
    print(f'Checking {host} on HTTPS port {port}.')
    if port not in (443, 2053, 2083, 2087, 2096, 8443):
        print('For orange-cloud proxying, Cloudflare supports HTTPS ports 443, 2053, 2083, '
              '2087, 2096 and 8443. This restriction does not apply to DNS-only records.')
    try:
        ip = _panel_ip(host)
    except (OSError, subprocess.SubprocessError, UnicodeError):
        raise ValueError('Panel DNS lookup failed or timed out.') from None
    print('Panel DNS returned public addresses.')
    try:
        status, headers = _panel_headers(host, port, ip)
    except ssl.SSLCertVerificationError:
        raise ValueError('Panel TLS certificate or hostname verification failed.') from None
    except (OSError, http.client.HTTPException):
        raise ValueError('Panel HTTPS request failed. Check TLS, the port and source IP restrictions.') from None
    print(f'TLS verified. GET / returned HTTP {status}.')
    ray = headers.get('cf-ray', '')
    challenge = headers.get('cf-mitigated', '').strip().lower() == 'challenge'
    if re.fullmatch(r'[0-9a-fA-F]{16,32}(?:-[A-Z]{3})?', ray):
        print('Cloudflare Ray ID', ray)
    elif not challenge:
        print('No Cloudflare indicator detected. This can be normal for DNS-only records.')
    if challenge:
        print('Cloudflare reported a challenge. Review the event in your Cloudflare dashboard.')


def guide():
    print(f"""
Nodal {VERSION} · Host administration

  Run sudo nodal setup for HTTPS, client TLS and your first VLESS client.
  Enter a domain for automatic setup, import for PEM files or advanced
  for separate panel and client identities. Press Enter to keep SSH access.

  Connect privately from your own computer and leave the SSH tunnel open.
    ssh -N -L 127.0.0.1:{PRIVATE}:127.0.0.1:{PRIVATE} user@server
    http://127.0.0.1:{PRIVATE}/

  Set up HTTPS for administrators with a DNS name, certificate and your
  source IPv4 address or any to accept all IPv4 addresses. A PIN is
  required on both consoles. Nodal leaves the host firewall unchanged.
    sudo nodal panel --help
    sudo nodal cloudflare-check
    sudo nodal warp setup
    sudo nodal warp check
    sudo nodal warp health
    sudo nodal warp stats --watch
    sudo nodal tunnel setup
    sudo nodal tunnel status
    sudo nodal certbot panel --help
    sudo nodal allow any
    sudo nodal panel-off

  Option 19 → 2 can reuse panel TLS or set up a separate client domain.
  When linked, client TLS follows panel renewals. Set the subscription
  port to 0 to disable the feed. Public binds to all IPv4 interfaces.
    sudo nodal clients-from-panel --help
    sudo nodal clients --help
    sudo nodal certbot clients --help

  Application       {APP}
  Settings          {ETC / CONFIG}
  Panel TLS         {ETC / 'panel-tls'}
  Client TLS        {ETC / 'tls'}
  Client state      {STATE}
  Backups           {BACKUPS}

  Backups contain private keys, credentials and the PIN verifier.
  Keep them in protected storage. Restore only trusted, root-owned files.
    sudo nodal backup
    sudo nodal restore /path/to/backup.json --yes
    sudo nodal --help
""")


def list_backups():
    paths = sorted(BACKUPS.glob('nodal-*.json'), reverse=True)
    if not paths:
        print(f'No Nodal backups found in {BACKUPS}.')
    for path in paths:
        info = path.lstat()
        if stat.S_ISREG(info.st_mode):
            print(f'{info.st_size:>12} bytes  {path}')


def checked_input(args):
    check(re.fullmatch(r'[a-fA-F0-9]{64}', args.sha256), 'Supply the published 64-digit SHA-256.')
    data = read_file(args.path, MAX_ASSET)
    check(data and hashlib.sha256(data).hexdigest() == args.sha256.lower(),
          'SHA-256 mismatch. The supplied file was not used.')
    return data


def update(args):
    check(args.yes, 'Updating runs the supplied installer as root. Verify its source and pass --yes.')
    data = checked_input(args)
    check(data.startswith(b'#!/usr/bin/env bash\n# Nodal Standalone ') and b'NODAL_PACKAGE\n' in data,
          'Use a Nodal standalone installer from a trusted release.')
    # The operator-supplied digest authenticates the exact bytes we stage.
    # Never reopen a path that another process could have exchanged.
    with tempfile.TemporaryDirectory(dir=APP) as folder:
        script = Path(folder) / 'nodal-install.sh'
        script.write_bytes(data)
        cmd = ['/bin/bash', str(script)]
        env = dict(PATH='/usr/sbin:/usr/bin:/sbin:/bin', HOME='/root', LANG='C.UTF-8',
                   NODAL_SKIP_SETUP='1')
        subprocess.run(cmd + ['--verify-only'], check=True, env=env, timeout=120)
        print('Pre-update backup', backup(), flush=True)
        subprocess.run(cmd, check=True, env=env, timeout=600)
        ready()
    print('Update complete. Start sudo nodal again to use the new version.')


def uninstall(args):
    check(args.yes, 'This removes the Nodal application and unit. Pass --yes to confirm.')
    check(not APP.is_symlink() and not (APP / 'web').is_symlink()
          and not (APP / '.standalone').is_symlink() and (APP / '.standalone').is_file(),
          'Check the standalone installation directory.')
    check(b'/opt/nodal/server.py' in read_file(UNIT_PATH)
          and b'/opt/nodal/cli.py' in read_file(COMMAND),
          'The service or command does not match this installation.')
    geo_units = purge.geo_units(UNIT_PATH.parent)
    active = system('is-active', query=True) in ('active', 'activating', 'reloading')
    system('stop')
    try:
        print('Pre-uninstall backup', backup(), flush=True)
        for unit in geo_units:
            purge.stop_unit(unit)
        if UNIT_PATH.parent.joinpath('nodal-tunnel.service').exists():
            import tunnel
            tunnel.remove()
        system('disable')
    except BaseException:
        if active:
            system('start')
        raise
    # Keep the marker so the installer recognizes the existing service account
    # and state. Never remove whole directories or unrelated local files.
    for path in [*(APP / key for key in PROGRAM), COMMAND, *geo_units, UNIT_PATH]:
        path.unlink(missing_ok=True)
    subprocess.run(['systemctl', 'daemon-reload'], check=True, timeout=45)
    print('Nodal removed. Settings, client data, service account and databases were retained.')
    print('Run a trusted Nodal installer to reinstall. Check any Certbot deployment hooks.')


def geo_probe(kind, data, selectors):
    # The first field in an Xray GeoIPList or GeoSiteList is a protobuf entry.
    # Extract its first code, then let the bundled engine parse the staged file.
    prefix = re.match(rb'\x0a[\x80-\xff]{0,4}[\x00-\x7f]\x0a([\x01-\x7f])', data)
    check(prefix, 'Expected an Xray .dat database.')
    code = data[prefix.end():prefix.end()+prefix[1][0]]
    check(re.fullmatch(rb'[A-Za-z0-9_.!-]+', code), 'Invalid database code.')
    rule = dict(type='field', outboundTag='deny')
    rule[DATABASES[kind]] = [f"{kind}:{code.decode('ascii')}", *selectors]
    cfg = dict(routing=dict(rules=[rule]), outbounds=[dict(protocol='blackhole', tag='deny')])
    with tempfile.TemporaryDirectory(dir=APP) as tmp:
        folder = Path(tmp)
        asset = folder / f'{kind}.dat'
        asset.write_bytes(data)
        asset.chmod(0o644)
        folder.chmod(0o755)
        probe = subprocess.run([str(APP / 'xray'), 'run', '-test', '-format', 'json', '-c', 'stdin:'],
                               input=json.dumps(cfg).encode(), capture_output=True, timeout=30,
                               user='nodal', group='nodal', extra_groups=[], cwd=tmp,
                               env={'XRAY_LOCATION_ASSET': tmp})
        check(probe.returncode == 0, 'Xray rejected the database or a configured route is missing.')


def geo_selectors(state, kind):
    return sorted({item for rule in state.get('routing', {}).get('rules', [])
                   for item in rule.get(DATABASES[kind], []) if item.startswith(kind + ':')})


def geo_update():
    # Verify both sources before touching either installed file. Read the route
    # selectors after the downloads so that slow networks do not stale the check.
    changes = {}
    for kind in DATABASES:
        name = f'{kind}.dat'
        data = geo_updates.fetch(kind, snapshot([name])[name])
        if data is not None:
            changes[name] = data
    restart = False
    if changes:
        state = json.loads(read_file(STATE, MAX_STATE))
        for name, data in changes.items():
            kind = name.removesuffix('.dat')
            selectors = geo_selectors(state, kind)
            geo_probe(kind, data, selectors)
            restart |= bool(selectors)
    record = json.dumps(dict(lastSuccess=time.time_ns() // 1_000_000)).encode() + b'\n'
    if changes:
        # Include the timestamp in the same rollback as the two databases.
        apply({**changes, geo_updates.STATUS_FILE.name: record}, restart=restart)
        print('Verified and updated', ', '.join(changes))
    else:
        replace_file(geo_updates.STATUS_FILE.name, record)
        print('Both databases match the latest verified releases.')


def geo(args):
    if args.action == 'status':
        info = geo_updates.status()
        print('Daily updates:', 'enabled' if info['enabled'] else 'disabled')
        stamp = info['lastSuccess']
        print('Last successful check:', datetime.datetime.fromtimestamp(
            stamp / 1000, datetime.timezone.utc).isoformat(timespec='seconds') if stamp else 'never')
        for name in GEO_FILES:
            path = APP / name
            if path.exists():
                data = read_file(path, MAX_ASSET)
                print(name, len(data), 'bytes', hashlib.sha256(data).hexdigest())
            else:
                print(name, 'not installed')
        return
    check(args.yes, 'Database changes can interrupt connections. Pass --yes to confirm.')
    if args.action in ('enable', 'disable'):
        subprocess.run(['systemctl', args.action, '--now', geo_updates.TIMER], check=True, timeout=45)
        if args.action == 'enable':
            print('Daily V2Fly updates enabled. Run sudo nodal geo update --yes to check now.')
        else:
            print('Daily updates disabled. Installed databases were retained.')
        return
    if args.action == 'update':
        geo_update()
        return
    key = f'{args.kind}.dat'
    state = json.loads(read_file(STATE, MAX_STATE))
    selectors = geo_selectors(state, args.kind)
    if args.action == 'install':
        data = checked_input(args)
        geo_probe(args.kind, data, selectors)
    else:
        check(not selectors, 'Remove rules that use this database first.')
        check((APP / key).is_file(), f'{key} is not installed.')
        data = None
    apply({key: data})
    print(key, 'installed.' if data else 'removed.')


def run(args):
    command = args.command
    if command == 'setup':
        p = parser()
        if args.any_ip and current()['PANEL_PORT'] != '0':
            # Existing panel: change access only, without prompting for other setup steps.
            run(p.parse_args(['allow', 'any']))
        else:
            setup(p, any_ip=args.any_ip)
    elif command == 'guide':
        guide()
    elif command == 'backups':
        list_backups()
    elif command == 'status':
        status()
    elif command == 'doctor':
        doctor()
    elif command == 'tunnel':
        import tunnel
        with exclusive():
            tunnel.manage(args.action,args.mbps,confirm)
    elif command == 'warp':
        import warp_setup
        if args.watch and args.action != 'stats':
            raise ValueError('Use sudo nodal warp stats --watch.')
        if args.maximum is not None and args.action != 'max':
            raise ValueError('Only warp max accepts a stream count.')
        if args.action == 'max':
            base = control.warp_max(args.maximum)
            print(f'WARP stream limits saved. base={base} max={args.maximum}')
            if args.maximum > 128:
                print('High limits can cause WARP to disconnect. Check sudo nodal warp health.')
        elif args.action == 'stats':
            warp_setup.stats(args.watch)
        elif args.action == 'setup':
            with exclusive():
                import warp
                settings=current()
                used={int(settings['PANEL_PORT']),int(settings['SUB_PORT'])}
                used.update(row['port'] for row in json.loads(read_file(STATE,MAX_STATE))['items'])
                check(warp.PORT not in used, 'Move the Nodal listener using port 40000 before enabling WARP.')
                if not shutil.which('warp-cli') and not warp_setup.ROOT.exists():
                    available(warp.PORT,False)
                warp_setup.setup(confirm)
        elif args.action == 'health':
            warp_setup.health()
        else:
            warp_setup.check()
    elif command == 'cloudflare-check':
        cloudflare_check()
    elif command == 'certs':
        certificates(current())
    elif command == 'logs':
        check(1 <= args.lines <= 10000, 'Choose 1 to 10000 log lines.')
        subprocess.run(['journalctl', '-u', UNIT, '--no-pager', '-n', str(args.lines)]
                       + (['--follow'] if args.follow else []), check=True)
    elif command == 'renew':
        entries = list(managed(current()))
        check(entries, 'No Certbot-managed Nodal certificates are configured.')
        for _, _, directory in entries:
            certbot('renew', '--cert-name', directory.name)
            # Reconcile even if a prior hook failed and the certificate is not due.
            deploy(str(directory))
    elif command == 'uninstall' and args.purge:
        purge.purge(args.yes)
    elif command == 'deploy':
        deploy(os.environ.get('RENEWED_LINEAGE', ''))
    elif command in ('panel', 'clients', 'clients-from-panel', 'panel-off', 'port', 'base-path', 'allow', 'certbot',
                     'visibility', 'subscriptions'):
        configure(args)
    else:
        with exclusive():
            if command == 'update':
                update(args)
            elif command == 'uninstall':
                uninstall(args)
            elif command == 'geo':
                geo(args)
            elif command in ('start', 'stop', 'restart', 'enable', 'disable'):
                system(command)
                if command in ('start', 'restart'):
                    ready()
                status()
            elif command == 'restart-xray':
                previous = child_pid() or '0'
                system('kill', '--kill-who=main', '--signal=SIGUSR1')
                ready(previous)
                print('Xray is ready. PID', child_pid())
            elif command == 'reset-pin':
                with tempfile.TemporaryDirectory(dir=ETC) as tmp:
                    pin = Path(tmp) / 'pin'
                    try:
                        server.set_pin(pin)
                    except SystemExit as exc:
                        raise ValueError(str(exc)) from exc
                    apply({'pin': read_file(pin, private=True)})
                    print('PIN updated. Sign in again.')
            elif command == 'backup':
                print(backup(args.path))
            elif command == 'restore':
                check(args.yes, 'Restore replaces state, keys, settings and PIN. Pass --yes to confirm.')
                restore(args.path)
                print('Backup restored.')


def parser():
    p = argparse.ArgumentParser(prog='nodal', description='Administer a local Nodal installation.')
    p.add_argument('--version', action='version', version=f'Nodal {VERSION}')
    commands = p.add_subparsers(dest='command', metavar='COMMAND')
    for name, help_text in (
        ('menu', 'Open the interactive menu (default)'),
        ('setup', 'Set up HTTPS, client TLS and an optional first VLESS client on a terminal'),
        ('guide', 'Show private access instructions, commands and installed paths'),
        ('backups', 'List automatic and default-location backups'),
        ('version', 'Show the installed Nodal version'),
        ('status', 'Show service state, listeners and autostart'),
        ('doctor', 'Check configuration, certificates and local service health'),
        ('cloudflare-check', 'Check DNS, TLS and Cloudflare response headers for the HTTPS panel'),
        ('start', 'Start Nodal'), ('stop', 'Stop Nodal'), ('restart', 'Restart Nodal'),
        ('enable', 'Enable autostart'), ('disable', 'Disable autostart'),
        ('restart-xray', 'Restart the managed Xray process'),
        ('reset-pin', 'Set a new six-digit PIN using a hidden prompt'),
        ('panel-off', 'Remove HTTPS panel access and its local key copies'),
        ('certs', 'Check certificate names, trust, keys and expiration'),
        ('renew', 'Renew due Nodal certificates through Certbot'),
        ('deploy', 'Apply a matching Certbot renewal hook')
    ):
        command = commands.add_parser(name, help=help_text)
        if name == 'menu':
            command.add_argument('--plain', action='store_true', help='Use the classic numbered prompts')
        if name == 'setup':
            command.add_argument('--any-ip', action='store_true',
                                 help='Allow any IPv4 source on the PIN-protected HTTPS panel')
    tun = commands.add_parser('tunnel',help='Manage the optional isolated WARP gateway')
    tun.add_argument('action',choices=('status','setup','start','stop','upload'),nargs='?',default='status')
    tun.add_argument('mbps',type=int,nargs='?',help='Upload cap in Mbps, 0 disables shaping')
    warp_cmd = commands.add_parser('warp', help='Set up WARP, compare exits or inspect proxy health')
    warp_cmd.add_argument('action', choices=('check','setup','health','stats','max'), nargs='?', default='check',
                          help='Compare exits, set up WARP, inspect health or show stream counters')
    warp_cmd.add_argument('maximum', type=int, nargs='?', help='Set the adaptive maximum with warp max NUMBER (up to 1000)')
    warp_cmd.add_argument('--watch', action='store_true', help='Refresh stats every two seconds')
    commands.add_parser('base-path', help='Change the HTTPS web base path or reset with /').add_argument('slug')
    logs = commands.add_parser('logs', help='Read the service journal')
    logs.add_argument('-n', '--lines', type=int, default=60)
    logs.add_argument('-f', '--follow', action='store_true')
    commands.add_parser('backup', help='Create a new root-only backup').add_argument('path', nargs='?')
    restore_cmd = commands.add_parser('restore', help='Restore a trusted root-only backup')
    restore_cmd.add_argument('path')
    restore_cmd.add_argument('--yes', action='store_true', help='Confirm replacement of all settings and data')
    upgrade = commands.add_parser('update', help='Install a trusted local Nodal release after a backup')
    remove = commands.add_parser('uninstall', help='Remove Nodal and its unit, retaining data unless --purge is used')
    remove.add_argument('--purge', action='store_true', help='Erase PIN, clients, certificates, settings, backups and service account')
    database = commands.add_parser('geo', help='Manage optional local GeoIP and GeoSite databases')
    actions = database.add_subparsers(dest='action', required=True)
    actions.add_parser('status', help='Show update schedule, last check, installed sizes and SHA-256')
    for name, description in (
            ('update', 'Verify and update both databases from immutable V2Fly releases'),
            ('enable', 'Schedule daily V2Fly updates for both databases'),
            ('disable', 'Stop automatic updates and keep the installed databases')):
        action = actions.add_parser(name, help=description, description=description)
        action.add_argument('--yes', action='store_true', help='Confirm the operation')
    install_geo = actions.add_parser('install', help='Verify and install a local database')
    remove_geo = actions.add_parser('remove', help='Remove an unused Nodal database')
    for sub in (install_geo, remove_geo):
        sub.add_argument('kind', choices=tuple(DATABASES))
    for sub in (upgrade, install_geo):
        sub.add_argument('path', help='Local file path')
        sub.add_argument('--sha256', required=True, help='Expected SHA-256 from a trusted publisher')
    for sub in (upgrade, remove, install_geo, remove_geo):
        sub.add_argument('--yes', action='store_true', help='Confirm the operation')
    commands.add_parser('port', help='Change the HTTPS panel port').add_argument('port')
    commands.add_parser('allow', help='Set HTTPS panel access to any or a list of IPv4 addresses/CIDRs').add_argument('allow')
    commands.add_parser('visibility', help='Set client and feed visibility').add_argument(
        'visibility', choices=('local', 'public'))
    commands.add_parser('subscriptions', help='Set HTTPS feed port or 0 to turn off').add_argument('sub_port')
    reuse = commands.add_parser('clients-from-panel', help='Use the panel domain, certificate and renewals for clients',
                                description='Use panel TLS for clients. This replaces the current client TLS settings.')
    reuse.add_argument('--sub-port', default='0', help='Subscription port (default 0, off)')
    reuse.add_argument('--visibility', default='local', choices=('local', 'public'),
                       help='Client and feed visibility (default local)')
    acme = commands.add_parser('certbot', help="Use standalone Let's Encrypt HTTP-01 and accept its terms")
    roles = acme.add_subparsers(dest='role', required=True)
    for role in FOLDERS:
        manual = commands.add_parser(role, help=f'Import trusted TLS for {role}')
        auto = roles.add_parser(role, description="Request a certificate and agree to Let's Encrypt terms.")
        for sub in (manual, auto):
            sub.add_argument('domain')
            if sub is manual:
                sub.add_argument('fullchain')
                sub.add_argument('key')
            else:
                sub.add_argument('--email', required=True)
            if role == 'panel':
                sub.add_argument('--allow', required=True, help='any or comma-separated IPv4 addresses or CIDRs')
                sub.add_argument('--port', default=DEFAULT_PANEL, help=f'HTTPS port (default {DEFAULT_PANEL})')
            elif sub is manual:
                sub.add_argument('sub_port', help='HTTPS feed port or 0 to disable')
                sub.add_argument('visibility', choices=('local', 'public'))
            else:
                sub.add_argument('--sub-port', required=True, help='HTTPS feed port or 0 to disable')
                sub.add_argument('--visibility', required=True, choices=('local', 'public'))
    return p


def prompt(label, default='', validate_value=None):
    hint = f' [{default}]' if default else ''
    while True:
        value = input(label + hint + ': ').strip() or default
        try:
            check(value, 'A value is required.')
            if validate_value:
                validate_value(value)
            return value
        except ValueError as exc:
            print(exc)


def confirm(question):
    while True:
        answer = input(question + ' [y/N] ').strip().lower()
        if answer in ('', 'n', 'no', 'y', 'yes'):
            return answer in ('y', 'yes')
        print('Enter y or n.')


def ssh_source():
    """Only suggest a single, plausible SSH peer. The operator must verify it."""
    for name, count in (('SSH_CONNECTION', 4), ('SSH_CLIENT', 3)):
        fields = os.getenv(name, '').split()
        if len(fields) != count:
            continue
        try:
            peer = ipaddress.IPv4Address(fields[0])
            if (all(0 < int(v) <= 65535 for v in (fields[1], fields[-1]))
                    and not (peer.is_loopback or peer.is_multicast or peer.is_reserved
                             or peer.is_link_local or peer.packed[0] == 0)):
                return str(peer)
        except ValueError:
            continue
    return ''


def certificate_source(choices):
    while True:
        source = prompt(f"Certificate source ({'/'.join(choices)})", choices[0]).lower()
        if source in choices:
            return source
        print('Choose one of the listed sources.')


def subscription_port():
    return prompt('HTTPS subscription port (0 off, 9443 to enable)', '0',
                  lambda value: port_number(value, optional=True))


def admin_address(value):
    networks = allowed_networks(value)
    check(len(networks) == 1 and networks[0].prefixlen in (0, 32),
          'Enter any or one admin IPv4 address. Use advanced for multiple IPs or networks.')


def tls_args(role, *, source='', domain='', quick=False, initial=False, any_ip=False):
    settings = current()
    if not source:
        options = ['certbot', 'import']
        if role == 'clients' and settings['PANEL_PORT'] != '0' and settings['PANEL_DOMAIN']:
            options.insert(0, 'panel')
        source = certificate_source(options)
    if source == 'panel':
        parts = ['clients-from-panel']
    else:
        domain = domain or prompt('DNS hostname', validate_value=domain_name)
        if source == 'certbot':
            parts = ['certbot', role, domain, '--email', prompt('Contact email', validate_value=contact_email)]
        else:
            parts = [role, domain, prompt('Full chain PEM path'), prompt('Private key PEM path')]
    if role == 'panel':
        if any_ip:
            allow = 'any'
        else:
            peer = ssh_source()
            if peer:
                print('Verify that the SSH address below is also your browser’s source address.')
            print('Type any to reach the HTTPS panel from any IPv4 address. The PIN is still required.')
            allow = prompt('Allowed admin IPv4 or any' if quick else 'Allowed admin IPv4 addresses, CIDRs or any',
                           peer, admin_address if quick else allowed_networks)
        parts += ['--allow', allow]
        if not quick and not initial:
            parts += ['--port', prompt('HTTPS panel port', str(DEFAULT_PANEL), port_number)]
    else:
        port = subscription_port()
        visibility = prompt('Client and feed visibility (local/public)', 'local',
                            lambda value: check(value in ('local', 'public'), 'Choose local or public.'))
        parts += ([port, visibility] if source == 'import' else ['--sub-port', port, '--visibility', visibility])
    return parts


def available(port, public):
    """Catch an occupied port before requesting a certificate or restarting."""
    with socket.socket() as probe:
        try:
            probe.bind(('0.0.0.0' if public else '127.0.0.1', port))
        except OSError as exc:
            raise ValueError(f'TCP {port} is unavailable. Choose another port in advanced setup.') from exc


def review(args, baseline):
    planned = update_settings(args, baseline)
    for key in ('PANEL_PORT', 'SUB_PORT'):
        if planned[key] != '0' and planned[key] != baseline[key]:
            available(int(planned[key]), key == 'PANEL_PORT' or planned['PUBLIC'] == '1')
    print('\nReview the settings before the service restarts.')
    describe(planned)
    question = 'Apply settings?'
    if args.command == 'certbot':
        if getattr(args, 'cloudflare', False):
            print("Let's Encrypt will use Cloudflare DNS validation. Keep the panel record DNS-only.")
        else:
            print("Let's Encrypt requires DNS pointing here and public TCP 80 for issuance and renewal.")
        print('Review the subscriber agreement at https://letsencrypt.org/repository/')
        question = "Agree to Let's Encrypt terms and apply?"
    if confirm(question):
        return configure(args, baseline)
    print('No changes applied.')
    return None


def client_scope(args, *, subscriptions=False):
    args.sub_port = subscription_port() if subscriptions else '0'
    print(color('Choose y for remote devices, n for loopback only.', 33))
    print('Public access binds client inbounds and any enabled subscription feed to all IPv4 interfaces.')
    args.visibility = 'public' if confirm('Allow public IPv4 clients?') else 'local'


def cloudflare_options(domain):
    """Keep DNS credentials out of argv, service files, terminal output and backups."""
    check(shutil.which('certbot') == '/usr/bin/certbot',
          'Cloudflare setup requires the Ubuntu Certbot package and its DNS plugin.')
    if not shutil.which('apt-get'):
        raise ValueError('Install the Certbot Cloudflare plugin on Ubuntu first.')
    if subprocess.run(['dpkg-query', '-W', '-f=${Status}', 'python3-certbot-dns-cloudflare'],
                      capture_output=True, text=True, timeout=10).stdout != 'install ok installed':
        check(confirm('Install the Certbot Cloudflare DNS plugin from Ubuntu?'), 'Cancelled.')
        env = dict(os.environ, DEBIAN_FRONTEND='noninteractive')
        subprocess.run(['apt-get', 'update'], check=True, timeout=300, env=env)
        subprocess.run(['apt-get', 'install', '-y', '--no-install-recommends',
                        'python3-certbot-dns-cloudflare'], check=True, timeout=300, env=env)
    folder = LIVE.parent / 'nodal-dns'
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = folder.lstat()
    check(stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid() and not info.st_mode & 0o077,
          'Use a root-only DNS credentials directory.')
    path = folder / (hashlib.sha256(domain.encode()).hexdigest() + '.ini')
    if path.exists():
        read_file(path, private=True)
        print('Reusing stored DNS credentials for', domain)
    else:
        import getpass
        check(sys.stdin.isatty(), 'Enter the API token on a private terminal.')
        print('Use a zone-scoped DNS edit token. Certbot will keep it in', path, 'for renewal.')
        token = getpass.getpass('Cloudflare API token (hidden): ').strip()
        check(re.fullmatch('[a-zA-Z0-9_-]{16,256}', token), 'Invalid token format.')
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w') as stream:
            stream.write('dns_cloudflare_api_token = ' + token + '\n')
    return ['--dns-cloudflare', '--dns-cloudflare-credentials', str(path),
            '--dns-cloudflare-propagation-seconds', '30']


def setup_identity(p, settings, *, any_ip=False):
    if settings['PANEL_PORT'] == '0':
        selected_port = str(DEFAULT_PANEL)
        fresh = os.getenv('NODAL_INITIAL_SETUP') == '1'
        if fresh:
            if confirm(f'Would you like to customize the Panel Port settings? (Default {DEFAULT_PANEL})'):
                selected_port = prompt('Please set up the panel port', str(DEFAULT_PANEL), port_number)
            print(color(f'Your Panel Port is: {selected_port}', 33))
        banner('SSL Certificate Setup (RECOMMENDED)')
        print(color('Choose SSL certificate setup method:', 33))
        for i, label in ((1, "Let's Encrypt for Domain (auto-renews)"),
                         (2, "Cloudflare DNS for Domain (auto-renews)"),
                         (3, 'Custom SSL Certificate (Path to existing files)'),
                         (4, 'Advanced Setup (Separate domains)'),
                         (0, 'Keep Private SSH Access')):
            print(color(f'{i}.'), label)
        print(color('Note:', 34), 'Option 1 requires DNS pointing here and open TCP 80.')
        if not settings['DOMAIN']:
            print('The panel and clients can share one certificate. Admin access always requires a PIN.')
        while True:
            answer = input('Choose an option or enter a DNS hostname [0-4, Enter for SSH]: ').strip().lower()
            if answer in ('', '0', 'skip', 'n', 'no'):
                return None
            cloudflare = answer == '2'
            if answer in ('1', '2'):
                answer = prompt('DNS hostname', validate_value=domain_name)
            answer = {'3': 'import', '4': 'advanced'}.get(answer, answer)
            if answer in ('import', 'advanced'):
                break
            try:
                answer = domain_name(answer)
                break
            except ValueError as exc:
                print(exc)
        if answer == 'advanced':
            print('Choose skip for a private console with separate client TLS.')
            source = certificate_source(['certbot', 'import', 'skip'])
            if source != 'skip':
                args = p.parse_args(tls_args('panel', source=source, initial=fresh, any_ip=any_ip))
                if fresh:
                    args.port = selected_port
                settings = review(args, settings)
                if settings is None:
                    return None
        else:
            quick = answer != 'import'
            args = p.parse_args(tls_args('panel', source='certbot' if quick else 'import',
                                         domain=answer if quick else '', quick=quick, initial=fresh, any_ip=any_ip))
            args.cloudflare = cloudflare
            if quick or fresh:
                args.port = selected_port
            if not settings['DOMAIN']:
                args.share_panel = True
                client_scope(args, subscriptions=not quick)
            return review(args, settings)
    if settings['DOMAIN']:
        return settings
    if settings['PANEL_PORT'] != '0':
        print(f"Use {settings['PANEL_DOMAIN']} and follow its certificate renewals, or type advanced for a separate domain.")
        while True:
            answer = input('Use panel TLS for clients? [y/N/advanced] ').strip().lower()
            if answer in ('', 'n', 'no'):
                return None
            if answer in ('y', 'yes'):
                args = p.parse_args(['clients-from-panel'])
                client_scope(args)
                return review(args, settings)
            if answer == 'advanced':
                break
            print('Enter y, n or advanced.')
    source = certificate_source(['certbot', 'import', 'skip'])
    if source == 'skip':
        return None
    return review(p.parse_args(tls_args('clients', source=source)), settings)


def first_vless(settings):
    state = json.loads(read_file(STATE, MAX_STATE))
    if state.get('paused') or state.get('items') or system('is-active', query=True) != 'active':
        return
    value = '8443'
    public = settings['PUBLIC'] == '1'
    print('VLESS will listen on', 'all IPv4 interfaces.' if public else 'loopback only.')
    while True:
        try:
            port = port_number(value, inbound=True)
            check(str(port) not in (settings['PANEL_PORT'], settings['SUB_PORT']), f'TCP {port} is reserved.')
            available(port, public)
        except ValueError as exc:
            print(exc)
            value = input('Alternative VLESS TCP port (Enter to skip): ').strip()
            if not value:
                return
            continue
        if port == 80:
            print('TCP 80 blocks standalone Certbot HTTP-01 renewal. Use DNS validation or another port.')
        answer = input(f'Create first VLESS client on TCP {port} and show its private link? '
                       '[y/N or enter another port]: ').strip().lower()
        if answer in ('y', 'yes'):
            break
        if answer in ('', 'n', 'no'):
            return
        value = answer
    with exclusive():
        check(current() == settings, 'Settings changed. Run sudo nodal setup again.')
        result = control.first_vless(port=port)
    print('Import this private link in your client. Anyone with it can use the connection.')
    print(result['link'])
    return port


def setup(p, *, any_ip=False):
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        print('Run sudo nodal setup in an interactive terminal.')
        return
    port = None
    failed = False
    try:
        settings = setup_identity(p, current(), any_ip=any_ip)
        if settings and settings['DOMAIN']:
            port = first_vless(settings)
    except (KeyboardInterrupt, EOFError):
        failed = True
        print('\nSetup cancelled.')
    except (Invalid, ValueError, OSError, subprocess.SubprocessError, SystemExit) as exc:
        failed = True
        print(f'Setup incomplete. {exc}', file=sys.stderr)
    settings = current()
    installation_summary(settings, failed)
    if settings['DOMAIN']:
        print('Client TLS:', settings['DOMAIN'], '(public IPv4)' if settings['PUBLIC']=='1' else '(loopback only)')
    if settings['PANEL_PORT'] == '0':
        print(f'On your computer, run ssh -N -L 127.0.0.1:{PRIVATE}:127.0.0.1:{PRIVATE} user@server')
    else:
        print('Open the HTTPS panel and enter your PIN.')
    if port:
        if settings['PUBLIC'] == '1':
            print(f"VLESS uses {settings['DOMAIN']} on TCP {port}. Allow that port for remote clients.")
        else:
            print(f'VLESS uses loopback TCP {port}. For remote clients, review the firewall and run sudo nodal visibility public.')
    if settings['DOMAIN'] and settings['SUB_PORT'] == '0' and settings['PANEL_PORT'] != '9443':
        print('Optional HTTPS subscriptions can be enabled with sudo nodal subscriptions 9443.')
    if os.getenv('NODAL_INSTALL_SUMMARY') == '1':
        command_guide()
    else:
        print('Run sudo nodal setup to resume or sudo nodal for the management menu.')


def menu_args(command, ui=None):
    parts = [command]
    if command in FOLDERS:
        if ui:
            options = [('Let’s Encrypt', 'certbot'), ('Import PEM files', 'import')]
            if command == 'clients' and current()['PANEL_PORT'] != '0':
                options.insert(0, ('Use panel certificate', 'panel'))
            return tls_args(command, source=submenu('Certificate source', options, ui))
        return tls_args(command)
    elif command == 'visibility' and ui:
        parts.append(submenu('Client visibility', [('Loopback only', 'local'), ('Public IPv4', 'public')], ui))
    elif command == 'allow' and ui:
        mode = submenu('Panel IP access', [('Any IPv4 address', 'any'), ('Trusted addresses only', 'trusted')], ui)
        if mode == 'any':
            parts.append('any')
        else:
            addresses = prompt('Allowed IPv4 addresses or CIDRs', validate_value=allowed_networks)
            check(addresses.lower() != 'any', 'Choose Any IPv4 address to remove the restriction.')
            parts.append(addresses)
    elif command == 'base-path' and ui:
        mode = submenu('Web base path', [('Generate new path', 'generate'), ('Use root path', '/'),
                                         ('Custom path', 'custom')], ui)
        parts.append(prompt('New web base path') if mode == 'custom' else
                     secrets.token_urlsafe(14) if mode == 'generate' else '/')
    elif command == 'base-path':
        parts.append(prompt('New web base path (Enter to generate, / for root)', secrets.token_urlsafe(14)))
    elif command == 'logs':
        parts += ['-n', prompt('Number of recent log lines', '60')]
    elif command == 'restore':
        parts += [prompt('Trusted backup path'), '--yes']
    elif command == 'uninstall':
        if ui:
            expected = submenu('Uninstall', [('Uninstall and retain data', 'UNINSTALL'),
                                             ('Purge all Nodal data', 'PURGE')], ui)
        print('UNINSTALL keeps settings, clients and backups.')
        print(color('PURGE permanently erases PIN, clients, settings, Nodal certificates and backups.', 31))
        print('The service account and Nodal-managed firewall rules will also be removed.')
        label = expected if ui else 'UNINSTALL or PURGE'
        answer = input(f'Type {label} (Enter cancels): ').strip()
        if ui:
            check(answer == expected, 'Uninstall cancelled.')
        check(answer in ('UNINSTALL', 'PURGE'), 'Uninstall cancelled.')
        if answer == 'PURGE':
            parts.append('--purge')
        parts.append('--yes')
    elif command == 'update':
        print('A verified local installer will run as root. Use a trusted Nodal release.')
        parts += [prompt('Installer path'), '--sha256', prompt('Published SHA-256'), '--yes']
    elif command == 'geo':
        action = (submenu('Geo files', [('Database status', 'status'), ('Update both now', 'update'),
                                         ('Enable daily updates', 'enable'), ('Disable daily updates', 'disable'),
                                         ('Install database', 'install'), ('Remove database', 'remove')], ui)
                  if ui else prompt('Database action (status/update/enable/disable/install/remove)', 'status'))
        parts.append(action)
        if action in ('update', 'enable', 'disable'):
            if action != 'disable':
                print('Verified V2Fly releases replace both GeoIP and GeoSite, including local copies.')
            parts.append('--yes')
        if action in ('install', 'remove'):
            parts.append(submenu('Database', [('GeoIP', 'geoip'), ('GeoSite', 'geosite')], ui)
                         if ui else prompt('Database (geoip/geosite)'))
            if action == 'install':
                parts += [prompt('Local .dat file'), '--sha256', prompt('Published SHA-256')]
            parts.append('--yes')
    elif command in ('allow', 'port', 'subscriptions', 'visibility'):
        parts.append(prompt({'allow': 'Panel access (any or comma-separated IPv4 addresses/CIDRs)', 'port': 'Panel port',
                             'visibility': 'Client visibility (local/public)',
                             'subscriptions': 'Subscription port (0 disables)'}[command]))
    return parts


def color(value, code=32):
    if sys.stdout.isatty() and 'NO_COLOR' not in os.environ and os.getenv('TERM') != 'dumb':
        return f'\033[{code}m{value}\033[0m'
    return str(value)


def banner(title):
    print()
    print(color('═' * 43))
    print(color(title.center(43)))
    print(color('═' * 43))


def command_guide():
    print()
    print('┌' + '─'*55 + '┐')
    print('│  ' + color('Nodal control menu usages (subcommands):'.ljust(53), 34) + '│')
    print('│' + ' '*55 + '│')
    for command, description in (
            ('', 'Admin Management Script'), ('start', 'Start'), ('stop', 'Stop'),
            ('restart', 'Restart'), ('status', 'Current Status and Settings'),
            ('setup', 'Panel and Client Setup'), ('enable', 'Enable Autostart on OS Startup'),
            ('disable', 'Disable Autostart on OS Startup'), ('logs', 'Check Logs'),
            ('certs', 'Check SSL Certificates'), ('doctor', 'Check Service Health'),
            ('backup', 'Create Backup'), ('--help', 'All Commands')):
        label = ('sudo nodal ' + command).rstrip()
        print('│  ' + color(label.ljust(20), 34) + '- ' + description.ljust(31) + '│')
    print('└' + '─'*55 + '┘')


def installation_summary(settings, failed):
    online = settings['PANEL_PORT'] != '0'
    port = settings['PANEL_PORT'] if online else PRIVATE
    path = panel_path(settings['PANEL_PATH']) if online else '/'
    base = 'https://' + settings['PANEL_DOMAIN'] if online else 'http://127.0.0.1'
    banner('Setup Incomplete' if failed else 'Panel Installation Complete!')
    for key, value in [('PIN', 'Set (hidden)'), ('Port', port), ('WebBasePath', path),
                       ('Access URL', f'{base}:{port}{path}')]:
        print(color(f'{key + ":":13}{value}'))
    print(color('═' * 43))
    if online:
        print(color('SSL Certificate: Enabled and configured', 33))
        print('Allowed peers:', access_label(settings))
    else:
        print(color('Private console only. HTTPS is off.', 33))


MENU = (
    ('Exit Script', 'exit'),
    ('Install', 'setup'),
    ('Update', 'update'),
    ('Update Menu', 'menu-update'),
    ('Legacy Version', 'legacy'),
    ('Uninstall', 'uninstall'),
    ('Reset PIN', 'reset-pin'),
    ('Reset Web Base Path', 'base-path'),
    ('Reset Settings', 'reset'),
    ('Change Port', 'port'),
    ('View Current Settings', 'settings'),
    ('Start', 'start'),
    ('Stop', 'stop'),
    ('Restart', 'restart'),
    ('Restart Xray', 'restart-xray'),
    ('Check Status', 'status'),
    ('Logs Management', 'logs'),
    ('Enable Autostart', 'enable'),
    ('Disable Autostart', 'disable'),
    ('SSL Certificate Management', 'ssl'),
    ('Cloudflare SSL Certificate', 'cloudflare'),
    ('IP Limit Management', 'allow'),
    ('Firewall Management', 'firewall'),
    ('SSH Port Forwarding Management', 'ssh'),
    ('Enable BBR', 'bbr'),
    ('Update Geo Files', 'geo'),
    ('Speedtest by Ookla', 'speedtest'),
)
SUBMENUS = {
    'ssl': (('Set Up HTTPS Panel', 'panel'), ('Set Up Client TLS', 'clients'),
            ('View Certificates', 'certs'), ('Renew Certificates', 'renew'),
            ('Disable HTTPS Panel', 'panel-off'), ('Guided Setup', 'setup')),
    'settings': (('Guided Setup', 'setup'), ('Client Visibility', 'visibility'),
                 ('Subscription Port', 'subscriptions'), ('Diagnostics', 'doctor'),
                 ('Access Guide', 'guide'), ('Create Backup', 'backup'),
                 ('List Backups', 'backups'), ('Restore Backup', 'restore')),
    'reset': (('Reset Panel Access Settings', 'reset-panel'), ('Restore Backup', 'restore'),
              ('List Backups', 'backups')),
}


def display_menu():
    line = '│' + '─'*48 + '│'
    print('\n╔' + '─'*48 + '╗')
    print('│   ' + color('Nodal Panel Management Script') + ' '*16 + '│')
    for i, (label, _) in enumerate(MENU):
        if i in (1, 6, 11, 17, 19, 24):
            print(line)
        print('│' + color(f'{i:4}.') + f' {label:42}│')
    print('╚' + '─'*48 + '╝\n')
    active = system('is-active', query=True)
    enabled = system('is-enabled', query=True)
    live = active == 'active'
    auto = enabled in ('enabled', 'enabled-runtime')
    running = live and bool(child_pid())
    print('Panel state:', color('Running') if live else color(active.capitalize() or 'Unknown', 31))
    print('Start automatically:', color('Yes') if auto else color('No', 31))
    print('xray state:', color('Running') if running else color('Stopped', 31))
    print()


def submenu(title, items, ui=None):
    if ui:
        labels = [(i, label) for i, (label, _) in enumerate(items, 1)]
        return items[ui.select(title, labels)-1][1]
    print('\n' + color(title))
    for i, (label, _) in enumerate(items, 1):
        print(color(f'{i}.'), label)
    print(color('0.'), 'Return to Main Menu')
    while True:
        choice = input(f'Please enter your selection [0-{len(items)}]: ').strip()
        if choice in ('', '0'):
            return None
        if choice in {str(i+1) for i in range(len(items))}:
            return items[int(choice)-1][1]
        print(color('Please enter a listed number.', 31))


def reset_panel():
    baseline = current()
    check(baseline['PANEL_PORT'] != '0', 'Panel access is already private.')
    print('Reset HTTPS port to 54321 and path to /. Keep PIN, allowlist, certificates and clients.')
    if confirm('Back up and reset these settings?'):
        with exclusive():
            check(current() == baseline, 'Settings changed. Retry the reset.')
            baseline.update(PANEL_PORT=str(DEFAULT_PANEL), PANEL_PATH='')
            validate(baseline, read_file(STATE, MAX_STATE))
            print('Pre-reset backup', backup())
            apply({CONFIG: config_bytes(baseline)})
            describe(baseline)


def menu_action(p, title, command, ui=None):
    if command in SUBMENUS:
        items = SUBMENUS[command]
        if command == 'settings':
            if ui:
                items += (('View current settings', 'show-settings'),)
            else:
                describe(current())
            items += (('Cloudflare check', 'cloudflare-check'), ('WARP outbound', 'warp'))
        command = submenu(title, items, ui)
        if command == 'show-settings':
            describe(current())
            return
        if not command:
            return
    if command == 'warp':
        action=submenu('WARP outbound', (('Compare exits','check'), ('Set up local proxy','setup'),
                                        ('Proxy health and recent errors','health'),
                                        ('Live stream counters','stats'),
                                        ('Isolated tunnel setup','tunnel-setup'),('Tunnel status','tunnel-status')), ui)
        if action in ('tunnel-setup','tunnel-status'):
            run(p.parse_args(['tunnel',action.split('-')[1]]))
        elif action:
            run(p.parse_args(['warp',action]+(['--watch'] if action=='stats' else [])))
        return
    if command in ('firewall', 'ssh', 'bbr', 'speedtest'):
        hostmenu.run(command, ui)
        return
    if command == 'reset-panel':
        reset_panel()
        return
    if command == 'cloudflare':
        baseline = current()
        role = submenu(title, (('HTTPS Panel', 'panel'), ('Client TLS', 'clients')), ui)
        if role:
            args = p.parse_args(tls_args(role, source='certbot'))
            args.cloudflare = True
            if role == 'panel' and not baseline['DOMAIN'] and confirm('Use this certificate for clients too?'):
                args.share_panel = True
                client_scope(args)
            review(args, baseline)
        return
    if command in FOLDERS:
        baseline = current()
        review(p.parse_args(menu_args(command, ui)), baseline)
        return
    if command == 'allow':
        print('Panel access:', access_label(current()) or 'HTTPS off')
        if not ui:
            print('Type any to make the PIN screen reachable from every IPv4 address.')
    if command in ('menu-update', 'legacy'):
        if command == 'legacy':
            print('Use an older, compatible Nodal installer. Older versions may not understand newer data.')
        else:
            print('The menu ships with the service. Updating it applies the complete verified build.')
        if not confirm('Continue with a full installation from a local package?'):
            return
        command = 'update'
    args = p.parse_args(menu_args(command, ui))
    if (command not in ('status', 'doctor', 'cloudflare-check', 'logs', 'certs', 'backup', 'backups', 'guide', 'reset-pin', 'setup')
            and not (command == 'geo' and args.action == 'status')):
        if command == 'restore':
            print('This replaces state, TLS keys, settings and PIN.')
        operation = f'geo {args.action}' if command == 'geo' else command
        if not confirm(f'Proceed with {operation}? Service may be interrupted.'):
            return
    run(args)
    return command in ('update', 'uninstall')


def tls_remaining():
    """Show the nearest configured leaf expiry. Full trust checks stay in certs."""
    settings = current()
    remaining = []
    for role, folder in FOLDERS.items():
        if settings[DOMAINS[role]]:
            path = ETC / folder / TLS_NAMES[0]
            out = subprocess.run(['openssl', 'x509', '-in', str(path), '-noout', '-enddate'],
                                 capture_output=True, text=True, check=True, timeout=3)
            remaining.append(ssl.cert_time_to_seconds(out.stdout.strip().partition('=')[2]) - time.time())
    if not remaining:
        return 'Off', False
    seconds = min(remaining)
    if seconds <= 0:
        return 'Expired', False
    days = int(seconds // 86400)
    return ('<1 day' if not days else '1 day' if days == 1 else f'{days} days'), days >= 7


def dashboard_states():
    try:
        live = system('is-active', query=True) == 'active'
        auto = system('is-enabled', query=True) in ('enabled', 'enabled-runtime')
        running = live and bool(child_pid())
        xray = 'Running' if running else 'Paused' if live and STATE.is_file() and paused() else 'Stopped'
        states = [('Panel', 'Running' if live else 'Stopped', live), ('Xray', xray, running),
                  ('Autostart', 'On' if auto else 'Off', auto)]
    except FAILURES:
        states = [(name, '?', False) for name in ('Panel', 'Xray', 'Autostart')]
    try:
        states.append(('TLS', *tls_remaining()))
    except (FAILURES + (OverflowError,)):
        states.append(('TLS', 'Check', False))
    return states


def menu(p, plain=False):
    ui = None
    if not plain and terminal_ui.supported():
        ui = terminal_ui.Picker(VERSION, [command for _, command in MENU])
    while True:
        if ui:
            ui.states = dashboard_states()
            choice = ui.select()
            if not choice:
                return
        else:
            display_menu()
            number = input('Please enter your selection [0-26]: ').strip()
            if number.lower() in ('0', 'q', 'quit', 'exit'):
                return
            if number not in {str(i) for i in range(1, len(MENU))}:
                print(color('Please enter the correct number [0-26]', 31))
                continue
            choice = int(number)
        try:
            if menu_action(p, *MENU[choice], ui=ui):
                return
        except terminal_ui.Back:
            continue
        except SystemExit:
            continue
        except FAILURES as exc:
            print(color(f'[ERR] {exc}', 31), file=sys.stderr)
        if sys.stdin.isatty():
            if input('\nPress Enter to return to the main menu (0 to exit): ').strip() == '0':
                return


def main():
    p = parser()
    args = p.parse_args()
    if args.command == 'version':
        print('Nodal', VERSION)
        return
    check(os.geteuid() == 0, 'Run with sudo.')
    check((APP / '.standalone').is_file(), 'Install Nodal before using this command.')
    os.umask(0o077)
    if args.command in (None, 'menu'):
        menu(p, plain=getattr(args, 'plain', False))
    else:
        run(args)


if __name__ == '__main__':
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        sys.exit(130)
    except FAILURES as exc:
        sys.exit(f'Nodal: {exc}')

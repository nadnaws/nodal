"""Root-only administration of a local Nodal installation."""
import argparse
import base64
import contextlib
import datetime
import fcntl
import grp
import hashlib
import http.client
import json
import os
from pathlib import Path
import pwd
import re
import secrets
import shutil
import stat
import subprocess
import sys
import tempfile
import time

import server
from access import (VERSION, DEFAULT_PANEL, PRIVATE, STATS, TLS_NAMES,
                    allowed_networks, domain_name, port_number, tls_context)
from engine import Invalid, Store

APP = Path('/opt/nodal')
ETC = Path('/etc/nodal')
STATE = Path('/var/lib/nodal/state.json')
BACKUPS = Path('/var/backups/nodal')
LIVE = Path('/etc/letsencrypt/live')
UNIT = 'nodal.service'
UNIT_PATH = Path('/etc/systemd/system') / UNIT
COMMAND = Path('/usr/local/bin/nodal')
PROGRAM = ('access.py', 'routing.py', 'cli.py', 'server.py', 'engine.py', 'metrics.py',
           'qrcodegen.py', 'configure-tls.sh', 'xray', 'LICENSE-Xray',
           'web/index.html', 'web/app.js', 'web/style.css')
DATABASES = {'geoip': 'ip', 'geosite': 'domain'}
GEO_FILES = tuple(f'{name}.dat' for name in DATABASES)
MAX_ASSET = 256 * 1024 * 1024
CONFIG = 'nodal.conf'
DEFAULTS = dict(DOMAIN='', SUB_PORT='0', PUBLIC='0', PANEL_DOMAIN='', PANEL_PORT='0',
                PANEL_ALLOW='', PANEL_ACME='0', CLIENT_ACME='0')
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


def validate(settings, state):
    for name in ('PUBLIC', 'PANEL_ACME', 'CLIENT_ACME'):
        check(settings[name] in ('0', '1'), 'Invalid listener flag.')
    sub = port_number(settings['SUB_PORT'], optional=True)
    panel = port_number(settings['PANEL_PORT'], optional=True)
    check(not panel or panel != sub, 'The panel and subscription ports must differ.')
    if panel:
        settings['PANEL_DOMAIN'] = domain_name(settings['PANEL_DOMAIN'])
        ranges = allowed_networks(settings['PANEL_ALLOW'])
        settings['PANEL_ALLOW'] = ','.join(str(n.network_address) if n.prefixlen == 32 else str(n)
                                           for n in ranges)
    else:
        check(not settings['PANEL_DOMAIN'] and not settings['PANEL_ALLOW']
              and settings['PANEL_ACME'] == '0', 'Panel settings require an HTTPS port.')
    if settings['DOMAIN']:
        settings['DOMAIN'] = domain_name(settings['DOMAIN'])
    else:
        check(not sub and settings['PUBLIC'] == settings['CLIENT_ACME'] == '0',
              'Configure the client domain first.')
    settings.update(SUB_PORT=str(sub), PANEL_PORT=str(panel))
    Store.validate_state(json.loads(state), domain=settings['DOMAIN'], tls=ETC / 'tls',
                         sub_port=sub, panel_port=panel, public=settings['PUBLIC'] == '1')
    return settings


def current():
    return parse_config(read_file(ETC / CONFIG))


def location(key):
    if key in GEO_FILES:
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
            os.fchmod(fd, 0o644 if key in GEO_FILES else 0o640 if cert else 0o600)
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
    subprocess.run([str(APP / 'xray'), 'api', 'statsquery', f'--server=127.0.0.1:{STATS}',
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


def apply(changes, *, restoring=False):
    """Stop writers for a restore. Roll back every changed file if startup fails."""
    state = system('is-active', query=True)
    active = state in ('active', 'activating', 'reloading')
    check(active or state in ('inactive', 'failed'), 'Unable to determine the Nodal service state.')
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
        if active:
            system('restart')
            ready()
    except BaseException as exc:
        try:
            if active and written:
                system('stop')
            for key in reversed(written):
                replace_file(key, before[key])
            if active and (written or restoring):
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
    for role, flag in ACME.items():
        if settings[flag] == '1':
            domain = domain_name(settings[DOMAINS[role]])
            yield role, domain, lineage(role, domain)


def deploy(directory):
    with exclusive():
        for role, domain, expected in managed(current()):
            if str(expected) != directory:
                continue
            pair = certificate(role, domain, (expected / name for name in TLS_NAMES))
            if pair != snapshot(pair):
                apply(pair)
                print(f'Updated {role} TLS for {domain}.')


def update_settings(args):
    settings = current()
    command = args.command
    if command in ('panel', 'clients', 'certbot'):
        role = args.role if command == 'certbot' else command
        settings[DOMAINS[role]] = domain_name(args.domain)
        settings[ACME[role]] = '1' if command == 'certbot' else '0'
        if role == 'panel':
            settings.update(PANEL_ALLOW=args.allow, PANEL_PORT=str(port_number(args.port)))
        else:
            settings.update(SUB_PORT=str(args.sub_port),
                            PUBLIC='1' if args.visibility == 'public' else '0')
    elif command == 'panel-off':
        settings.update(PANEL_DOMAIN='', PANEL_ALLOW='', PANEL_PORT='0', PANEL_ACME='0')
    elif command in ('port', 'allow'):
        check(settings['PANEL_PORT'] != '0', 'Configure panel HTTPS with sudo nodal panel first.')
        if command == 'port':
            settings['PANEL_PORT'] = str(port_number(args.port))
        else:
            settings['PANEL_ALLOW'] = args.allow
    elif command == 'visibility':
        settings['PUBLIC'] = '1' if args.visibility == 'public' else '0'
    elif command == 'subscriptions':
        settings['SUB_PORT'] = str(args.sub_port)
    return validate(settings, read_file(STATE, MAX_STATE))


def configure(args):
    if args.command == 'certbot':
        # A successful certonly or renew may invoke our deploy hook synchronously.
        # Keep the administration lock free while Certbot runs.
        domain = update_settings(args)[DOMAINS[args.role]]
        check(re.fullmatch(r'[^@\s]+@[^@\s]+', args.email), 'Enter a contact email address.')
        directory = lineage(args.role, domain)
        print('Requesting a certificate. The domain must reach this server on TCP port 80.')
        certbot('certonly', '--standalone', '--agree-tos', '--email', args.email,
                '--cert-name', directory.name, '-d', domain, '--keep-until-expiring',
                '--deploy-hook', '/usr/local/bin/nodal deploy')
    with exclusive():
        settings = update_settings(args)
        changes = {CONFIG: config_bytes(settings)}
        if args.command == 'certbot':
            changes.update(certificate(args.role, domain, (directory / name for name in TLS_NAMES)))
        elif args.command in FOLDERS:
            domain = settings[DOMAINS[args.command]]
            changes.update(certificate(args.command, domain, [args.fullchain, args.key]))
        elif args.command == 'panel-off':
            changes.update({f'panel-tls/{name}': None for name in TLS_NAMES})
        apply(changes)
        describe(settings)
        if args.command == 'certbot':
            print('Deployment hook registered. Check the Certbot renewal timer on this host.')


def describe(settings):
    print(f'Private console   http://127.0.0.1:{PRIVATE}/  (SSH forwarding)')
    if settings['PANEL_PORT'] != '0':
        print(f"HTTPS panel       https://{settings['PANEL_DOMAIN']}:{settings['PANEL_PORT']}/")
        print(f"Allowed peers     {settings['PANEL_ALLOW']}  (PIN required)")
    else:
        print('HTTPS panel       off')
    if settings['DOMAIN']:
        scope = 'public IPv4' if settings['PUBLIC'] == '1' else 'loopback only'
        print(f"Clients           {settings['DOMAIN']}  ({scope})")
        print('Subscription port', settings['SUB_PORT'] if settings['SUB_PORT'] != '0' else 'off')
    else:
        print('Client TLS        unconfigured')


def certificates(settings):
    for role in FOLDERS:
        domain = settings[DOMAINS[role]]
        if not domain:
            print(f'{role.capitalize()} TLS is off.')
            continue
        domain = domain_name(domain)
        folder = ETC / FOLDERS[role]
        certificate(role, domain, (folder / name for name in TLS_NAMES))
        source = 'Certbot' if settings[ACME[role]] == '1' else 'manual import'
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


def guide():
    print(f"""
Nodal {VERSION} · Host administration

  Connect privately from your own computer and leave the SSH tunnel open.
    ssh -N -L 127.0.0.1:{PRIVATE}:127.0.0.1:{PRIVATE} user@server
    http://127.0.0.1:{PRIVATE}/

  Set up HTTPS for administrators with a DNS name, certificate and your
  trusted source IPv4 address. The IP check runs before TLS. A PIN is
  required on both consoles. Nodal leaves the host firewall unchanged.
    sudo nodal panel --help
    sudo nodal certbot panel --help
    sudo nodal panel-off

  Use a separate certificate for clients. Set the subscription port to
  0 to disable the feed. Public visibility binds to all IPv4 interfaces.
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
        env = dict(PATH='/usr/sbin:/usr/bin:/sbin:/bin', HOME='/root', LANG='C.UTF-8')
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
    active = system('is-active', query=True) in ('active', 'activating', 'reloading')
    system('stop')
    try:
        print('Pre-uninstall backup', backup(), flush=True)
        system('disable')
    except BaseException:
        if active:
            system('start')
        raise
    # Keep the marker so the installer recognizes the existing service account
    # and state. Never remove whole directories or unrelated local files.
    for path in [*(APP / key for key in PROGRAM), COMMAND, UNIT_PATH]:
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


def geo(args):
    if args.action == 'status':
        for name in GEO_FILES:
            path = APP / name
            if path.exists():
                data = read_file(path, MAX_ASSET)
                print(name, len(data), 'bytes', hashlib.sha256(data).hexdigest())
            else:
                print(name, 'not installed')
        return
    check(args.yes, 'Database changes can interrupt connections. Pass --yes to confirm.')
    key = f'{args.kind}.dat'
    state = json.loads(read_file(STATE, MAX_STATE))
    selectors = {item for rule in state.get('routing', {}).get('rules', [])
                 for item in rule.get(DATABASES[args.kind], []) if item.startswith(args.kind + ':')}
    if args.action == 'install':
        data = checked_input(args)
        geo_probe(args.kind, data, sorted(selectors))
    else:
        check(not selectors, 'Remove rules that use this database first.')
        check((APP / key).is_file(), f'{key} is not installed.')
        data = None
    apply({key: data})
    print(key, 'installed.' if data else 'removed.')


def run(args):
    command = args.command
    if command == 'guide':
        guide()
    elif command == 'backups':
        list_backups()
    elif command == 'status':
        status()
    elif command == 'doctor':
        doctor()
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
    elif command == 'deploy':
        deploy(os.environ.get('RENEWED_LINEAGE', ''))
    elif command in ('panel', 'clients', 'panel-off', 'port', 'allow', 'certbot',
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
        ('guide', 'Show private access instructions, commands and installed paths'),
        ('backups', 'List automatic and default-location backups'),
        ('version', 'Show the installed Nodal version'),
        ('status', 'Show service state, listeners and autostart'),
        ('doctor', 'Check configuration, certificates and local service health'),
        ('start', 'Start Nodal'), ('stop', 'Stop Nodal'), ('restart', 'Restart Nodal'),
        ('enable', 'Enable autostart'), ('disable', 'Disable autostart'),
        ('restart-xray', 'Restart the managed Xray process'),
        ('reset-pin', 'Set a new six-digit PIN using a hidden prompt'),
        ('panel-off', 'Remove HTTPS panel access and its local key copies'),
        ('certs', 'Check certificate names, trust, keys and expiration'),
        ('renew', 'Renew due Nodal certificates through Certbot'),
        ('deploy', 'Apply a matching Certbot renewal hook')
    ):
        commands.add_parser(name, help=help_text)
    logs = commands.add_parser('logs', help='Read the service journal')
    logs.add_argument('-n', '--lines', type=int, default=60)
    logs.add_argument('-f', '--follow', action='store_true')
    commands.add_parser('backup', help='Create a new root-only backup').add_argument('path', nargs='?')
    restore_cmd = commands.add_parser('restore', help='Restore a trusted root-only backup')
    restore_cmd.add_argument('path')
    restore_cmd.add_argument('--yes', action='store_true', help='Confirm replacement of all settings and data')
    upgrade = commands.add_parser('update', help='Install a trusted local Nodal release after a backup')
    remove = commands.add_parser('uninstall', help='Remove Nodal and its unit, keeping settings and data')
    database = commands.add_parser('geo', help='Manage optional local GeoIP and GeoSite databases')
    actions = database.add_subparsers(dest='action', required=True)
    actions.add_parser('status', help='Display installed database sizes and SHA-256')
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
    commands.add_parser('allow', help='Replace the panel IPv4 allowlist').add_argument('allow')
    commands.add_parser('visibility', help='Set client and feed visibility').add_argument(
        'visibility', choices=('local', 'public'))
    commands.add_parser('subscriptions', help='Set HTTPS feed port or 0 to turn off').add_argument('sub_port')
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
                sub.add_argument('--allow', required=True, help='Comma-separated IPv4 addresses or CIDRs')
                sub.add_argument('--port', default=DEFAULT_PANEL, help=f'HTTPS port (default {DEFAULT_PANEL})')
            elif sub is manual:
                sub.add_argument('sub_port', help='HTTPS feed port or 0 to disable')
                sub.add_argument('visibility', choices=('local', 'public'))
            else:
                sub.add_argument('--sub-port', required=True, help='HTTPS feed port or 0 to disable')
                sub.add_argument('--visibility', required=True, choices=('local', 'public'))
    return p


def prompt(label, default=''):
    hint = f' [{default}]' if default else ''
    value = input(label + hint + ': ').strip() or default
    check(value, 'A value is required.')
    return value


def menu_args(command):
    parts = [command]
    if command in FOLDERS:
        mode = prompt('Certificate source (import/certbot)', 'import')
        check(mode in ('import', 'certbot'), 'Choose import or certbot.')
        parts.append(prompt('DNS hostname'))
        if mode == 'certbot':
            print("This accepts Let's Encrypt terms. Point the domain here and allow TCP port 80.")
            parts = ['certbot'] + parts + ['--email', prompt('Contact email')]
        else:
            parts += [prompt('Full chain PEM path'), prompt('Private key PEM path')]
        if command == 'panel':
            parts += ['--allow', prompt('Allowed admin IPv4 addresses or CIDRs, comma-separated'),
                      '--port', prompt('HTTPS panel port', str(DEFAULT_PANEL))]
        else:
            port = prompt('HTTPS subscription port (0 disables)', '0')
            visibility = prompt('Client and feed visibility (local/public)', 'local')
            parts += (['--sub-port', port, '--visibility', visibility]
                      if mode == 'certbot' else [port, visibility])
    elif command == 'restore':
        parts += [prompt('Trusted backup path'), '--yes']
    elif command == 'uninstall':
        print('This removes the program and service. Your settings and data will remain.')
        check(input('Type UNINSTALL to continue: ') == 'UNINSTALL', 'Uninstall cancelled.')
        parts.append('--yes')
    elif command == 'update':
        print('A verified local installer will run as root. Use a trusted Nodal release.')
        parts += [prompt('Installer path'), '--sha256', prompt('Published SHA-256'), '--yes']
    elif command == 'geo':
        action = prompt('Database action (status/install/remove)', 'status')
        parts.append(action)
        if action in ('install', 'remove'):
            parts.append(prompt('Database (geoip/geosite)'))
            if action == 'install':
                parts += [prompt('Local .dat file'), '--sha256', prompt('Published SHA-256')]
            parts.append('--yes')
    elif command in ('allow', 'port', 'subscriptions', 'visibility'):
        parts.append(prompt({'allow': 'Replacement IPv4 allowlist', 'port': 'Panel port',
                             'visibility': 'Client visibility (local/public)',
                             'subscriptions': 'Subscription port (0 disables)'}[command]))
    return parts


def menu(p):
    choices = ('status', 'doctor', 'logs', 'start', 'stop', 'restart', 'restart-xray',
               'enable', 'disable', 'reset-pin', 'panel', 'allow', 'port', 'panel-off',
               'clients', 'visibility', 'subscriptions', 'certs', 'renew', 'backup', 'restore',
               'backups', 'guide', 'geo', 'update', 'uninstall')
    while True:
        print(f"""
  Nodal {VERSION}                                     0  Exit
  1  Status          2  Diagnostics           3  Recent logs
  4  Start           5  Stop                  6  Restart
  7  Restart Xray    8  Enable autostart      9  Disable autostart
 10  Reset PIN      11  Set up HTTPS panel   12  Replace IP allowlist
 13  Panel port     14  Disable HTTPS panel  15  Set up client TLS
 16  Visibility     17  Subscription port    18  Check certificates
 19  Renew TLS      20  Create backup        21  Restore backup
 22  List backups   23  Access guide         24  GeoIP and GeoSite
 25  Local update   26  Uninstall
""")
        number = input('Choose an action: ').strip()
        if number.lower() in ('0', 'q', 'quit', 'exit'):
            return
        if number not in {str(i) for i in range(1, len(choices) + 1)}:
            print('Choose a listed action.')
            continue
        command = choices[int(number)-1]
        try:
            args = p.parse_args(menu_args(command))
            if (command not in ('status', 'doctor', 'logs', 'certs', 'backup', 'backups', 'guide', 'reset-pin')
                    and not (command == 'geo' and args.action == 'status')):
                if command == 'restore':
                    print('This replaces state, TLS keys, settings and PIN.')
                if input(f'Proceed with {command}? Service may be interrupted. [y/N] ').lower() not in ('y', 'yes'):
                    continue
            run(args)
            if command in ('update', 'uninstall'):
                return
        except SystemExit:
            continue
        except FAILURES as exc:
            print(f'Nodal: {exc}', file=sys.stderr)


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
        menu(p)
    else:
        run(args)


if __name__ == '__main__':
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        sys.exit(130)
    except FAILURES as exc:
        sys.exit(f'Nodal: {exc}')

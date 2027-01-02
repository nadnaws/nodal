"""Standalone removal for Nodal, including state left by a retaining uninstall."""
import argparse
import contextlib
import fcntl
import grp
import ipaddress
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import stat
import subprocess
import sys

APP = Path('/opt/nodal')
ETC = Path('/etc/nodal')
CMD = Path('/usr/local/bin/nodal')
SYSTEM = Path('/etc/systemd/system')
LE = Path('/etc/letsencrypt')
BBR = Path('/run/nodal-bbr.json')
STATE = Path('/var/lib/nodal')
BACKUPS = Path('/var/backups/nodal')
RUNTIME = Path('/run/nodal')
EXPORT = Path('/run/nodal-export')
TCP = 'net.ipv4.tcp_congestion_control'
QUEUE = 'net.core.default_qdisc'


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def run(*cmd, capture=False):
    result = subprocess.run(cmd, check=True, timeout=120, text=True,
                            stdout=subprocess.PIPE if capture else None)
    return result.stdout.strip() if capture else None


def owned(path, *, directory=False):
    """Reject redirected and writable control paths before any destructive operation."""
    info = path.lstat()
    expected = stat.S_ISDIR if directory else stat.S_ISREG
    require(expected(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022
            and path.resolve() == path,
            f'Unverified path: {path} (uid={info.st_uid}, mode={info.st_mode:o})')


def account():
    try:
        user = pwd.getpwnam('nodal')
    except KeyError:
        user = None
    try:
        group = grp.getgrnam('nodal')
    except KeyError:
        group = None
    if user:
        require(user.pw_uid > 0 and user.pw_dir == '/nonexistent'
                and user.pw_shell == '/usr/sbin/nologin'
                and group and group.gr_gid == user.pw_gid
                and any(s.startswith('nodal:') for s in Path('/etc/passwd').read_text().splitlines()),
                'The nodal account does not match the local service account.')
    if group:
        require(group.gr_gid > 0 and not (set(group.gr_mem) - {'nodal'})
                and not any(p.pw_gid == group.gr_gid and p.pw_name != 'nodal' for p in pwd.getpwall())
                and any(s.startswith('nodal:') for s in Path('/etc/group').read_text().splitlines()),
                'The nodal group is shared or not local.')
    return user, group


def check_trees(paths):
    for path in paths:
        if os.path.lexists(path):
            require(path.is_dir() and path.resolve() == path, f'Refusing redirected directory: {path}')
    for line in Path('/proc/self/mountinfo').read_text().splitlines():
        mount = Path(line.split()[4])
        require(not any(mount == p or p in mount.parents for p in paths),
                f'Unmount the filesystem at {mount} before purging Nodal.')


def verified_units(directory, units):
    found = []
    for name, ident in units:
        unit = directory / name
        if os.path.lexists(unit):
            owned(unit)
            require(ident in unit.read_bytes(), f'Unrecognized unit: {unit}')
            found.append(unit)
    return found


def geo_units(directory):
    return verified_units(directory, [
        ('nodal-geo-update.timer', b'Unit=nodal-geo-update.service'),
        ('nodal-geo-update.service', b'ExecStart=/usr/local/bin/nodal geo update --yes'),
    ])


def stop_unit(unit):
    run('systemctl', 'stop', unit.name)
    if unit.name != 'nodal-geo-update.service':  # Static oneshot activated by the timer.
        run('systemctl', 'disable', unit.name)
    if unit.name == 'nodal-geo-update.timer':
        run('systemctl', 'clean', '--what=state', unit.name)


def plan():
    owned(APP, directory=True)
    legacy = (APP / '.nodal-monitor').is_file()
    marker = APP / ('.nodal-monitor' if legacy else '.standalone')
    # Older installers used touch. The empty marker can inherit ACL mask bits from
    # /opt. It is never read or executed. Verify its identity inside the trusted dir.
    info = marker.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and info.st_nlink == 1,
            f'Unverified Nodal marker: {marker} (uid={info.st_uid}, mode={info.st_mode:o})')
    paths = [ETC, EXPORT] if legacy else [ETC, RUNTIME, STATE, BACKUPS]
    check_trees([*paths, APP])
    units = []
    if legacy:
        units += [('nodal-export.timer', b'OnUnitActiveSec=30s'),
                  ('nodal-export.service', b'/opt/nodal/export.py ')]
    else:
        units.append(('nodal-tunnel.service', b'ExecStart=/usr/bin/python3 -EsB /opt/nodal/tunnel.py run'))
    units.append(('nodal.service', b'ExecStart=/usr/bin/python3 -EsB /opt/nodal/server.py'))
    found = [] if legacy else geo_units(SYSTEM)
    found += verified_units(SYSTEM, units)
    if not legacy and os.path.lexists(CMD):
        owned(CMD)
        require(b'/opt/nodal/cli.py' in CMD.read_bytes(), 'Unrecognized nodal executable.')
    return legacy, paths, found


def certificates():
    """Delete only Nodal-owned Certbot lineages with a matching saved hook."""
    if not LE.exists():
        return
    owned(LE, directory=True)
    renewal = LE / 'renewal'
    dns = LE / 'nodal-dns'
    if renewal.exists():
        owned(renewal, directory=True)
    if dns.exists():
        owned(dns, directory=True)
    keep = []
    targets = []
    for conf in renewal.glob('*.conf'):
        if conf.is_symlink():
            raise ValueError(f'Check redirected renewal file {conf}')
        text = conf.read_text()
        name = conf.stem
        if (re.fullmatch(r'nodal-(?:panel|clients)-[a-z0-9][a-z0-9.-]*', name)
                and re.search(r'(?m)^[ \t]*(?:renew|deploy)_hook[ \t]*=[ \t]*/usr/local/bin/nodal deploy[ \t]*$', text)):
            owned(conf)
            for key, path in [('archive_dir', LE/'archive'/name), ('cert', LE/'live'/name/'cert.pem'),
                              ('privkey', LE/'live'/name/'privkey.pem'), ('chain', LE/'live'/name/'chain.pem'),
                              ('fullchain', LE/'live'/name/'fullchain.pem')]:
                require(re.search(r'(?m)^' + key + r'[ \t]*=[ \t]*' + re.escape(str(path)) + r'[ \t]*$', text)
                        and path.parent.resolve() == path.parent, f'Check Certbot paths in {conf}')
            require(not (LE/'archive'/name).is_symlink(), f'Check archive for {name}')
            targets.append(name)
        else:
            keep.append(text)
    for name in targets:
        run('certbot', 'delete', '--cert-name', name, '--non-interactive')
    for path in dns.glob('*.ini'):
        if re.fullmatch('[a-f0-9]{64}', path.stem) and not any(str(path) in text for text in keep):
            owned(path)
            if path.read_bytes().strip().startswith(b'dns_cloudflare_api_token = '):
                path.unlink()
    if dns.exists() and not any(dns.iterdir()):
        dns.rmdir()


def firewall():
    if not shutil.which('ufw'):
        return
    rules = run('ufw', 'status', 'numbered', capture=True)
    for line in rules.splitlines():
        match = re.fullmatch(r'\[\s*\d+\]\s+(\d+)/tcp\s+ALLOW IN\s+(Anywhere|[0-9./]+)\s+'
                             r'#\s*Nodal-\1-([0-9./]+)\s*', line.strip())
        if not match:
            continue
        port, label, source = match.groups()
        if not 1 <= int(port) <= 65535 or source != ('0.0.0.0/0' if label == 'Anywhere' else label):
            continue
        ipaddress.IPv4Network(source)
        sockets = run('ss', '-H', '-ltnp', capture=True)
        if any('"sshd"' in s and s.split()[3].endswith(':' + port) for s in sockets.splitlines()):
            print('Preserved SSH listener on', port)
            continue
        run('ufw', 'delete', 'allow', 'proto', 'tcp', 'from', source, 'to', '0.0.0.0/0',
            'port', port, 'comment', f'Nodal-{port}-{source}')


def undo_bbr():
    if not os.path.lexists(BBR):
        return
    owned(BBR)
    old = json.loads(BBR.read_bytes())
    target = {TCP: 'bbr', QUEUE: 'fq'}
    require(isinstance(old, dict) and old.keys() == target.keys()
            and all(isinstance(v, str) and re.fullmatch('[a-z0-9_-]{1,32}', v) for v in old.values()),
            'Unrecognized Nodal BBR recovery file.')
    if all(run('sysctl', '-n', k, capture=True) == v for k, v in target.items()):
        for key in target:
            run('sysctl', '-w', f'{key}={old[key]}')
    BBR.unlink()


def purge(confirmed):
    require(confirmed, 'Full removal permanently deletes clients, PIN, keys and backups. Pass --yes to confirm.')
    require(os.geteuid() == 0 and sys.platform == 'linux', 'Use sudo on the Ubuntu host.')
    os.environ.update(PATH='/usr/sbin:/usr/bin:/sbin:/bin:/usr/local/bin:/snap/bin', LC_ALL='C')
    require(shutil.rmtree.avoids_symlink_attacks, 'This host lacks safe directory removal.')
    legacy, paths, units = plan()
    user, group = account()
    with contextlib.ExitStack() as stack:
        for directory in (APP, ETC):
            if directory.exists():
                fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
                stack.callback(os.close, fd)
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if not legacy:
            certificates()
            firewall()
            undo_bbr()
        for unit in units:
            stop_unit(unit)
            # Also works from the standalone cleanup script under python -I.
            if unit.name=='nodal-tunnel.service' and Path('/usr/bin/podman').exists():
                run('/usr/bin/podman','image','rm','--ignore','localhost/nodal-gateway:0.9.0')
        check_trees([*paths, APP])
        if user:
            run('userdel', 'nodal')
        if group:
            try:
                grp.getgrnam('nodal')
            except KeyError:
                pass  # userdel already removed the private group
            else:
                run('groupdel', 'nodal')
        for unit in units:
            unit.unlink()
        run('systemctl', 'daemon-reload')
        if not legacy:
            CMD.unlink(missing_ok=True)
        for path in [*paths, APP]:
            if path.exists():
                shutil.rmtree(path)
    print('Nodal purged. A fresh install will ask for a new PIN.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Permanently remove Nodal, its credentials, clients and backups.')
    parser.add_argument('--yes', action='store_true', help='Confirm irreversible removal')
    try:
        purge(parser.parse_args().yes)
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        sys.exit(f'Nodal purge incomplete: {exc}')

"""Verified V2Fly release downloads and read-only update status for Nodal."""
import hashlib
import http.client
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

SOURCES = {'geoip': ('geoip', 'geoip.dat'), 'geosite': ('domain-list-community', 'dlc.dat')}
MAX_DATABASE = 64 * 1024 * 1024
TIMER = 'nodal-geo-update.timer'
TIMER_LINK = Path('/etc/systemd/system/timers.target.wants') / TIMER
STATUS_FILE = Path('/opt/nodal/geo-updates.json')


def status():
    """Read root-owned state without spawning systemctl from the web service."""
    result = dict(enabled=TIMER_LINK.is_symlink(), lastSuccess=0)
    try:
        record = json.loads(STATUS_FILE.read_bytes())
        stamp = record.get('lastSuccess') if isinstance(record, dict) else None
        if type(stamp) is int and 0 < stamp < 253402300800000:
            result['lastSuccess'] = stamp
    except (OSError, ValueError, RecursionError):
        pass
    return result


def _get(host, path, limit):
    """Accept one HTTPS redirect from a release to GitHub's asset storage only."""
    for hop in range(2):
        connection = http.client.HTTPSConnection(host, timeout=25)
        try:
            connection.request('GET', path, headers={'User-Agent': 'Nodal-Geo-Updater'})
            response = connection.getresponse()
            if response.status in (301, 302, 303, 307, 308):
                target = urlsplit(response.getheader('Location', ''))
                if (hop or host != 'github.com' or target.scheme != 'https' or target.fragment
                        or target.netloc not in ('release-assets.githubusercontent.com', 'objects.githubusercontent.com')):
                    raise ValueError('Unexpected GitHub download redirect.')
                host = target.netloc
                path = target.path + ('?' + target.query if target.query else '')
                continue
            if response.status != 200:
                raise ValueError(f'GitHub returned HTTP {response.status} while checking routing data.')
            size = response.getheader('Content-Length')
            if size is not None and (not size.isdecimal() or int(size) > limit):
                raise ValueError('Unexpected GitHub response size.')
            data = response.read(limit + 1)
            if not data or len(data) > limit or (size is not None and len(data) != int(size)):
                raise ValueError('Incomplete or oversized GitHub response.')
            return data
        finally:
            connection.close()


def fetch(kind, installed=None):
    """Pin the exact immutable release before downloading. Never follow a moving latest URL."""
    repo, filename = SOURCES[kind]
    release = json.loads(_get('api.github.com', f'/repos/v2fly/{repo}/releases/latest', 1024 * 1024))
    if (not isinstance(release, dict) or release.get('immutable') is not True
            or release.get('draft') is not False or release.get('prerelease') is not False
            or not isinstance(release.get('tag_name'), str)
            or not re.fullmatch(r'[0-9]{12}(?:[0-9]{2})?', release['tag_name'])
            or not isinstance(release.get('assets'), list)):
        raise ValueError(f'Expected an immutable, published V2Fly {kind} release.')
    path = f"/v2fly/{repo}/releases/download/{release['tag_name']}/{filename}"
    assets = [a for a in release['assets'] if isinstance(a, dict) and a.get('name') == filename]
    if (len(assets) != 1 or assets[0].get('state') != 'uploaded'
            or assets[0].get('browser_download_url') != 'https://github.com' + path):
        raise ValueError(f'Expected one official {filename} release asset.')
    size, digest = assets[0].get('size'), assets[0].get('digest')
    if type(size) is not int or not 0 < size <= MAX_DATABASE:
        raise ValueError(f'Invalid advertised size for {filename}.')
    if not isinstance(digest, str) or not re.fullmatch(r'sha256:[a-f0-9]{64}', digest):
        raise ValueError(f'Missing or invalid SHA-256 for {filename}.')
    if installed and len(installed) == size and hashlib.sha256(installed).hexdigest() == digest[7:]:
        return None
    data = _get('github.com', path, size)
    if len(data) != size or hashlib.sha256(data).hexdigest() != digest[7:]:
        raise ValueError(f'Size or SHA-256 mismatch for {filename}.')
    return data

"""One-shot, in-memory Cloudflare trace checks for the host and local WARP proxy."""
from concurrent.futures import ThreadPoolExecutor
import ipaddress
import re
import selectors
import subprocess
import time


HOST = '127.0.0.1'
PORT = 40000
PROXY = f'socks5://{HOST}:{PORT}'
_TRACE = 'https://www.cloudflare.com/cdn-cgi/trace'
_MAX_BODY = 4096
_TIMEOUT = 5


def _trace(via_proxy):
    # Disable curl startup files and inherited proxies, CA overrides and TLS logs.
    command = ['/usr/bin/curl', '-q', '--silent', '--fail', '--proto', '=https',
               '--max-redirs', '0', '--connect-timeout', '3', '--max-time', '4',
               '--max-filesize', str(_MAX_BODY), '--noproxy', '',
               '--proxy', PROXY if via_proxy else '',
               '--write-out', '\n%{http_code} %{time_total}', _TRACE]
    # Jammy's curl cannot enforce --max-filesize for unknown-length responses.
    # Bound the pipe independently, allowing room for curl's status and timing.
    limit = _MAX_BODY + 32
    deadline = time.monotonic() + _TIMEOUT
    data = bytearray()
    with selectors.DefaultSelector() as events, subprocess.Popen(
            command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, env={}, bufsize=0) as child:
        try:
            events.register(child.stdout, selectors.EVENT_READ)
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not events.select(remaining):
                    raise TimeoutError
                chunk = child.stdout.read(limit + 1 - len(data))
                if not chunk:
                    break
                data.extend(chunk)
                if len(data) > limit:
                    raise ValueError
            if child.wait(timeout=deadline - time.monotonic()) != 0:
                raise ValueError
        finally:
            if child.poll() is None:
                child.kill()
    return bytes(data)


def probe(via_proxy: bool):
    """Return a validated trace. A reachable proxy can still report WARP off."""
    try:
        if type(via_proxy) is not bool:
            raise ValueError
        body, _, status = _trace(via_proxy).rpartition(b'\n')
        if len(body) > _MAX_BODY or not re.fullmatch(rb'200 [0-9]\.[0-9]{6}', status):
            raise ValueError
        fields = {}
        for line in body.decode('ascii').replace('\r\n', '\n').removesuffix('\n').split('\n'):
            key, sep, value = line.partition('=')
            if (not sep or key in fields or not re.fullmatch('[a-z][a-z0-9_]*', key)
                    or not value.isprintable()):
                raise ValueError
            fields[key] = value
        if ('%' in fields['ip'] or not re.fullmatch('[A-Z]{2}', fields['loc'])
                or fields['warp'] not in ('off', 'on', 'plus')):
            raise ValueError
        return dict(ok=True, ms=round(float(status[4:]) * 1000),
                    ip=str(ipaddress.ip_address(fields['ip'])), country=fields['loc'],
                    warp=fields['warp'] in ('on', 'plus'))
    except (OSError, subprocess.SubprocessError, ValueError, KeyError):
        return dict(ok=False, ms=None, ip='', country='', warp=False)


def compare():
    """Check both paths concurrently, with no retry or fallback between paths."""
    with ThreadPoolExecutor(max_workers=1) as pool:
        proxied = pool.submit(probe, True)
        return dict(direct=probe(False), warp=proxied.result())

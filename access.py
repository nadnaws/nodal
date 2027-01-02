"""Shared validation for Nodal listeners and TLS identities."""
import ipaddress
import re
import ssl
from pathlib import Path

VERSION = '0.8.6'
DEFAULT_PANEL = 54321
PRIVATE = 8765
STATS = 18765
TLS_NAMES = ('fullchain.pem','privkey.pem')


def domain_name(value):
    value=value.strip().lower().removesuffix('.')
    parts=value.split('.')
    if (len(value)>253 or len(parts)<2 or parts[-1].isdigit() or
            not all(re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?',p) for p in parts)):
        raise ValueError('Use a DNS hostname, for example console.example.org. Omit URLs and ports.')
    return value


def port_number(value, optional=False, *, inbound=False):
    if not re.fullmatch('[0-9]{1,5}',str(value)):
        raise ValueError('Enter a numeric TCP port.')
    port=int(value)
    if not port and optional:
        return 0
    minimum=1 if inbound else 1024
    if not minimum<=port<=65535 or port in (PRIVATE,STATS):
        raise ValueError(f'Choose {minimum}–65535, excluding 8765 and 18765.')
    return port


def allowed_networks(text):
    # Only the explicit keyword enables all sources. Empty/invalid settings fail closed.
    if text.strip().lower() == 'any':
        return (ipaddress.IPv4Network('0.0.0.0/0'),)
    result=[]
    for part in text.split(','):
        try:
            net=ipaddress.IPv4Network(part.strip(),strict=True)
        except ValueError:
            raise ValueError('Use comma-separated IPv4 addresses or CIDR networks such as 192.0.2.0/24.') from None
        if net.prefixlen<8 or net.network_address.is_unspecified or net.is_multicast:
            raise ValueError('Use specific admin addresses or networks of /8 or narrower. Use any alone to accept all IPv4 addresses.')
        if net not in result:
            result.append(net)
    return tuple(result)


def tls_context(folder):
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version=ssl.TLSVersion.TLSv1_2
    ctx.set_alpn_protocols(['http/1.1'])
    ctx.load_cert_chain(*(Path(folder)/name for name in TLS_NAMES),password='')
    return ctx


def panel_path(slug):
    if not slug:
        return '/'
    if not re.fullmatch(r'[a-zA-Z0-9_-]{8,48}',slug):
        raise ValueError('Use 8–48 letters, numbers, underscores or hyphens in the web base path.')
    return f'/{slug}/'

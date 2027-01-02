"""Local, root-only onboarding and WARP controls. No HTTP route or stored admin token."""
import json
import os
import pwd
import socket
import socketserver
import struct
import subprocess
from pathlib import Path

from access import port_number
from engine import Invalid
from routing import WARP_MAX_STREAMS

PATH = Path('/run/nodal/setup.sock')


def peer_uid(connection):
    return struct.unpack('3i', connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED,
                                                    struct.calcsize('3i')))[1]


def provision(store, port):
    with store.lock:
        if store.data['items']:
            raise ValueError('An inbound already exists. Open Inbounds to manage or share it.')
        if not store.domain or store.data.get('paused') or not store.core.running():
            raise ValueError('Configure client TLS and start Xray before creating a profile.')
        created = store.change(dict(action='quick-create', confirmed=True, revision=store.data['revision'],
                                    name='VLESS', port=port_number(port, inbound=True), protocol='vless', network='tcp',
                                    vision=True, clientName='First client'))
        # Share through the existing profile generator, only after the transaction succeeded.
        shared = store.share(dict(id=created['id'], client=created['client']))
        return {'link': shared['link'], 'port': created['port']}


def set_warp_max(store, maximum):
    with store.lock:
        routes = store.data.get('routing', {})
        if not any(item['protocol']=='warp' for item in routes.get('outbounds', [])):
            raise ValueError('Configure the WARP outbound in Routing first.')
        settings = routes.get('warpSettings', {})
        if settings.get('mode')=='tunnel':
            raise ValueError('Stream limits apply to Local proxy mode only.')
        base = settings.get('limit', 32)
        if type(maximum) is not int or not base <= maximum <= WARP_MAX_STREAMS:
            raise ValueError(f'Choose a WARP maximum from {base} to {WARP_MAX_STREAMS}.')
        if settings.get('burstLimit') != maximum:
            updated = dict(routes, warpSettings=dict(settings, burstLimit=maximum))
            store.change(dict(action='routing', confirmed=True, revision=store.data['revision'], routing=updated))
        return dict(limit=base, burstLimit=maximum)


class Handler(socketserver.StreamRequestHandler):
    timeout = 4
    def handle(self):
        try:
            request = self.rfile.readline(16)
            if request.startswith(b'warp-max ') and request.endswith(b'\n') and request[9:-1].isdigit():
                response = set_warp_max(self.server.store, int(request[9:-1]))
                self.server.activity.record('warp-max')
            elif request == b'warp-stats\n':
                core = self.server.store.core
                guard = core.warp_guard
                response = {'warpGuard': guard.snapshot() if guard and core.running() else None}
            else:
                if not request.endswith(b'\n') or not request[:-1].isdigit():
                    raise ValueError('Expected a TCP port.')
                response = provision(self.server.store, int(request))
                self.server.activity.record('setup-first-client')
        except (ValueError, Invalid) as exc:
            response = {'error': str(exc)}
        except (OSError, subprocess.SubprocessError):
            response = {'error': 'Check Xray and the service journal.'}
        self.wfile.write(json.dumps(response).encode() + b'\n')


class SetupServer(socketserver.UnixStreamServer):
    def __init__(self, store, activity, path=PATH):
        self.store = store
        self.activity = activity
        path.unlink(missing_ok=True)
        super().__init__(str(path), Handler)
        os.chmod(path, 0o600)

    def verify_request(self, request, client_address):
        return peer_uid(request) == 0

    def server_close(self):
        super().server_close()
        Path(self.server_address).unlink(missing_ok=True)


def _request(message, timeout):
    if os.geteuid() != 0:
        raise ValueError('Run this command with sudo.')
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
        conn.settimeout(timeout)
        conn.connect(str(PATH))
        if peer_uid(conn) != pwd.getpwnam('nodal').pw_uid:
            raise ValueError('Unexpected local setup service account.')
        conn.sendall(message + b'\n')
        with conn.makefile('rb') as stream:
            result = json.loads(stream.readline(8192))
        if 'error' in result:
            raise ValueError(result['error'])
        return result


def warp_max(maximum):
    if type(maximum) is not int or not 4 <= maximum <= WARP_MAX_STREAMS:
        raise ValueError(f'Use sudo nodal warp max NUMBER with a value from 4 to {WARP_MAX_STREAMS}.')
    result = _request(f'warp-max {maximum}'.encode(), 25)
    if result.get('burstLimit') != maximum or type(result.get('limit')) is not int:
        raise ValueError('Check the WARP maximum in the panel.')
    return result['limit']


def warp_stats():
    return _request(b'warp-stats', 3)['warpGuard']


def first_vless(port=8443):
    result = _request(str(port_number(port, inbound=True)).encode(), 25)
    if not result.get('link','').startswith('vless://') or not result['link'].isascii() or not result['link'].isprintable():
        raise ValueError('Check the new profile in the panel.')
    return result

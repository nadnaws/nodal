"""One local, root-only onboarding operation. No HTTP route or stored admin token."""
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


class Handler(socketserver.StreamRequestHandler):
    timeout = 4
    def handle(self):
        try:
            request = self.rfile.readline(16)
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


def first_vless(port=8443):
    if os.geteuid() != 0:
        raise ValueError('Run sudo nodal setup.')
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
        conn.settimeout(25)
        conn.connect(str(PATH))
        if peer_uid(conn) != pwd.getpwnam('nodal').pw_uid:
            raise ValueError('Unexpected local setup service account.')
        conn.sendall(str(port_number(port, inbound=True)).encode() + b'\n')
        with conn.makefile('rb') as stream:
            result = json.loads(stream.readline(8192))
        if 'error' in result:
            raise ValueError(result['error'])
        if not result.get('link','').startswith('vless://') or not result['link'].isascii() or not result['link'].isprintable():
            raise ValueError('Check the new profile in the panel.')
        return result

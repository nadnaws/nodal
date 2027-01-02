"""Exercise real image, private networking and shaping without enrollment."""
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import tunnel

CHECK = """
import json, socket, subprocess
import gateway, tunnel
from pathlib import Path
tunnel._client()
assert gateway.in_container()
assert not Path('/etc/nodal/tunnel/xray/client.key').exists()
subprocess.run(['warp-cli','--version'],check=True)
subprocess.run(['warp-cli','mode','--help'],check=True)
subprocess.run(['dbus-daemon','--system','--fork'],check=True)
with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
    sock.settimeout(10)
    sock.bind(('0.0.0.0',51820))
    data,peer=sock.recvfrom(64)
    sock.sendto(data,peer)
subprocess.run(['ip','link','add',gateway.WARP,'type','dummy'],check=True)
subprocess.run(['ip','link','set',gateway.WARP,'up'],check=True)
gateway.setup()
gateway.set_forwarding(True)
gateway.apply_upload(38)
def cake():
    return any(q['kind']=='cake' for q in json.loads(subprocess.check_output(['tc','-j','qdisc','show','dev',gateway.WARP])))
assert cake()
gateway.apply_upload(0)
assert not cake()
gateway.set_forwarding(False)
gateway.Monitor().publish()
"""


def main():
    if not (os.geteuid()==0 and os.getenv('GITHUB_ACTIONS')=='true'
            and os.getenv('NODAL_TEST_RUNNER')=='github-hosted'):
        sys.exit('Requires disposable hosted Ubuntu runner.')
    tunnel.APP=Path(__file__).resolve().parents[1]
    tunnel._build()
    with tempfile.TemporaryDirectory() as tmp:
        tunnel.ROOT=Path(tmp)/'state'
        tunnel.PEER=tunnel.ROOT/'xray'
        tunnel.STATUS=Path(tmp)/'status'/'health.json'
        tunnel.STATUS.parent.mkdir()
        with patch('tunnel.grp.getgrnam',return_value=SimpleNamespace(gr_gid=os.getgid())):
            tunnel._keys()
        assert tunnel.provisioned()
        command=tunnel._command()[:-1]+['--entrypoint=/usr/bin/python3',tunnel.IMAGE,'-B','-c',CHECK]
        with subprocess.Popen(command) as proc:
            try:
                with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
                    sock.settimeout(.5)
                    token=os.urandom(24)
                    for _ in range(50):
                        if proc.poll() is not None:
                            raise RuntimeError('Container stopped before UDP test')
                        sock.sendto(token,('127.0.0.1',40001))
                        try:
                            assert sock.recv(64)==token
                            break
                        except socket.timeout:
                            continue
                    else:
                        raise RuntimeError('Container UDP publish failed')
                assert proc.wait(30)==0
                assert tunnel.STATUS.exists() and not tunnel.status()['ready']
            finally:
                if proc.poll() is None:
                    proc.terminate()
        print('PASS: isolated container, signed client, loopback UDP, WireGuard, firewall, CAKE and status')


if __name__=='__main__':
    main()

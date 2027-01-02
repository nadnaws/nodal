"""Produce a self-extracting Bash installer from the pinned Git tree."""
import base64
import gzip
import hashlib
import io
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMMIT = subprocess.check_output(['git','rev-parse','--verify','HEAD'],cwd=ROOT,text=True).strip()
FILES = ('README.md', 'install.sh', 'prerequisites.sh', 'nodal', 'control.py', 'purge.py', 'hostmenu.py', 'terminal_ui.py', 'hotcore.py', 'telemetry.py', 'diagnostics.py', 'health.py', 'dashboard.py', 'quality.py', 'warp.py', 'warp_guard.py', 'gateway.py', 'tunnel.py', 'warp_setup.py', 'sticky.py', 'compatibility.py', 'revisions.py', 'geo_updates.py', 'access.py', 'routing.py', 'cli.py', 'configure-tls.sh', 'engine.py', 'metrics.py',
         'qrcodegen.py', 'server.py', 'web/app.js', 'web/index.html', 'web/style.css',
         'dist/LICENSE-Xray', 'dist/xray-amd64', 'dist/xray-arm64', 'systemd/nodal.service',
         'systemd/nodal-geo-update.service', 'systemd/nodal-geo-update.timer')

HEADER = r'''#!/usr/bin/env bash
# Nodal Standalone 0.9.0 | @COMMIT@
set -euo pipefail
umask 077
case "${1:-}" in
    ""|--verify-only) ;;
    *) echo 'Usage: bash nodal-install.sh [--verify-only]' >&2; exit 2 ;;
esac
work=$(mktemp -d)
complete=0
cleanup() {
    rc=$?
    rm -rf -- "$work"
    if [[ $complete != 1 && $rc == 0 ]]; then
        echo 'Installer interrupted. Retry the download.' >&2
        exit 1
    fi
    exit "$rc"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP
echo 'Nodal 0.9.0 · Checking package…'
decode_payload() {
base64 -d > "$work/nodal.tar.gz" <<'NODAL_PACKAGE'
'''

FOOTER = r'''NODAL_PACKAGE
}
decode_payload
printf '%s  %s\n' '@SHA@' "$work/nodal.tar.gz" | sha256sum --check --status - || {
    echo 'Nodal archive is incomplete or corrupted. Nothing installed.' >&2
    exit 1
}
mkdir "$work/app"
tar -xzf "$work/nodal.tar.gz" -C "$work/app"
cd "$work/app"
bash -n install.sh
bash -n prerequisites.sh
sh -n nodal
bash -n configure-tls.sh
if [[ ${1:-} == --verify-only ]]; then
    echo 'Nodal 0.9.0 · Package verified. No installation requested.'
    complete=1
    exit 0
fi
[[ -d /run/systemd/system && -e /proc/net/dev ]] || {
    echo 'Run this installer on an Ubuntu Server host with systemd.' >&2
    exit 1
}
if ! ( : </dev/tty ) 2>/dev/null; then
    echo 'Open an interactive SSH session to set the PIN.' >&2
    exit 1
fi
privilege=()
if (( EUID != 0 )); then
    command -v sudo >/dev/null || { echo 'Run as root or install sudo.' >&2; exit 1; }
    privilege=(sudo)
fi
"${privilege[@]}" bash ./install.sh </dev/tty
echo 'Run sudo nodal for service controls, HTTPS, IP access, certificates and backups.'
complete=1
'''


def build(path):
    # Repack only release files, independent of working copy changes or Git umask.
    raw = subprocess.check_output(['git','archive',COMMIT,'--',*FILES],cwd=ROOT)
    archive = io.BytesIO()
    with tarfile.open(fileobj=io.BytesIO(raw),mode='r:') as src, \
            tarfile.open(fileobj=archive,mode='w:',format=tarfile.USTAR_FORMAT) as dest:
        for name in FILES:
            entry = src.getmember(name)
            if not entry.isfile():
                raise ValueError(name)
            info = tarfile.TarInfo(name)
            info.size = entry.size
            info.mode = 0o755 if entry.mode & 0o111 else 0o644
            dest.addfile(info,src.extractfile(entry))
    payload = gzip.compress(archive.getvalue(),compresslevel=6,mtime=0)
    digest = hashlib.sha256(payload).hexdigest()
    with path.open('wb') as out:
        out.write(HEADER.replace('@COMMIT@',COMMIT).encode())
        # Keep lines moderately long to reduce Bash heredoc parsing overhead.
        for i in range(0,len(payload),3072):
            out.write(base64.b64encode(payload[i:i+3072])+b"\n")
        out.write(FOOTER.replace('@SHA@',digest).encode())
    print(hashlib.sha256(path.read_bytes()).hexdigest(),path)


if __name__=='__main__':
    build(Path(sys.argv[1]))

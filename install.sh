#!/usr/bin/env bash
# Check the bundled executable before preparing packages or replacing the service.
set -euo pipefail
cd "$(dirname "$0")"
export PATH=/usr/sbin:/usr/bin:/sbin:/bin:/usr/local/bin:/snap/bin
umask 077
if (( $# > 1 )) || [[ $# == 1 && $1 != --any-ip ]]; then
  echo 'Usage: sudo bash install.sh [--any-ip]' >&2
  exit 2
fi
[[ $EUID == 0 ]] || { echo 'Run sudo ./install.sh'; exit 1; }
[[ -d /run/systemd/system && -e /proc/net/dev ]] || { echo 'Use an Ubuntu Server host with systemd.'; exit 1; }
[[ $(systemctl --version | awk 'NR==1{print $2}') -ge 249 ]] || { echo 'systemd 249 or newer required.'; exit 1; }
if [[ -e /usr/local/bin/nodal || -L /usr/local/bin/nodal ]]; then
  [[ -f /opt/nodal/.standalone && -f /opt/nodal/cli.py && ! -L /usr/local/bin/nodal ]] || {
    echo 'Existing /usr/local/bin/nodal command. Move it before installing.' >&2; exit 1
  }
fi
case "$(uname -m)" in
  x86_64) cpu=amd64; sha=e87bce586acdb9136aa5b1f1d9c8db9f1ea1d145b6d86368c7f6f662f9f6a66d ;;
  aarch64|arm64) cpu=arm64; sha=c2d1e66a130556d32089adcf38202fcb6f9027e41fb456cc2cda9a5fabdc093a ;;
  *) echo 'Supported CPUs are AMD64 and ARM64.'; exit 1 ;;
esac
if [[ ! -f /opt/nodal/.standalone ]]; then
  for file in /opt/nodal /etc/nodal /var/lib/nodal /run/nodal /etc/systemd/system/nodal.service \
              /etc/systemd/system/nodal-geo-update.{service,timer} /etc/systemd/system/timers.target.wants/nodal-geo-update.timer; do
    if [[ -e $file || -L $file ]]; then echo "Existing path $file. Use a fresh host or back up and relocate the old installation first."; exit 1; fi
  done
  if getent passwd nodal >/dev/null || getent group nodal >/dev/null; then echo 'Account name nodal is in use.'; exit 1; fi
fi
printf '%s  %s\n' "$sha" "dist/xray-$cpu" | sha256sum --check -
/bin/bash ./prerequisites.sh
# Optional acceleration. Keep upgrades working with only the bundled CLI on
# minimal images or releases where the distribution package is unavailable.
if /usr/bin/python3 -IsB -c 'import sys; sys.exit(sys.version_info < (3,11))' &&
   ! /usr/bin/python3 -IsB -c 'import grpc, google.protobuf' 2>/dev/null; then
  if command -v apt-get >/dev/null && apt-cache policy python3-grpcio | grep -E 'Candidate: [0-9]' >/dev/null; then
    DEBIAN_FRONTEND=noninteractive apt-get -o DPkg::Lock::Timeout=120 install --no-install-recommends -y python3-grpcio python3-protobuf ||
      echo 'Optional gRPC package unavailable. Using the bundled Xray statistics command.' >&2
  fi
fi
if [[ ! -f /opt/nodal/.standalone ]]; then
  /usr/bin/python3 -IsB -c 'import socket
for port in (8765,):
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        s.bind(("127.0.0.1",port))
        s.listen(1)'
fi
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
/usr/bin/python3 -EsB -c 'import purge,terminal_ui,hostmenu,control,server,engine,metrics,qrcodegen,routing,access,diagnostics,health,sticky,compatibility,revisions,geo_updates,cli
purge.geo_units(purge.SYSTEM)'
if [[ ! -f /etc/nodal/pin ]]; then
  export NODAL_INITIAL_SETUP=1
  /usr/bin/python3 -EsB -c "import cli; cli.banner('Panel Account Setup')"
  CREDENTIALS_DIRECTORY="$tmp" /usr/bin/python3 -EsB server.py set-pin
fi
install -d -m 0755 /opt/nodal /opt/nodal/web
install -m 0600 /dev/null /opt/nodal/.standalone
if ! getent passwd nodal >/dev/null; then
  useradd --system --user-group --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin nodal
fi
install -d -m 0750 -g nodal /etc/nodal /etc/nodal/tls /etc/nodal/panel-tls
if [[ -f $tmp/pin ]]; then install -m 0600 "$tmp/pin" /etc/nodal/pin; fi
if [[ ! -f /etc/nodal/nodal.conf ]]; then
  printf 'NODAL_DOMAIN=\nNODAL_SUB_PORT=0\nNODAL_PUBLIC=0\nNODAL_PANEL_DOMAIN=\nNODAL_PANEL_PORT=0\nNODAL_PANEL_ALLOW=\n' >/etc/nodal/nodal.conf
fi
chown root:root /etc/nodal/nodal.conf /etc/nodal/pin
chmod 0600 /etc/nodal/nodal.conf /etc/nodal/pin
[[ -d /usr/local/bin ]] || install -d -m 0755 /usr/local/bin
install -m 0755 nodal /usr/local/bin/nodal
install -m 0755 prerequisites.sh /opt/nodal/prerequisites.sh
install -m 0755 configure-tls.sh /opt/nodal/configure-tls.sh
install -m 0644 purge.py hotcore.py telemetry.py terminal_ui.py hostmenu.py control.py access.py routing.py diagnostics.py health.py dashboard.py quality.py warp.py warp_guard.py warp_setup.py gateway.py tunnel.py sticky.py compatibility.py revisions.py geo_updates.py cli.py server.py engine.py metrics.py qrcodegen.py /opt/nodal/
install -m 0644 web/index.html web/app.js web/style.css /opt/nodal/web/
install -m 0755 "dist/xray-$cpu" /opt/nodal/xray.next
mv -f /opt/nodal/xray.next /opt/nodal/xray
install -m 0644 dist/LICENSE-Xray /opt/nodal/LICENSE-Xray
fresh_unit=0
[[ -e /etc/systemd/system/nodal.service ]] || fresh_unit=1
install -m 0644 systemd/nodal.service systemd/nodal-geo-update.{timer,service} /etc/systemd/system/
systemctl daemon-reload
if [[ $fresh_unit == 1 ]]; then systemctl enable nodal.service; fi
systemctl restart nodal.service
for n in {1..15}; do
  if systemctl is-active --quiet nodal.service && /usr/bin/python3 -IsB -c 'import http.client
c=http.client.HTTPConnection("127.0.0.1",8765,timeout=1)
c.request("GET","/")
r=c.getresponse()
assert r.status==200 and b"Nodal" in r.read()
c.request("GET","/api/inbounds")
assert c.getresponse().status==401' 2>/dev/null && { /usr/bin/python3 -IsB -c 'import json; raise SystemExit(0 if json.load(open("/var/lib/nodal/state.json")).get("paused") else 1)' 2>/dev/null || /opt/nodal/xray api statsquery --server=unix:///run/nodal/xray.sock -timeout 1 >/dev/null 2>&1; }; then
    if [[ -t 0 && -t 1 && ${NODAL_SKIP_SETUP:-0} != 1 ]]; then
      NODAL_INSTALL_SUMMARY=1 /usr/local/bin/nodal setup "$@"
    else
      echo 'Nodal is ready. Private console on this server at http://127.0.0.1:8765/'
      echo 'Use sudo nodal setup for HTTPS and clients or sudo nodal for the menu.'
    fi
    exit 0
  fi
  sleep 1
done
echo 'Startup check failed. Expected the console on 127.0.0.1:8765 and engine statistics on /run/nodal/xray.sock.' >&2
systemctl show nodal.service -p ActiveState -p SubState -p ExecMainStatus --no-pager >&2 || true
journalctl -u nodal.service -b -n 12 --no-pager -o cat >&2 || true
exit 1

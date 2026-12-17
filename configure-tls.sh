#!/usr/bin/env bash
# Explicitly provision an existing certificate and choose listener visibility.
set -euo pipefail
umask 077
[[ $EUID == 0 && -f /opt/nodal/.standalone && $# == 5 ]] || {
  echo 'Usage after install: sudo ./configure-tls.sh DOMAIN FULLCHAIN KEY SUB_PORT_OR_0 local|public'; exit 1;
}
domain=$1
[[ $domain =~ ^[a-zA-Z0-9.-]+$ && $4 =~ ^[0-9]{1,5}$ ]] || { echo 'Invalid domain or port'; exit 1; }
port=$((10#$4))
(( port==0 || (port>=1024 && port<=65535 && port!=8765 && port!=18765) )) || exit 1
case "$5" in local) public=0 ;; public) public=1 ;; *) exit 1 ;; esac
openssl x509 -in "$2" -noout -checkend 0
openssl x509 -in "$2" -noout -checkhost "$domain" | grep -F 'does match certificate' >/dev/null
/usr/bin/python3 -IsB - "$2" "$3" "$port" "$domain" <<'PY'
import json, pathlib, ssl, sys
ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER).load_cert_chain(sys.argv[1],sys.argv[2],password='')
assert len(sys.argv[4]) <= 253 and all(1<=len(part)<=63 and not part.startswith('-') and not part.endswith('-') for part in sys.argv[4].split('.'))
state=pathlib.Path('/var/lib/nodal/state.json')
if state.exists():
    assert all(row['port']!=int(sys.argv[3]) for row in json.loads(state.read_bytes())['items']), 'Port already in use by an inbound'
PY
install -m 0640 -g nodal "$2" /etc/nodal/tls/fullchain.pem
install -m 0640 -g nodal "$3" /etc/nodal/tls/privkey.pem
printf 'NODAL_DOMAIN=%s\nNODAL_SUB_PORT=%s\nNODAL_PUBLIC=%s\n' "$domain" "$port" "$public" >/etc/nodal/nodal.conf
systemctl restart nodal.service

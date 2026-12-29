#!/usr/bin/env bash
# Install missing runtime packages before PIN setup, or repair a missing menu dependency.
set -euo pipefail

is_ubuntu() { grep -Eq '^ID="?ubuntu"?$' /etc/os-release; }
has_trust_store() { [[ -s /etc/ssl/certs/ca-certificates.crt ]]; }
check_python() {
  /usr/bin/python3 -IsB -c 'import sys,ssl,hashlib; sys.exit(0 if sys.version_info >= (3,10) and hasattr(hashlib,"scrypt") else "Nodal needs Python 3.10+ with scrypt and TLS.")'
}

install_packages() {
  apt-get -o DPkg::Lock::Timeout=120 install --no-install-recommends -y "$@"
}

ensure_runtime() {
  local -a packages=()
  local want_certbot=0
  [[ -x /usr/bin/python3 ]] || packages+=(python3)
  [[ -x /usr/bin/curl ]] || packages+=(curl)
  command -v openssl >/dev/null || packages+=(openssl)
  has_trust_store || packages+=(ca-certificates)
  command -v certbot >/dev/null || want_certbot=1
  if (( ${#packages[@]} || want_certbot )); then
    echo 'Preparing Nodal and certificate tools…'
    command -v apt-get >/dev/null || { echo 'This installer needs Ubuntu with APT.' >&2; return 1; }
    apt-get -o Acquire::Retries=3 update
    if (( want_certbot )); then
      if ! apt-cache policy certbot | grep -E 'Candidate: [0-9]' >/dev/null; then
        if ! is_ubuntu; then
          echo 'Certbot is unavailable. Check APT repositories for this distribution.' >&2
          return 1
        fi
        echo 'Certbot is unavailable in the current package lists. Enabling Ubuntu Universe…'
        command -v add-apt-repository >/dev/null || install_packages software-properties-common
        add-apt-repository -y -n universe
        apt-get -o Acquire::Retries=3 update
      fi
      packages+=(certbot)
    fi
    install_packages "${packages[@]}"
  fi
  check_python
  openssl version >/dev/null
  has_trust_store || { echo 'The Ubuntu CA trust store is empty.' >&2; return 1; }
  certbot --version
  # Use the distribution timer only for the distribution installation.
  if [[ $(command -v certbot) == /usr/bin/certbot ]]; then
    systemctl enable --now certbot.timer
    systemctl is-active --quiet certbot.timer
  fi
}

if [[ ${BASH_SOURCE[0]} == "$0" ]]; then
  [[ $EUID == 0 ]] || { echo 'Run with sudo.' >&2; exit 1; }
  export PATH=/usr/sbin:/usr/bin:/sbin:/bin:/usr/local/bin:/snap/bin
  export DEBIAN_FRONTEND=noninteractive LC_ALL=C
  umask 022
  ensure_runtime
fi

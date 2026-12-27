#!/usr/bin/env bash
# Download one clean Nodal checkout, then hand the terminal to the interactive installer.
nodal_install_main() (
  set -euo pipefail
  umask 077
  if (( $# > 1 )) || [[ $# == 1 && $1 != --any-ip ]]; then
    echo 'Usage: bash get.sh [--any-ip]' >&2
    exit 2
  fi
  if ! ( : </dev/tty ) 2>/dev/null; then
    echo 'Open an interactive SSH session for PIN and TLS setup.' >&2
    exit 1
  fi
  local tmp
  local -a elevate=()
  if (( EUID )); then
    command -v sudo >/dev/null || { echo 'Run from a sudo-enabled account.' >&2; exit 1; }
    elevate=(sudo)
  fi
  tmp=$(mktemp -d)
  trap 'rm -rf -- "$tmp"' EXIT
  echo 'Downloading Nodal from the main branch…'
  curl -qfsSL --proto '=https' --proto-redir '=https' --retry 3 \
    'https://codeload.github.com/nadnaws/nodal/tar.gz/refs/heads/main' -o "$tmp/nodal.tar.gz" || {
      echo 'Unable to download Nodal. For a private repository use an authenticated checkout.' >&2
      exit 1
    }
  mkdir "$tmp/source"
  tar -xzf "$tmp/nodal.tar.gz" -C "$tmp/source" --strip-components=1 --no-same-owner
  cd "$tmp/source"
  bash -n install.sh
  "${elevate[@]}" /bin/bash ./install.sh "$@" </dev/tty
)
nodal_install_main "$@"

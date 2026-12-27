#!/bin/sh
# Compatibility entry point for the client and subscription identity.
set -eu
if [ "$#" -ne 5 ]; then
    echo 'Usage: sudo ./configure-tls.sh DOMAIN FULLCHAIN KEY SUB_PORT_OR_0 local|public' >&2
    exit 2
fi
exec /usr/local/bin/nodal clients "$@"

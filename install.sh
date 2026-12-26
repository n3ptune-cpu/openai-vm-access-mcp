#!/bin/bash
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
cd -- "$(dirname -- "$0")"
if [[ ! -x /usr/bin/python3 && ( $# == 0 || $1 == --install ) && $EUID == 0 ]]; then
    apt-get update
    apt-get install -y python3
fi
exec /usr/bin/python3 -I ./manage.py "$@"

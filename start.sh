#!/bin/sh
set -eu
cd "$(dirname "$0")"
umask 077
set -a
. ./config.local
set +a
case "${1:-web}" in
web) exec /usr/bin/python3 web/app.py ;;
raw) exec /usr/bin/python3 server.py ;;
*) exit 2 ;;
esac

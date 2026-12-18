#!/bin/sh
set -eu
cd "$(dirname "$0")"
umask 077
if [ "$(id -u)" = 0 ]; then echo "Run as your normal user"; exit 1; fi
sudo apt-get update
sudo apt-get install -y cups-client poppler-utils python3-flask python3-waitress python3-pypdf python3-pil python3-qrcode python3-cups
[ -f config.local ] || cp config.example config.local
[ -f web/founder_secret.json ] || /usr/bin/python3 web/smartprint_treasury.py
echo 'Check config.local, then run sh start.sh'

#!/usr/bin/env sh
set -e
cd "$(dirname "$0")"
python3 -c 'import pymupdf' >/dev/null 2>&1 || python3 -m pip install -r requirements.txt
exec python3 server.py "$@"


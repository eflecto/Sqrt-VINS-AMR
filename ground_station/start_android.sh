#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
exec python server.py --http-host 127.0.0.1 --udp-host 0.0.0.0

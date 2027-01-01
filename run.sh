#!/bin/bash
# The web app alone: http://127.0.0.1:8100. It needs the gateway, see start.sh
# Your own settings, such as WUNDER_ARTIST, may live in ~/.wunder-tunnel/app.env
set -a; [ -f "$HOME/.wunder-tunnel/app.env" ] && . "$HOME/.wunder-tunnel/app.env"; set +a
cd "$(dirname "$0")" && exec "$HOME/.wunder-tunnel/venv/bin/uvicorn" main:app --host 127.0.0.1 --port "${PORT:-8100}"

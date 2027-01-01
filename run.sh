#!/bin/bash
# The web app alone: http://127.0.0.1:8100. It needs the gateway, see start.sh
cd "$(dirname "$0")" && exec "$HOME/.wunder-tunnel/venv/bin/uvicorn" main:app --host 127.0.0.1 --port "${PORT:-8100}"

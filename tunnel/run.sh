#!/bin/bash
# The model gateway: http://127.0.0.1:4000, not visible from outside. Keys are in ~/.wunder-tunnel/env.
set -euo pipefail
H="$HOME/.wunder-tunnel"
set -a; source "${TUNNEL_ENV:-$H/env}"; set +a
export PATH="$H/venv/bin:$PATH"
export NODE_OPTIONS=--use-bundled-ca   # Homebrew's Node may not find its certificate list
exec litellm --config "$(dirname "$0")/config.yaml" --host 127.0.0.1 --port "${TUNNEL_PORT:-4000}"

#!/bin/bash
# Once: everything outside this folder goes to ~/.wunder-tunnel (packages, keys, databases, memory).
# Needs Python 3.11 to 3.13, Node, git and a running Postgres.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; H="$HOME/.wunder-tunnel"; MIND=1b42813
mkdir -p "$H/klava-mind" && chmod 700 "$H"
"${PYTHON:-python3}" -m venv "$H/venv"
"$H/venv/bin/pip" install -q -r "$HERE/requirements.txt"

# the database client of the gateway
SCHEMA="$("$H/venv/bin/python" -c 'import litellm, pathlib; print(pathlib.Path(litellm.__file__).parent / "proxy/schema.prisma")')"
PATH="$H/venv/bin:$PATH" NODE_OPTIONS=--use-bundled-ca prisma generate --schema "$SCHEMA"
createdb wunder_tunnel 2>/dev/null || echo "database wunder_tunnel is already there"
createdb wunder_tunnel_test 2>/dev/null || true

# memory: three modules of Klava Mind, pinned
if [ ! -d "$H/klava-mind/code" ]; then
  git clone -q https://github.com/klava-labs/klava-mind "$H/klava-mind/code"
  git -C "$H/klava-mind/code" checkout -q "$MIND"
fi

if [ ! -f "$H/env" ]; then
  (umask 077; cat > "$H/env" <<ENV
DATABASE_URL=postgresql://$(whoami)@127.0.0.1:5432/wunder_tunnel
LITELLM_MASTER_KEY=sk-$(openssl rand -hex 24)
LITELLM_SALT_KEY=sk-$(openssl rand -hex 24)
OPENROUTER_API_KEY=
OPENROUTER_API_BASE=https://openrouter.ai/api/v1
ENV
  )
  echo "Put your OpenRouter key into $H/env, then run ./start.sh"
fi

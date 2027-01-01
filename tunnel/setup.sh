#!/bin/bash
# Once after the first start: how many dollars one player may spend a day. Run again to change it.
set -euo pipefail
source "${TUNNEL_ENV:-$HOME/.wunder-tunnel/env}"
URL="http://127.0.0.1:${TUNNEL_PORT:-4000}"
LIMIT="${1:-1}"

post() {
  curl -sf -o /dev/null -X POST "$URL/budget/$1" \
    -H "Authorization: Bearer $LITELLM_MASTER_KEY" -H "Content-Type: application/json" \
    -d "{\"budget_id\": \"player\", \"max_budget\": $LIMIT, \"budget_duration\": \"1d\"}"
}

post new || post update
echo "Limit per player: $LIMIT USD a day"

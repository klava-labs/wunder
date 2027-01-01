#!/bin/bash
# The gateway and Wunder together: http://127.0.0.1:8100. Ctrl-C stops both.
cd "$(dirname "$0")"
up() { curl -sf -o /dev/null --noproxy '*' "$1"; }
up http://127.0.0.1:4000/health/readiness || ./tunnel/run.sh > "$HOME/.wunder-tunnel/log" 2>&1 &
up http://127.0.0.1:8100/api/worlds || ./run.sh &
trap 'kill $(jobs -p) 2>/dev/null' EXIT
until up http://127.0.0.1:8100/api/worlds && up http://127.0.0.1:4000/health/readiness; do sleep 1; done
echo "Wunder: http://127.0.0.1:8100"
wait

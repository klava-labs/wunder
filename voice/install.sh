#!/bin/bash
# Voices on a Mac with Apple Silicon: about 6 GB in ~/.wunder-tunnel/voice
set -e
home="$HOME/.wunder-tunnel/voice"; mkdir -p "$home"
[ "$(uname -m)" = arm64 ] || { echo "Voices need a Mac with Apple Silicon"; exit 1; }
[ -d "$home/venv" ] || "$HOME/.wunder-tunnel/venv/bin/python" -m venv "$home/venv"
"$home/venv/bin/pip" install -q --upgrade pip
"$home/venv/bin/pip" install -q "mlx-audio[tts]==0.6.13" soundfile
for kind in Base CustomVoice; do HF_HOME="$home/hf" "$home/venv/bin/hf" download "mlx-community/Qwen3-TTS-12Hz-1.7B-$kind-4bit" --quiet; done
line="WUNDER_VOICE=\"env HF_HOME=$home/hf HF_HUB_OFFLINE=1 $home/venv/bin/python $(cd "$(dirname "$0")" && pwd)/speak.py\""
grep -q '^WUNDER_VOICE=' "$HOME/.wunder-tunnel/app.env" 2>/dev/null || echo "$line" >> "$HOME/.wunder-tunnel/app.env"
echo "Ready. Restart Wunder"

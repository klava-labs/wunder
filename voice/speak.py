"""Voices for Apple Silicon: Qwen3-TTS on your own machine, free and offline.

Reads jobs from stdin, one JSON per line: {"text", "voice", "mood", "language", "out"}; writes an MP3 to "out" and answers {"seconds"} or {"error"}.
In English the ready voices of the model play the mood. In Russian they have an accent, so the lines are spoken by copies of the native voices from voice/ru.
Leaves by itself after three quiet minutes, because it holds about 2.5 GB of memory."""
import json, os, sys, threading
from pathlib import Path

answers = os.fdopen(os.dup(1), "w"); os.dup2(2, 1)   # libraries like to print, and stdout is for answers
import mlx.core as mx          # noqa: E402
import numpy as np             # noqa: E402
import soundfile as sf         # noqa: E402
from mlx_audio.tts.utils import load_model   # noqa: E402

MODEL = "mlx-community/Qwen3-TTS-12Hz-1.7B-%s-4bit"
READY = {"teller": "aiden", "f_warm": "serena", "f_bright": "vivian", "f_cool": "sohee", "f_old": "ono_anna", "m_young": "dylan", "m_bass": "uncle_fu", "m_dry": "ryan", "m_old": "eric"}
SAMPLES = Path(__file__).parent / "ru"
SAMPLE_TEXT = (SAMPLES / "text.txt").read_text().strip()
mx.set_cache_limit(300_000_000)
model, loaded, samples = None, None, {}


def voices(kind):
    """One model in memory at a time."""
    global model, loaded
    if loaded != kind: model = None; mx.clear_cache(); model = load_model(MODEL % kind); loaded = kind
    return model


def sample(name):
    if name not in samples: samples[name] = mx.array(sf.read(SAMPLES / f"{name}.mp3", dtype="float32")[0])
    return samples[name]


def speak(job):
    room = int(len(job["text"]) * 1.6) + 40   # 12 tokens make a second: a line cannot run away
    if job["language"] == "Russian":
        parts = voices("Base").generate(text=job["text"].replace("\n", " "), ref_audio=sample(job["voice"]), ref_text=SAMPLE_TEXT, lang_code="Russian", max_tokens=room, temperature=0.8)
    else: parts = voices("CustomVoice").generate_custom_voice(text=job["text"], speaker=READY[job["voice"]], language=job["language"], instruct=job["mood"] or None, max_tokens=room)
    parts = list(parts); sound, rate = np.concatenate([np.array(p.audio) for p in parts]), parts[0].sample_rate
    loud = np.flatnonzero(np.abs(sound) > 0.012)
    sound = sound[max(0, loud[0] - rate // 20): loud[-1] + rate // 8]
    sound = sound * min(0.95 / np.abs(sound).max(), 0.09 / np.sqrt(np.mean(sound ** 2)))   # everybody is equally loud
    sf.write(job["out"], sound, rate, format="MP3")
    return {"seconds": round(len(sound) / rate, 2)}


while True:
    bored = threading.Timer(180, os._exit, [0]); bored.daemon = True; bored.start()
    line = sys.stdin.readline(); bored.cancel()
    if not line: break
    try: answer = speak(json.loads(line))
    except Exception as e: answer = {"error": f"{type(e).__name__}: {e}"}
    print(json.dumps(answer), file=answers, flush=True)

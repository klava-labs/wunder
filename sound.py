"""A scene played aloud: the storyteller model turns it into a script, every character gets a voice of their own, the lines are spoken one ahead of another.

Who speaks is up to you: WUNDER_VOICE is a program that reads jobs from stdin (see voice/speak.py). Without it there is no Play button."""
import json, os, re, shlex, shutil, subprocess, threading
from pathlib import Path

import base
from base import base as db

COMMAND = os.getenv("WUNDER_VOICE")
SOUND = base.DATA / "sound"
NARRATOR, TELLING = "teller", "clear warm storyteller, natural lively pace, "
VOICES = {"f": ["f_warm", "f_bright", "f_cool", "f_old"], "m": ["m_dry", "m_young", "m_bass", "m_old"]}   # see voice/speak.py
AHEAD = 3   # lines spoken before they are asked for
mouth, program = threading.Lock(), None
at_work, turn_of = {}, threading.Condition()


def folder(key): return SOUND / key
def words(text): return re.findall(r"\w+", text.lower())


QUOTE = re.compile(r'«([^»]*)»|"([^"]*)"|“([^”]*)”')
REMARK = re.compile(r"(?<=[,.!?…]) — ([А-Яа-яЁё][^—]{2,160}?[,.:!?…]) — ")   # a Russian remark inside spoken words
SAYS = r"говорит|спрашивает|шепчет|отвечает|добавляет|повторяет|бормочет|says|asks|whispers|answers|adds|repeats|mutters|replies"
TAG = re.compile(rf"\W*(\w+ (\w+ )?({SAYS})|({SAYS})( \w+){{0,2}})\W*", re.I)   # "she says" is heard from the voice itself


def pieces(scene, room=160):
    """What is spoken and what is told, in order. Telling goes in parts short enough to be spoken without a wait."""
    out = []
    def add(text, spoken, fresh=False):
        text = text.strip(" ,—") if spoken else text.strip().lstrip(" ,.;:—")
        if not words(text) or not spoken and TAG.fullmatch(text): return
        text = text[:1].upper() + text[1:] + ("" if text[-1] in ".,:;!?…" else ".")
        if out and not spoken and not out[-1]["spoken"] and len(out[-1]["text"]) + len(text) < room: out[-1]["text"] += " " + text
        else: out.append({"spoken": spoken, "text": text})
    for p in scene.split("\n"):
        for n, part in enumerate(QUOTE.split(p)):
            if not part: continue
            if n % 4: [add(x, m % 2 == 0) for m, x in enumerate(REMARK.split(part))]
            else: [add(x, False) for x in re.split(r"(?<=[.!?…]) ", part)]
    return out


def script(scene, answer):
    """Names and moods from the model put on the pieces. What it did not name is said by somebody unknown."""
    roles = {int(m[1]): (m[2].strip(), m[3].lower(), m[4].strip()[:120]) for m in re.finditer(r"(?m)^\W*(\d+)\W*\|([^|\n]+)\|\s*(\w)[^|\n]*\|([^\n]+)$", answer)}
    lines, n = [], 0
    for p in pieces(scene):
        who, sex, mood = "", "n", roles.get(0, ("", "", ""))[2]
        if p["spoken"]: n += 1; who, sex, mood = roles.get(n, ("?", "f", ""))
        if who.upper() == "NARRATOR": who, sex, mood = "", "n", roles.get(0, ("", "", ""))[2]
        line = {"who": who.title()[:40], "sex": sex, "mood": mood, "text": p["text"]}
        if lines and not who and not lines[-1]["who"] and len(lines[-1]["text"]) + len(line["text"]) < 160: lines[-1]["text"] += " " + line["text"]   # a sign on a door is read by the storyteller
        else: lines.append(line)
    return lines


def same(a, b): return a == b or a != "?" != b and bool(set(words(a)) & set(words(b)))   # "the Lord" and "Lord Morgreim"


def cast(lines, known):
    """Everybody keeps their voice through the whole story. ``known``: name -> voice, grows here."""
    for l in lines:
        l["who"] = next((k for k in known if same(k, l["who"])), l["who"])
        if l["who"] and l["who"] not in known:
            used, like = list(known.values()), lambda pattern: bool(re.search(pattern, l["mood"], re.I))  # noqa: E731
            old, loud = like(r"\bold\b|elder|seventy|granny|grand"), like(r"boom|thunder|huge|deep|giant|bellow")
            known[l["who"]] = min(VOICES.get(l["sex"], VOICES["f"]), key=lambda v: (v.endswith("old") != old, used.count(v), v.endswith("bass") != loud))
        l["voice"] = known[l["who"]] if l["who"] else NARRATOR
        if not l["who"]: l["mood"] = TELLING + l["mood"]   # the storyteller stays the same person
    return lines


def write(key, lines):
    folder(key).mkdir(parents=True, exist_ok=True)
    (folder(key) / "script.json").write_text(json.dumps(lines, ensure_ascii=False))


def read(key):
    f = folder(key) / "script.json"
    return json.loads(f.read_text()) if f.is_file() else None


def speak(job):
    """One line through the program that speaks. It may have left after a quiet while, then it is started again."""
    global program
    with mouth:
        for _ in range(2):
            if not program or program.poll() is not None: program = subprocess.Popen(shlex.split(COMMAND), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
            try: program.stdin.write(json.dumps(job, ensure_ascii=False) + "\n"); program.stdin.flush(); got = program.stdout.readline()
            except OSError: got = ""
            if got: return json.loads(got)
            program.wait()
    return {"error": "the voice program does not answer"}


def line(key, n, language):
    """The file of one line; the next ones are being spoken meanwhile. None if it did not work out."""
    out = folder(key) / f"{n}.mp3"
    with turn_of:
        if not out.is_file() and key not in at_work: threading.Thread(target=work, args=(key, n, language), daemon=True).start(); at_work[key] = n
        elif key in at_work: at_work[key] = max(at_work[key], n); turn_of.notify_all()
        turn_of.wait_for(lambda: out.is_file() or key not in at_work, 90)
    return out if out.is_file() else None


def work(key, n, language):
    lines = read(key) or []
    try:
        for n in range(n, len(lines)):
            with turn_of:
                if not turn_of.wait_for(lambda: n <= at_work[key] + AHEAD, 60): return   # nobody listens any more
            out, l = folder(key) / f"{n}.mp3", lines[n]
            if out.is_file(): continue
            part = out.with_suffix(".part")
            got = speak({"text": l["text"], "voice": l["voice"], "mood": l["mood"], "language": language, "out": str(part)})
            if "error" in got: print("voice:", got["error"][:200], flush=True); return
            if not folder(key).is_dir(): return   # the story was deleted
            with turn_of: part.rename(out); turn_of.notify_all()
    finally:
        with turn_of: at_work.pop(key, None); turn_of.notify_all()


def sweep():
    with db() as b: kept = {r["art"] for r in b.execute("select art from turns")}
    for p in SOUND.glob("*"):
        if p.name not in kept: shutil.rmtree(p)

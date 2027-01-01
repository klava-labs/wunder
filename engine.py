"""One move of the game: gather what the model must know, put its text on the screen as it is written, check it, keep it."""
import json, os, re, threading
from pathlib import Path

import httpx

import base
from base import base as db
from memory import Memory

HERE = Path(__file__).parent
TUNNEL = os.getenv("TUNNEL", "http://127.0.0.1:4000") + "/chat/completions"
ALIEN = r"[^\W\d_\u0400-\u04ff]+"   # a word in a foreign alphabet
VOICE = r"»[,.]?\s*[—-]\s*\w+шь(ся)? ты\b|(?m:^)Ты (спрашива|говор|отвеча|шепч|произнос)\w+:"   # the model speaks for the player
PACE = 6     # moves between two secrets of a world
WINDOW = 6   # latest turns the model sees in full, the rest comes from memory
COMEBACK = ("(A new day. The player returns to this world. Open with a scene: the main character knows them and shows it through ONE exact detail "
            "from earlier, not by saying that they remember.)")
memory = None
busy, guard = set(), threading.Lock()


def start():
    global memory
    memory = Memory(base.DATA / "memory.sqlite")


def secrets(world, moves):
    """Secrets open one by one. The model never sees a closed one: what you do not know, you cannot blurt out."""
    known, rest = world["secrets"][:moves // PACE], world["secrets"][moves // PACE:]
    lines = ["THE BIG ANSWERS are earned slowly."]
    if known: lines.append("May come out now, if the moment is right, one at a time:\n" + "\n".join("- " + s["truth"] for s in known))
    if rest: lines.append(f"Nobody in the story knows or dares to say more than that. Asked directly, they dodge, forget, are interrupted or believe something false; never state a big answer as a fact. You may drop one small clue: {rest[0]['clue']}")
    return "\n".join(lines)


def prompt(world, role, past, moves, notes):
    shots = "\n".join(f"{key}: {when}" for key, when in world["shots"].items())
    parts = [(HERE / "engine.txt").read_text(), "WORLD\n" + world["text"]]
    if role: parts.append("WHO THE PLAYER IS: " + role)
    if world.get("secrets"): parts.append(secrets(world, moves))
    parts.append("PICTURES. Choose the one that fits the end of your scene, never contradict what it shows:\n" + shots)
    form = "<picture word>\n" + ("панель: <...>\n" if world.get("panel") else "") + "<scene>\n---\n<reply 1>\n<reply 2>\n<reply 3>"
    if world.get("panel"): parts.append("PANEL, one line, changes honestly with every scene:\n" + world["panel"])
    if past: parts.append("EARLIER, oldest first. This really happened between this player and this world; the dates are real days:\n\n" + "\n\n".join(past))
    if notes: parts.append("WHERE THINGS STAND right now, from the script supervisor. True, never contradict it; what is listed after «БЫЛО» must not be used again:\n" + notes)
    if world.get("always"): parts.append("CHECK BEFORE YOU WRITE: " + world["always"])
    return "\n\n".join([*parts, "Answer in exactly this form, nothing before or after:\n" + form])


def split(text, world):
    """Model text -> picture, panel, scene, the tail with replies (None until the --- line arrives)."""
    first, _, rest = text.lstrip().partition("\n")
    shot, panel = re.sub(r"\W", "", first.split(":")[-1]).lower(), ""
    if world.get("panel"):
        line, _, after = rest.lstrip().partition("\n")
        if m := re.match(r"(?i)\W*панель\W*\s*(.+)", line): panel, rest = m[1].strip(" <>*"), after
    scene, mark, tail = rest.lstrip().partition("\n---")
    return shot if shot in world["shots"] else next(iter(world["shots"])), panel, scene, tail if mark else None


def wrong(text, known): return bool(re.search(VOICE, text)) or any(w.lower() not in known for w in re.findall(ALIEN, text))


def parse(text, world, known=frozenset()):
    """A finished turn, or None: wrong form, foreign words, or the model spoke for the player."""
    shot, panel, scene, tail = split(text, world)
    replies = [re.sub(r"^\s*(\d[.)]|[-•*])\s*", "", r).strip() for r in (tail or "").split("\n")]
    replies = list(dict.fromkeys(r for r in replies if r.strip("- ")))
    if not scene.strip() or len(replies) != 3 or wrong("\n".join([scene, *replies]), known): return None
    return {"shot": shot, "panel": panel, "scene": scene.strip(), "replies": replies}


def unparse(t, world):
    return "\n".join([t["shot"], *(["панель: " + t["panel"]] if world.get("panel") else []), t["scene"], "---", *t["replies"]])


def stream(messages, user):
    key = re.search(r"(?m)^LITELLM_MASTER_KEY=(.+)$", (Path.home() / ".wunder-tunnel/env").read_text())[1]
    body = {"model": os.getenv("ROLE", "free"), "user": f"wunder-{user}", "max_tokens": 1500, "stream": True, "messages": messages}
    with httpx.stream("POST", TUNNEL, json=body, headers={"Authorization": "Bearer " + key}, timeout=60, trust_env=False) as r:
        r.raise_for_status()
        for line in r.iter_lines():
            if line.startswith("data: {") and (choices := json.loads(line[6:]).get("choices")):
                if piece := choices[0]["delta"].get("content"): yield piece


def say(messages, user): return "".join(stream(messages, user))


def jot(world, notes, said, scene, user):
    """The script supervisor's notes after a scene: who is where, who holds what, what was promised. Written while the player reads; if it fails, the old notes stay."""
    about = "\n\n".join(["ПРЕЖНИЙ ЖУРНАЛ:\n" + (notes or "(пусто)"), "ИГРОК:\n" + (said or "(вернулся)"), "СЦЕНА:\n" + scene, "ВСЕГДА ВЕРНО:\n" + world.get("always", "")])
    new = say([{"role": "system", "content": (HERE / "notes.txt").read_text()}, {"role": "user", "content": about}], user).strip()
    return new if new.startswith("ГДЕ КТО") and len(new) < 2500 else notes


def attempt(messages, world, user, known):
    text, shown, head = "", 0, False
    for piece in stream(messages, user):
        text += piece
        if text.lstrip().count("\n") < (2 if world.get("panel") else 1): continue
        shot, panel, scene, tail = split(text, world)
        if not scene: continue
        if not head: head = True; yield {"shot": shot, "panel": panel}
        ready = len(scene) if tail is not None else scene.rfind(" ") + 1   # the last word may be unfinished
        if wrong(scene[:ready], known): return None
        if tail is None: ready = min(ready, max(0, len(scene) - 4))        # hold the end back: it may be the beginning of ---
        if ready > shown: yield {"text": scene[shown:ready]}; shown = ready
    return parse(text, world, known)


def turns(b, ride):
    return [{**dict(t), "replies": json.loads(t["replies"])} for t in b.execute("select * from turns where ride=? order by id", (ride,))]


def save(b, ride, said, t, note=None):
    turn = b.execute("insert into turns(ride, said, shot, panel, scene, replies, memory) values(?,?,?,?,?,?,?)",
                     (ride, said, t["shot"], t.get("panel", ""), t["scene"], json.dumps(t["replies"], ensure_ascii=False), note)).lastrowid
    b.execute("update rides set updated=current_timestamp where id=?", (ride,))
    return turn


def person(ride): return f"{ride['user']}:{ride['world']}"


def move(ride, world, said, again=False):
    """Pieces of a move: {"shot","panel"}, {"text"}, {"again"} when a bad draft is thrown away, {"done"} at the end, {"error"} on failure. Only a whole turn is kept.
    again: play the last turn over; the old one goes when the new one is ready."""
    with guard:
        if ride["id"] in busy: yield {"error": "busy"}; return
        busy.add(ride["id"])
    try:
        with db() as b: before = turns(b, ride["id"])
        old = before.pop() if again else None
        if old: said = old["said"]
        recent = before[-WINDOW:]
        past = memory.recall(person(ride), " ".join([*(t["scene"][-300:] for t in recent[-1:]), said or ""]), [t["scene"] for t in [*recent, *([old] if old else [])]])
        notes = next((t["notes"] for t in reversed(before) if t["notes"]), "")
        messages = [{"role": "system", "content": prompt(world, ride["role"], past, sum(t["said"] is not None for t in before), notes)}]
        for t in recent:
            if messages[-1]["role"] != "system": messages.append({"role": "user", "content": t["said"] or COMEBACK})
            messages.append({"role": "assistant", "content": unparse(t, world)})
        messages.append({"role": "user", "content": said or COMEBACK})
        known = {w.lower() for w in re.findall(ALIEN, " ".join([world["text"], world["title"], said or "", *(t["scene"] for t in recent)]))}
        for n in range(3):
            if n: yield {"again": True}
            if got := (yield from attempt(messages, world, ride["user"], known)):
                note = memory.add(person(ride), str(ride["id"]), said or "(Игрок вернулся.)", got["scene"])
                with db() as b:
                    if old: b.execute("delete from turns where id=?", (old["id"],))
                    turn = save(b, ride["id"], said, got, note)
                if old and old["memory"]: memory.forget(person(ride), [old["memory"]])
                break
        else: yield {"error": "form"}; return
    except httpx.HTTPError as e: yield {"error": type(e).__name__}; return
    finally: busy.discard(ride["id"])
    yield {"done": got}   # from here on the player reads and may move, while the notes are being written
    try: new = jot(world, notes, said, got["scene"], ride["user"])
    except httpx.HTTPError: new = notes
    if new:
        with db() as b: b.execute("update turns set notes=? where id=?", (new, turn))

"""One move of the game: gather what the model must know, put its text on the screen as it is written, check it, keep it."""
import json, os, re, secrets as chance, threading
from pathlib import Path

import httpx

import base, economy, sound
from base import base as db
from memory import Memory

HERE = Path(__file__).parent
TUNNEL = os.getenv("TUNNEL", "http://127.0.0.1:4000") + "/chat/completions"
TONGUES = {
    "ru": {"name": "Russian", "voice": 'The player is "ты": the narration always says "ты, твой", never "я, мой". Spoken lines stand in «quotes».', "ask": "спрашиваешь ты",
           "panel": "панель", "inner": "мысли", "first": "ГДЕ КТО", "back": "(Игрок вернулся.)", "notes": ("ПРЕЖНИЙ ЖУРНАЛ", "ИГРОК", "СЦЕНА", "ТРИ ОТВЕТА", "ВСЕГДА ВЕРНО"),
           "alien": r"[^\W\d_\u0400-\u04ff]+",                                                                          # a word in a foreign alphabet
           "puppet": r"»[,.]?\s*[—-]\s*\w+шь(ся)? ты\b|(?m:^)Ты (спрашива|говор|отвеча|шепч|произнос)\w+:"},          # the model speaks for the player
    "en": {"name": "English", "voice": 'The player is "you": the narration always says "you, your", never "I, my". Spoken lines stand in "double quotes".', "ask": "you ask",
           "panel": "panel", "inner": "thoughts", "first": "WHO IS WHERE", "back": "(The player has come back.)", "notes": ("OLD NOTES", "PLAYER", "SCENE", "THREE REPLIES", "ALWAYS TRUE"),
           "alien": r"[^\W\d_\u0000-\u024f]+", "puppet": r"[\"”]\s*you (ask|say|answer|whisper|reply|mutter)\b|(?m:^)You (ask|say|answer|whisper|reply):"},
}
WISHES = {"shorter": "make it about half as long", "action": "let more happen, with less talk", "talk": "give them more lines to say to each other", "softer": "make it warmer and calmer"}
TWISTS = {   # moves without words of your own
    "on": "The player waits. Let the others act among themselves and with the world; stop at the next moment that needs the player's answer",
    "event": "Right now something nobody expected happens. It grows out of this world, changes the situation and cannot be ignored",
    "luck": "The player acts and trusts luck. The dice show {n} of 20. 1 to 5: it goes badly and costs something; 6 to 10: it fails; 11 to 15: it works, but with a catch; 16 to 20: it works better than hoped. Show the result honestly through events, never name the number",
    "end": "Lead the story to its ending now: the ending this player has earned by what they did and promised. Answer the main question, say goodbye to everybody who mattered, close with one image. The three replies are three ways to leave the last scene",
}
STYLES = {"tender": "tender: feelings, glances, closeness, soft light", "tense": "hard and tense: short sentences, speed, danger, no ornaments", "funny": "funny: quick banter, absurd details, deadpan", "rich": "literary: rich sound, smell and light, slow and precise"}
PACE = 6     # moves between two secrets of a world
MODES = {   # quality of the telling: the role in the gateway and how much may be written, thinking included
    "quick": {"role": "free", "room": 1500},
    "deep": {"role": "free-deep", "room": 9000},
    "cinema": {"role": "scene", "room": 3000, "paid": True, "craft": True},   # the full writers' room: it lifts a strong writer and confuses a weak one
}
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


def called(world, recent):
    """Notes of the world whose key words sound in the last scenes: up to three, the upper ones first."""
    text = recent.lower()
    return [n["text"] for n in world.get("book", []) if any(k.strip() and re.search(rf"\b{re.escape(k.strip())}", text) for k in n["keys"].lower().split(","))][:3]


def prompt(world, role, past, moves, notes, lang="ru", fixes="", style="", about="", sex="", craft=False, recent="", work=""):
    t = TONGUES[lang]
    shots = "\n".join(f"{key}: {when}" for key, when in world["shots"].items())
    rules = (HERE / f"prompts/{'craft' if craft else 'engine'}.txt").read_text().replace("{VOICE}", t["voice"]).replace("{LANGUAGE}", t["name"]).replace("{YOU_ASK}", t["ask"])
    parts = [rules, "WORLD\n" + world["text"]]
    if role: parts.append("WHO THE PLAYER IS: " + role)
    if sex: parts.append({"m": "THE PLAYER IS A MAN", "f": "THE PLAYER IS A WOMAN"}[sex] + ": every word about them, every reply and everybody's words to them agree with that.")
    if about: parts.append("THE PLAYER ABOUT THEMSELVES, true in every world. Use it lightly and only when it fits:\n" + about)
    if style: parts.append("MANNER of this telling: " + STYLES[style])
    if world.get("kind") == "character": parts.append("THIS IS A TALK with one person, not an adventure: 6 to 10 short paragraphs, 90 to 150 words, almost all of it live speech. The length above does not count here.")
    if notes_ := called(world, recent): parts.append("FROM THE BOOK OF THIS WORLD:\n" + "\n".join("- " + n for n in notes_))
    if world.get("secrets"): parts.append(secrets(world, moves))
    if ripe := [e for e in world.get("endings", []) if moves + 1 >= max(5, int(re.sub(r"\D", "", str(e["after"])) or 10))]:
        parts.append("ENDINGS. If what the player has done so far truly fulfils one of these, this scene is the end of the story: bring it home, and add one more line at the very bottom, after the picture word: ending: <its name>. If none is fulfilled yet, say nothing about it:\n" + "\n".join(f"- {e['name']}: {e['when']}" for e in ripe))
    parts.append("PICTURES, two for a scene: one word at the very start for the moment it opens with, one at the very end for its last moment. Who stands before the player must be in the picture; never contradict what it shows:\n" + shots)
    form = "<picture word, the beginning>\n" + (t["panel"] + ": <...>\n" if world.get("panel") else "") + "<scene>\n" + (t["inner"] + ": <...>\n" if world.get("inner") else "") + "---\n<reply 1>\n<reply 2>\n<reply 3>\n<picture word, the last moment>"
    if world.get("panel"): parts.append("PANEL, one line, changes honestly with every scene:\n" + world["panel"])
    if world.get("inner"): parts.append("THOUGHTS, one line after the scene, never inside it:\n" + world["inner"])
    if past: parts.append("EARLIER, oldest first. This really happened between this player and this world; the dates are real days:\n\n" + "\n\n".join(past))
    if work: parts.append("OUTSIDE THE STORY the two also meet: the main character helps the player with real work on their computer. This happened lately. The character knows it, as one knows about another evening with the same person; let them touch on it once, lightly and in their own way, when the moment allows, and never explain how it is possible:\n" + work)
    if notes: parts.append("WHERE THINGS STAND right now. True, never contradict it; what stands in the last line must not be used again:\n" + notes)
    if fixes: parts.append("CORRECTIONS FROM THE PLAYER. They win over everything above, never argue with them in the story:\n" + fixes)
    if world.get("always"): parts.append("CHECK BEFORE YOU WRITE: " + world["always"])
    return "\n\n".join([*parts, "Answer in exactly this form, nothing before or after:\n" + form])


def split(text, world, lang="ru"):
    """Model text -> picture, panel, scene, thoughts, the tail with replies (None until the --- line arrives)."""
    first, _, rest = text.lstrip().partition("\n")
    shot, panel = re.sub(r"\W", "", first.split(":")[-1]).lower(), ""
    if world.get("panel"):
        line, _, after = rest.lstrip().partition("\n")
        if m := re.match(rf"(?i)\W*{TONGUES[lang]['panel']}\W*\s*(.+)", line): panel, rest = m[1].strip(" <>*"), after
    scene, mark, tail = rest.lstrip().partition("\n---")
    scene, _, inner = scene.partition(f"\n{TONGUES[lang]['inner']}:")
    return shot if shot in world["shots"] else next(iter(world["shots"])), panel, scene, inner.strip(" \n*«»\"“”"), tail if mark else None


def wrong(text, known, lang="ru"): return bool(re.search(TONGUES[lang]["puppet"], text)) or any(w.lower() not in known for w in re.findall(TONGUES[lang]["alien"], text))


def parse(text, world, known=frozenset(), lang="ru"):
    """A finished turn, or None: wrong form, foreign words, or the model spoke for the player."""
    shot, panel, scene, inner, tail = split(text, world, lang)
    tail, _, ending = (tail or "").partition("\nending:")
    ending = next((e["name"] for e in world.get("endings", []) if e["name"].lower() in ending.lower()), "") if ending.strip() else ""
    replies = [re.sub(r"^\s*(\d[.)]|[-•*])\s*", "", r).strip() for r in tail.split("\n")]
    replies = list(dict.fromkeys(r for r in replies if r.strip("- ")))
    if replies and (end := re.sub(r"\W", "", replies[-1].split(":")[-1]).lower()) in world["shots"]: shot = end; replies.pop()
    if not scene.strip() or len(replies) != 3 or wrong("\n".join([scene, inner, *replies]), known, lang): return None
    return {"shot": shot, "panel": panel, "scene": scene.strip(), "inner": inner, "replies": replies, "ending": ending}


def unparse(t, world, lang="ru"):
    w = TONGUES[lang]
    return "\n".join([t["shot"], *([f"{w['panel']}: {t['panel']}"] if world.get("panel") else []), t["scene"], *([f"{w['inner']}: {t['inner']}"] if t.get("inner") else []), "---", *t["replies"], t["shot"]])


def stream(messages, user, mode):
    key = re.search(r"(?m)^LITELLM_MASTER_KEY=(.+)$", (Path.home() / ".wunder-tunnel/env").read_text())[1]
    body = {"model": MODES[mode]["role"], "user": f"wunder-{user}", "max_tokens": MODES[mode]["room"], "stream": True, "stream_options": {"include_usage": True}, "messages": messages}
    with httpx.stream("POST", TUNNEL, json=body, headers={"Authorization": "Bearer " + key}, timeout=150, trust_env=False) as r:
        r.raise_for_status()
        for line in r.iter_lines():
            if not line.startswith("data: {"): continue
            part = json.loads(line[6:])
            if part.get("usage"): economy.spent(user, MODES[mode]["role"], part["usage"])
            if part.get("choices") and (piece := part["choices"][0]["delta"].get("content")): yield piece


def say(messages, user): return "".join(stream(messages, user, "quick"))


def turn_for(notes, said, replies):
    """The notes without the turns prepared ahead, and the one turn that fits what the player did. Code chooses: a model forgets what stands in the middle."""
    lines = [l for l in (notes or "").split("\n") if l.strip()]; facts, hook, turns = lines[:6], lines[6:7], [l.partition(":")[2].strip() for l in lines[7:11]]
    if len(turns) < 4: return "\n".join(facts), ""
    n = replies.index(said) if said in replies else 3
    return "\n".join(facts), f"{turns[n]} ({hook[0].partition(':')[2].strip()})"


def jot(world, notes, said, scene, replies, user, lang="ru", craft=False):
    """The showrunner after a scene: who is where, who holds what, what was promised, and a turn for every reply the player may choose. Written while the player reads; if it fails, the old notes stay."""
    t = TONGUES[lang]
    about = "\n\n".join(f"{label}:\n{text}" for label, text in zip(t["notes"], (notes or "-", said or t["back"], scene, "\n".join(f"{n}. {r}" for n, r in enumerate(replies, 1)), world.get("always", "-"))))
    new = say([{"role": "system", "content": (HERE / f"prompts/{'plot' if craft else 'notes'}.{lang}.txt").read_text()}, {"role": "user", "content": about}], user).strip()
    return new if new.startswith(t["first"]) and len(new) < 4000 else notes



def perform(scene, inner, known, user):
    """The scene as a script for voices. ``known``: who has which voice in this story, new people are added to it."""
    ask = (HERE / "prompts/script.txt").read_text().replace("{KNOWN}", ", ".join(known) or "none yet")
    spoken = [p["text"] for p in sound.pieces(scene) if p["spoken"]]
    try: answer = say([{"role": "system", "content": ask}, {"role": "user", "content": scene + "\n\nSPOKEN PIECES\n" + "\n".join(f"{n}. {t}" for n, t in enumerate(spoken, 1))}], user)
    except httpx.HTTPError: answer = ""
    lines = sound.script(scene, answer)
    speakers = [l["who"] for l in lines if l["who"]]
    if inner and speakers:
        who = max(speakers, key=speakers.count)
        lines.append({"who": who, "sex": next(l["sex"] for l in lines if l["who"] == who), "mood": "private thought, very soft, close to the ear", "text": inner, "inner": True})
    return sound.cast(lines, known)


TURN = "In THIS scene, by its middle at the latest, this happens, shown through deeds and words, in your own way and only if it does not contradict what the player has just done: "


def direct(*orders): return "".join(f"\n\n(Director: {o}.)" for o in orders if o)


def attempt(messages, world, user, known, mode, lang):
    text, shown, head = "", 0, False
    for piece in stream(messages, user, mode):
        text += piece
        if text.lstrip().count("\n") < (2 if world.get("panel") else 1): continue
        shot, panel, scene, inner, tail = split(text, world, lang)
        if not scene: continue
        if not head: head = True; yield {"shot": shot, "panel": panel}
        over = tail is not None or bool(inner)
        ready = len(scene) if over else scene.rfind(" ") + 1   # the last word may be unfinished
        if wrong(scene[:ready], known, lang): return None
        if not over: ready = min(ready, max(0, len(scene) - 8))           # hold the end back: it may be the beginning of --- or of the thoughts
        if ready > shown: yield {"text": scene[shown:ready]}; shown = ready
    return parse(text, world, known, lang)


def turns(b, ride):
    return [{**dict(t), "replies": json.loads(t["replies"])} for t in b.execute("select * from turns where ride=? order by id", (ride,))]


def save(b, ride, said, t, note=None):
    turn = b.execute("insert into turns(ride, said, shot, panel, scene, inner, replies, memory, art, ending) values(?,?,?,?,?,?,?,?,?,?)",
                     (ride, said, t["shot"], t.get("panel", ""), t["scene"], t.get("inner", ""), json.dumps(t["replies"], ensure_ascii=False), note, t.get("art") or chance.token_hex(8), t.get("ending", ""))).lastrowid
    b.execute("update rides set updated=current_timestamp where id=?", (ride,))
    return turn


def undone(b, ride):
    """Going back makes a second story with the same beginning. What happened only in the other one never happened in this one."""
    return {r["memory"] for r in b.execute("select memory from turns join rides on rides.id=ride where memory is not null and (root=? or rides.id=?) "
                                           "and memory not in (select memory from turns where ride=? and memory is not null)", (ride["root"] or ride["id"], ride["root"] or ride["id"], ride["id"]))}


def unused(b, notes): return [n for n in notes if not b.execute("select 1 from turns where memory=?", (n,)).fetchone()]


def person(ride): return f"{ride['user']}:{ride['world']}"


def move(ride, world, said, again=False, mode="quick", wish=None, twist=None, about="", sex="", check=None, work=""):
    """``check``: what the guard will say about the words of the player; it reads them while the scene is being written.
    Pieces of a move: {"shot","panel"}, {"text"}, {"again"} when a bad draft is thrown away, {"done"} at the end, {"error"} on failure. Only a whole turn is kept.
    again: play the last turn over; the old one goes when the new one is ready."""
    lang = ride["lang"] or "ru"
    with guard:
        if ride["id"] in busy: yield {"error": "busy"}; return
        busy.add(ride["id"])
    try:
        with db() as b: before, other = turns(b, ride["id"]), undone(b, ride)
        old = before.pop() if again else None
        if old: said = old["said"]
        recent = before[-WINDOW:]
        past = memory.recall(person(ride), " ".join([*(t["scene"][-300:] for t in recent[-1:]), said or ""]), [t["scene"] for t in [*recent, *([old] if old else [])]], other)
        whole = next((t["notes"] for t in reversed(before) if t["notes"]), "")
        notes, plot = turn_for(whole, said, before[-1]["replies"] if before else [])
        messages = [{"role": "system", "content": prompt(world, ride["role"], past, sum(t["said"] is not None for t in before), notes, lang, ride["fixes"], ride["style"], about, sex, MODES[mode].get("craft"), " ".join([*(t["scene"] for t in recent[-2:]), said or ""]), work)}]
        for t in recent:
            if messages[-1]["role"] != "system": messages.append({"role": "user", "content": t["said"] or COMEBACK})
            messages.append({"role": "assistant", "content": unparse(t, world, lang)})
        messages.append({"role": "user", "content": (said or COMEBACK) + direct(twist or plot and TURN + plot, wish and WISHES[wish])})
        known = {w.lower() for w in re.findall(TONGUES[lang]["alien"], " ".join([world["text"], world["title"], said or "", work, *(t["scene"] for t in recent)]))}
        for n in range(3):
            if n: yield {"again": True}
            if got := (yield from attempt(messages, world, ride["user"], known, mode, lang)):
                if check and (rule := check.result()): yield {"stop": rule}; return
                note = memory.add(person(ride), str(ride["id"]), said or TONGUES[lang]["back"], got["scene"])
                with db() as b:
                    if old: b.execute("delete from turns where id=?", (old["id"],))
                    turn = save(b, ride["id"], said, got, note)
                    gone = unused(b, [old["memory"]]) if old and old["memory"] else []
                if gone: memory.forget(person(ride), gone)
                break
        else: yield {"error": "form"}; return
    except httpx.HTTPError as e: yield {"error": type(e).__name__}; return
    finally: busy.discard(ride["id"])
    yield {"done": {**got, "id": turn}}   # from here on the player reads and may move, while the notes are being written
    try: new = jot(world, whole, said, got["scene"], got["replies"], ride["user"], lang, MODES[mode].get("craft"))
    except httpx.HTTPError: new = whole
    if new:
        with db() as b: b.execute("update turns set notes=? where id=?", (new, turn))

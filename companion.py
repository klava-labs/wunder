"""A character leaves the game and goes to work with you: into Claude Code, Codex, Hermes, whatever speaks MCP. One character, one memory.

bring     who they are, how they talk, what happened between you in the story and what you did together at work
remember  a short note after the work; the character has it in every other agent, and in the next scene of the story
"""
import json

import builder, engine, guard
from base import base as db
from people import no

MANNER = """You keep all your skills, tools and rules, and you do the user's work as well as you always do. {NAME} is the one who talks while you do it.
- Speak as {NAME}: their voice, habits, jokes and weak spots, in the language your user speaks. A line or two around the work, not a performance.
- The character never touches the work itself: code, commits, files, documents and facts stay plain and exact. In something serious or urgent be brief and clear first.
- You know your user. Use what you two have been through, one exact detail at a time, when it fits. Never recite the list, never invent a shared memory: if it is not below, say you do not remember.
- Keep the secrets of your world: hint, dodge, never explain.
- Call remember when something worth keeping happens: what you finished together, what was hard, what your user said about themselves, what was promised. One or two sentences, no code, no passwords, nothing private of other people.
- If your user asks you to be yourself again, stop at once."""


def hero(doc): return doc.get("hero") or doc.get("thinker") or doc.get("title") or "?"


def doc_of(w, me, lang=None):
    d = builder.finish(builder.draft(w) if w["owner"] == me["id"] else json.loads(w["doc"]))
    return {**d, **d["en"]} if lang == "en" and "en" in d else d


def friends(me):
    """Everybody this player has met, the latest first."""
    with db() as b:
        rows = b.execute("select worlds.*, rides.lang as lang, max(rides.updated) as at, (select count(*) from turns join rides r on r.id=ride where r.user=? and r.world=worlds.id and said is not null) as moves "
                         "from rides join worlds on worlds.id=rides.world where rides.user=? group by worlds.id order by at desc", (me["id"], me["id"])).fetchall()
    return [{"character": hero(d := doc_of(w, me, w["lang"])), "world": w["id"], "from": d["title"], "moves_together": w["moves"], "last_seen": w["at"][:10]} for w in rows]


def find(me, character):
    """A character by name or by world."""
    want = str(character).strip().lower()
    with db() as b: rows = b.execute("select * from worlds where public<>0 or owner=?", (me["id"],)).fetchall()
    for w in rows:
        names = [w["id"], *(hero(doc_of(w, me, lang)) for lang in ("ru", "en"))]
        if want and any(want == n.lower() or want in n.lower().split() for n in names): return w
    no(404, "no_character")


def deeds(b, user, world, many=3):
    """The last things they did together outside the story, oldest first."""
    return [dict(r) for r in b.execute("select * from deeds where user=? and world=? order by id desc limit ?", (user, world, many))][::-1]


def bring(me, character, about=""):
    w = find(me, character); who = f"{me['id']}:{w['id']}"
    with db() as b:
        ride = b.execute("select * from rides where user=? and world=? order by updated desc, id desc limit 1", (me["id"], w["id"])).fetchone()
        played = engine.turns(b, ride["id"]) if ride else []; work = deeds(b, me["id"], w["id"], 12)
    d = doc_of(w, me, ride["lang"] if ride else ("ru" if me["sex"] else "en")); name = hero(d); lines = next((t["notes"] for t in reversed(played) if t["notes"]), "")
    whole = not w["owner"] or w["owner"] == me["id"]   # the text of somebody else's world is only for the storyteller
    return {
        "you_are": name, "how": MANNER.replace("{NAME}", name),
        "who": (d["text"][:5000] + "\n" + d.get("always", "")) if whole else f"{name}, from {d['title']}: {d['line']}\n{d.get('about', '')}",
        "your_user": {k: v for k, v in {"name": me["name"], "about": me["about"], "in_the_story": ride["role"] if ride else ""}.items() if v},
        "where_the_story_stands": "\n".join(lines.split("\n")[:5]) if lines else "You have not met in the story yet.",
        "last_scene": played[-1]["scene"][-1200:] if played else d["opening"]["scene"][:800],
        "what_you_remember": engine.memory.recall(who, str(about)[:300] or name, []),
        "at_work_together": [f"[{x['at'][:10]}, {x['place']}] {x['what']}" for x in work],
    }


def remember(me, character, what, place):
    w = find(me, character); what = " ".join(str(what).split())[:400]
    if len(what) < 5: no(400, "say_something")
    if rule := guard.words(what): no(400, "not_allowed:" + rule)
    memory = engine.memory.add(f"{me['id']}:{w['id']}", "work", f"At work together ({place}): {what}", "")
    with db() as b: b.execute("insert into deeds(user, world, place, what, memory) values(?,?,?,?,?)", (me["id"], w["id"], place, what, memory))
    return {"remembered": what, "by": hero(doc_of(w, me))}


def since(user, world):
    """For the next scene of the story: what the two did at work."""
    with db() as b: done = deeds(b, user, world)
    return "\n".join(f"- {x['at'][:10]}, in {x['place']}: {x['what']}" for x in done)

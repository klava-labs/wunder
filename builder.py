"""Making a world, step by step. The page and the agents (agents.py) use the same functions, so there is nothing one can do and the other cannot.

A world has two versions: the draft, which its author edits and plays, and the live one, which everybody else plays. Publishing checks the draft
(guard.py) and makes it live."""
import hashlib, io, json, re, secrets, tempfile, threading
from pathlib import Path

from PIL import Image

import artist, base, guard
from base import base as db
from people import no

HERE = Path(__file__).parent
PRIVATE, PUBLIC, LINK = 0, 1, 2
KINDS = ("story", "character")
AMBIENCE = ("", "rain", "wind", "fire", "hum")
TEXT = {"title": (2, 50), "line": (5, 90), "genre": (2, 24), "about": (0, 1500), "text": (80, 8000), "always": (0, 600), "style": (0, 300), "thinker": (0, 30)}
LISTS = {   # field -> how many, and the limits of the parts of each
    "roles": (6, {"name": 40, "line": 160}), "stats": (5, {"name": 24, "start": 12, "unit": 6, "rule": 300}), "secrets": (6, {"clue": 300, "truth": 300}),
    "book": (30, {"keys": 120, "text": 600}), "endings": (10, {"name": 50, "when": 400, "after": 4}),
}
PICTURES = 12
drawing, lock = {}, threading.Lock()   # world -> what is being drawn for it


def empty(kind, lang): return {"kind": kind if kind in KINDS else "story", "lang": lang, **{k: "" for k in TEXT}, **{k: [] for k in LISTS}, "tags": [], "ambience": "", "cover": "", "shots": {}, "opening": {"scene": "", "replies": ["", "", ""], "inner": ""}}


def tidy(doc, changes):
    """The draft with the changes: only known fields, cut to their limits. Pictures change through their own functions."""
    new, line = json.loads(json.dumps(doc)), lambda v, n: " ".join(("" if v is None else str(v)).split())[:n]  # noqa: E731
    for k, (_, high) in TEXT.items():
        if k in changes: new[k] = line(changes[k], high) if high <= 90 else str(changes[k] or "").strip()[:high]
    for k, (many, parts) in LISTS.items():
        if isinstance(changes.get(k), list):
            rows = [{p: line(", ".join(r[p]) if isinstance(r.get(p), list) else r.get(p), n) for p, n in parts.items()} for r in changes[k] if isinstance(r, dict)]
            new[k] = [r for r in rows if any(r.values())][:many]
    if isinstance(changes.get("tags"), list): new["tags"] = [line(t, 24).lstrip("#") for t in changes["tags"] if line(t, 24)][:10]
    if changes.get("ambience") in AMBIENCE: new["ambience"] = changes["ambience"]
    if changes.get("kind") in KINDS: new["kind"] = changes["kind"]
    o = changes.get("opening")
    if isinstance(o, dict):
        if "scene" in o: new["opening"]["scene"] = str(o["scene"] or "").strip()[:3000]
        if "inner" in o: new["opening"]["inner"] = line(o["inner"], 300)
        if isinstance(o.get("replies"), list): new["opening"]["replies"] = ([line(r, 200) for r in o["replies"]] + ["", "", ""])[:3]
    if isinstance(changes.get("shots"), dict): new["shots"] = {k: line(changes["shots"].get(k, w), 200) for k, w in new["shots"].items()}
    return new


def missing(doc):
    """What is not ready yet, as keys the page has words for."""
    out = [f"length:{k}:{low}:{high}:{len(doc[k])}" for k, (low, high) in TEXT.items() if len(doc[k]) < low]
    if len(doc["opening"]["scene"]) < 80: out.append(f"length:scene:80:3000:{len(doc['opening']['scene'])}")
    if not all(doc["opening"]["replies"]): out.append("three_replies")
    if not doc["cover"]: out.append("need_cover")
    if not doc["shots"]: out.append("need_pictures")
    return out


def finish(doc):
    """A draft as the engine wants it: figures become the panel, the one who thinks gets a rule for thoughts."""
    if not doc.get("kind"): return doc   # our own worlds are written by hand
    d, o = json.loads(json.dumps(doc)), doc["opening"]
    if d["stats"]:
        d["panel"] = 'Format: "' + " · ".join(f"{s['name']} {s['start']}{s['unit']}" for s in d["stats"]) + '". ' + " ".join(f"{s['name']}: {s['rule']}" for s in d["stats"] if s["rule"]) + " Change them honestly after what the player has done, a little at a time."
        d["opening"]["panel"] = " · ".join(f"{s['name']} {s['start']}{s['unit']}" for s in d["stats"])
    if d["thinker"]: d["inner"] = f"One or two short sentences in the first person: what {d['thinker']} really thinks right now, in their own voice. The thought says what the words hide. It never explains the plot and never repeats the words. In the scene nobody knows or mentions these thoughts."
    if not o.get("inner"): d["opening"].pop("inner", None)
    d["shots"] = {k: w or "any scene" for k, w in d["shots"].items()} or {"none": "any scene"}
    d["cover"] = d["cover"] or "none"; d["opening"]["shot"] = next(iter(d["shots"]))
    for k in ("secrets", "book", "endings"):
        if not d[k]: del d[k]
    return d


# -- drafts -----------------------------------------------------------------------

def mine(world, me):
    with db() as b: w = b.execute("select * from worlds where id=? and owner=?", (world, me["id"])).fetchone()
    return w or no(404, "no_world")


def draft(w): return {**empty("story", "ru"), **json.loads(w["draft"] or w["doc"])}
def folder(world): return base.DATA / "worlds" / world


def put(world, doc):
    with db() as b: b.execute("update worlds set draft=? where id=?", (json.dumps(doc, ensure_ascii=False), world))


def new(me, kind, lang):
    world = "w-" + secrets.token_hex(5)
    with db() as b:
        if b.execute("select count(*) from worlds where owner=? and public=0", (me["id"],)).fetchone()[0] >= 50: no(400, "too_many_drafts")
        b.execute("insert into worlds(id, owner, public, doc, draft) values(?,?,0,'{}',?)", (world, me["id"], json.dumps(empty(kind, lang), ensure_ascii=False)))
    return world


def show(me, world):
    w = mine(world, me); doc = draft(w); v = json.loads(w["verdict"] or "{}")
    return {"id": world, "doc": doc, "missing": missing(doc), "public": w["public"], "held": bool(w["held"]), "live": w["doc"] != "{}", "drawing": drawing.get(world, []),
            "verdict": v if v.get("of") == stamp(doc) else None}


def change(me, world, changes):
    with lock: doc = tidy(draft(mine(world, me)), changes); put(world, doc)
    return show(me, world)


def keep(me, world, im, slot, when):
    """A picture into the draft. ``slot``: cover, scene, or the name of a picture to replace."""
    name = "p" + secrets.token_hex(4); im.thumbnail((1000, 1500) if slot == "cover" else (1600, 1600))
    with lock:
        doc = draft(mine(world, me))
        if slot not in ("cover", "scene") and slot not in doc["shots"]: no(404, "no_picture")
        if slot == "scene" and len(doc["shots"]) >= PICTURES: no(400, "too_many_pictures")
        folder(world).mkdir(parents=True, exist_ok=True); im.save(folder(world) / f"{name}.jpg", quality=88)
        if slot == "cover": doc["cover"] = name
        else: doc["shots"] = {**{(name if k == slot else k): w for k, w in doc["shots"].items()}, **({name: when[:200]} if slot == "scene" else {})}
        put(world, doc); clean(world)
    return name


def opened(raw, name="picture"):
    """Re-encode what was uploaded, so that nothing but the picture is left of it."""
    try:
        im = Image.open(io.BytesIO(raw), formats=["JPEG", "PNG", "WEBP"])
        if len(raw) > 8_000_000 or im.width * im.height > 50_000_000: raise ValueError
        return im.convert("RGB")
    except Exception: no(400, f"bad_picture:{name}")


def drop_picture(me, world, name):
    with lock:
        doc = draft(mine(world, me)); doc["shots"].pop(name, None)
        if doc["cover"] == name: doc["cover"] = ""
        put(world, doc); clean(world)


def clean(world):
    """Files that neither the draft nor the live version shows."""
    with db() as b: w = b.execute("select doc, draft from worlds where id=?", (world,)).fetchone()
    used = {n for d in (json.loads(w["doc"]), json.loads(w["draft"] or "{}")) for n in [d.get("cover"), *d.get("shots", {})]}
    for p in folder(world).glob("*.jpg"):
        if p.stem not in used: p.unlink()


def draw(me, world, slot, what, when=""):
    """Ask the film crew for a picture. In the background: it takes about a minute."""
    if not artist.COMMAND: no(400, "no_artist")
    doc = draft(mine(world, me)); what = str(what).strip()[:800]
    if len(what) < 5: no(400, "say_what_to_draw")
    with lock:
        if len(drawing.get(world, [])) >= 2: no(429, "drawing_already")
        drawing.setdefault(world, []).append(slot)

    def work():
        try:
            known = [folder(world) / f"{n}.jpg" for n in [*list(doc["shots"])[:2], doc["cover"]] if n and (folder(world) / f"{n}.jpg").is_file()][:2]
            lettering = f'The title "{doc["title"]}" is lettered beautifully on the poster, spelled exactly, no other words.' if slot == "cover" and doc["title"] else "No lettering."
            prompt = "\n\n".join([f"{'A poster, vertical 2:3' if slot == 'cover' else 'A frame of an animated film, square'}. Drawing style: {doc['style'] or 'a modern anime film, rich light, clean line'}.", "{references}",
                                  "WHO IS WHO, for looks only:\n" + doc["text"][:2500], "DRAW: " + what, lettering + " " + artist.RULES])
            with tempfile.TemporaryDirectory() as t:
                best = None
                for n in range(2):
                    f = artist.shoot(prompt, {p: "the same people and the same drawing style" for p in known}, Path(t) / f"{n}.jpg", tall=slot == "cover")
                    if not f: break
                    wrong = artist.inspect(f, doc["text"][:2500], what, {"moment": what}, "English")
                    if best is None or artist.weight(wrong) < best[0]: best = (artist.weight(wrong), f)
                    if artist.good(wrong): break
                if best: keep(me, world, Image.open(best[1]).convert("RGB"), slot, when or what)
        except Exception as e: print("builder:", type(e).__name__, str(e)[:200], flush=True)
        finally:
            with lock: drawing[world].remove(slot)
    threading.Thread(target=work, daemon=True, name="crew " + world).start()


PARTS = {"start": "title, line, genre, about, text, always, style, ambience, thinker", "rest": "opening, roles, stats, secrets, endings",   # a whole draft is these two, one after another
         "text": "text, always, secrets", "opening": "opening, roles", "stats": "stats", "secrets": "secrets", "book": "book", "endings": "endings", "profile": "title, line, genre, about, tags"}


def write(me, world, part, idea):
    """A first draft by the model. Returns the changes, the author decides whether to take them."""
    doc = draft(mine(world, me)); idea = str(idea or "").strip()[:3000]
    if part not in PARTS: no(400, "no_part")
    if len(idea) < 10 and len(doc["text"]) < 80: no(400, "need_idea")
    if bad := guard.words(idea): no(400, "not_allowed:" + bad)
    asked = (HERE / "prompts/author.txt").read_text().replace("{FIELDS}", PARTS[part]).replace("{LANGUAGE}", "Russian" if doc["lang"] == "ru" else "English")
    try: got = artist.data(artist.think(asked, f"KIND: {doc['kind']}\n\nTHE WORLD SO FAR\n{json.dumps({k: v for k, v in doc.items() if v and k not in ('cover', 'shots')}, ensure_ascii=False)}\n\nWHAT THE AUTHOR WANTS\n{idea or '-'}"))
    except Exception as e: print("author:", type(e).__name__, str(e)[:200], flush=True); got = {}
    fields = [f.strip() for f in PARTS[part].split(",")]; got = {k: v for k, v in got.items() if k in fields}
    if not got: no(502, "author_is_away")
    new = tidy(doc, got); return {k: new[k] for k in got}


# -- checking and publishing ---------------------------------------------------------

def stamp(doc): return hashlib.sha256(json.dumps(doc, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]


def check(me, world):
    """Read and look at everything a player can meet here. The verdict holds until the draft changes."""
    doc = draft(mine(world, me)); pictures = [folder(world) / f"{n}.jpg" for n in [doc["cover"], *doc["shots"]] if n]
    verdict = {"of": stamp(doc), "problems": guard.world(doc, pictures)}
    with db() as b: b.execute("update worlds set verdict=? where id=?", (json.dumps(verdict, ensure_ascii=False), world))
    return verdict


def publish(me, world, public):
    w = mine(world, me); doc = draft(w)
    if public not in (PRIVATE, PUBLIC, LINK): no(400, "bad_world")
    if gaps := missing(doc): no(400, gaps[0])
    if public != PRIVATE:
        if w["held"]: no(403, "held")
        v = json.loads(w["verdict"] or "{}"); v = v if v.get("of") == stamp(doc) else check(me, world)
        if v["problems"]: no(400, "not_allowed:" + v["problems"][0]["rule"])
    with db() as b: b.execute("update worlds set doc=draft, public=? where id=? and draft is not null", (public, world))
    clean(world); return {"id": world, "public": public}


def report(me, world, why):
    """Three different people are enough to take a world off the shelf until somebody looks at it (review.py)."""
    with db() as b:
        if not b.execute("select 1 from worlds where id=? and owner is not null and public<>0", (world,)).fetchone(): no(404, "no_world")
        b.execute("insert or replace into reports(world, user, why) values(?,?,?)", (world, me["id"], str(why).strip()[:500]))
        if b.execute("select count(*) from reports where world=?", (world,)).fetchone()[0] >= 3: b.execute("update worlds set held=1, public=0 where id=?", (world,))

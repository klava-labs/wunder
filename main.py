"""Wunder: http://127.0.0.1:8100. Start with ./start.sh, which also brings up the model gateway."""
import io, json, os, queue, random, re, secrets, threading
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import Body, Cookie, Depends, FastAPI, File, Form, Header, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from PIL import Image

import artist, base, engine, people, sound
from base import base as db
from people import COOKIE, no

HERE = Path(__file__).parent
GUEST_MOVES = 5
PAID = os.getenv("WUNDER_PAID") == "1"   # modes that cost money are off until the owner turns them on
SHELVES = (HERE / "worlds", HERE / "more")   # our worlds; more/ stays out of the repository
KEYS = ("title", "line", "genre")
casting = threading.Lock()


def tongue(lang: str = Cookie(None), accept_language: str = Header("")):
    """The language of this person: their own choice, else the browser's, English for everybody we have no words for."""
    return lang if lang in engine.TONGUES else "ru" if accept_language.lower().startswith("ru") else "en"


def told(doc, lang):
    """A world in the asked language, if it exists in it."""
    return {**doc, **doc["en"], "cover": "coveren"} if lang == "en" and "en" in doc else doc


def speaks(doc, lang): return doc.get("lang", "ru") == lang or lang in doc


def sync_worlds():
    """Our worlds are folders; they enter the database at start."""
    with db() as b:
        for f in sorted((f for shelf in SHELVES for f in shelf.glob("*/world.json")), key=lambda f: json.loads(f.read_text())["place"]):
            b.execute("insert into worlds(id, public, doc) values(?,1,?) on conflict(id) do update set doc=excluded.doc", (f.parent.name, f.read_text()))


@asynccontextmanager
async def life(app):
    base.create(); sync_worlds(); engine.start()
    yield


app = FastAPI(lifespan=life, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def doorman(request: Request, call_next):
    origin = request.headers.get("origin")
    if request.method not in ("GET", "HEAD") and origin and urlsplit(origin).netloc != request.headers.get("host"):
        return JSONResponse({"detail": "foreign_site"}, 403)
    if int(request.headers.get("content-length") or 0) > 30_000_000: return JSONResponse({"detail": "too_big"}, 413)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' blob:; style-src 'self'; frame-ancestors 'none'"
    return response


def me(wunder: str = Cookie(None)): return people.who(wunder)
def member(me=Depends(me)): return me if me and me["email"] else no(401, "sign_in")


def remember(response, request, token):
    response.set_cookie(COOKIE, token, max_age=people.MONTH, httponly=True, samesite="lax", secure=request.url.scheme == "https")


# -- people ---------------------------------------------------------------------

def modes(): return {k: m for k, m in engine.MODES.items() if PAID or not m.get("paid")}
def mode_of(me): return me["mode"] if me["mode"] in modes() else "quick"


@app.post("/api/mode")
def set_mode(me=Depends(me), mode=Body(embed=True)):
    if not me: no(401, "start_first")
    if mode not in modes(): no(400, "no_mode")
    with db() as b: b.execute("update users set mode=? where id=?", (mode, me["id"]))


@app.get("/api/me")
def get_me(me=Depends(me)):
    if not me: return None
    with db() as b:
        came = b.execute("select count(*) from users where came_from=? and email is not null", (me["id"],)).fetchone()[0]
        moves = b.execute("select count(distinct memory) from turns join rides on rides.id=ride join users on users.id=rides.user where came_from=? and said is not null", (me["id"],)).fetchone()[0]
    return {"name": me["name"], "email": me["email"], "code": me["code"], "guest": not me["email"], "about": me["about"], "came": came, "moves": moves,
            "mode": mode_of(me), "modes": [{"id": k, "paid": bool(m.get("paid"))} for k, m in modes().items()]}


@app.post("/api/register")
def register(request: Request, response: Response, me=Depends(me), email=Body(""), name=Body(""), password=Body(""), adult=Body(False), ref=Body(None)):
    remember(response, request, people.register(me, str(email), str(name), str(password), adult is True, ref))


@app.post("/api/login")
def login(request: Request, response: Response, email=Body(""), password=Body("")):
    remember(response, request, people.login(str(email), str(password), request.client.host))


@app.post("/api/logout")
def logout(response: Response, wunder: str = Cookie(None)):
    with db() as b: b.execute("delete from sessions where token=?", (people.sha(wunder or ""),))
    response.delete_cookie(COOKIE)


@app.patch("/api/me")
def change(me=Depends(member), wunder: str = Cookie(None), name=Body(None), old=Body(None), new=Body(None), about=Body(None)):
    people.change(me, wunder, name and str(name), old and str(old), new and str(new))
    if about is not None:
        with db() as b: b.execute("update users set about=? where id=?", (str(about).strip()[:600], me["id"]))


@app.delete("/api/me")
def leave(response: Response, me=Depends(member), password=Body("", embed=True)):
    if not people.fits(str(password), me["pass"]): no(403, "wrong_password")
    with db() as b:
        seen = [f"{me['id']}:{r['world']}" for r in b.execute("select distinct world from rides where user=?", (me["id"],))]
        mine = [r["id"] for r in b.execute("select id from worlds where owner=?", (me["id"],))]
        b.execute("delete from users where id=?", (me["id"],))
    for p in seen: engine.memory.forget(p)
    sweep()
    for w in mine: wipe(w)
    response.delete_cookie(COOKIE)


# -- worlds ---------------------------------------------------------------------

def find_world(world, me):
    with db() as b: w = b.execute("select worlds.*, name from worlds left join users on users.id=owner where worlds.id=?", (world,)).fetchone()
    if not w or not (w["public"] or me and w["owner"] == me["id"]): no(404, "no_world")
    return w, json.loads(w["doc"])


def card(w, doc, me, players=0):
    return {"id": w["id"], **{k: doc[k] for k in KEYS}, "cover": doc["cover"], "wide": next(iter(doc["shots"])), "accent": doc.get("accent", "#e0a94a"), "by": w["name"],
            "mine": bool(me and w["owner"] == me["id"]), "public": bool(w["public"]), "players": players}


@app.get("/api/worlds")
def worlds(me=Depends(me), lang=Depends(tongue)):
    with db() as b:
        rows = b.execute("select worlds.*, name, (select count(distinct user) from rides where world=worlds.id) as players from worlds "
                         "left join users on users.id=owner where public=1 or owner=? order by owner is not null, players desc, worlds.rowid", (me["id"] if me else 0,)).fetchall()
    docs = [(w, json.loads(w["doc"])) for w in rows]
    return [card(w, told(d, lang), me, w["players"]) for w, d in docs if speaks(d, lang) or me and w["owner"] == me["id"]]


@app.get("/api/worlds/{world}")
def one_world(world: str, me=Depends(me), lang=Depends(tongue)):
    w, doc = find_world(world, me); doc = told(doc, lang)
    with db() as b:
        last = b.execute("select id from rides where world=? and user=? order by updated desc limit 1", (world, me["id"] if me else 0)).fetchone()
    full = {**card(w, doc, me), "about": doc.get("about", ""), "roles": doc.get("roles", []), "comic": doc.get("comic"), "last": last and last["id"],
            "opening": {k: doc["opening"].get(k, "") for k in ("shot", "panel", "scene", "inner", "replies")}}
    return {**full, "edit": {"text": doc["text"], "shots": doc["shots"]}} if full["mine"] else full


def folder(world): return next((s / world for s in SHELVES if (s / world).is_dir()), base.DATA / "worlds" / world)


@app.get("/media/{world}/{name}")
def media(world: str, name: str):
    f = folder(world) / f"{name}.jpg"
    if not re.fullmatch(r"[a-z0-9-]+", world) or not re.fullmatch(r"[a-z0-9]+", name) or not f.is_file(): no(404, "no_picture")
    return FileResponse(f, headers={"Cache-Control": "no-cache"})


def wipe(world):
    f = base.DATA / "worlds" / world
    if re.fullmatch(r"[a-z0-9-]+", world) and f.is_dir():
        for p in f.glob("*.jpg"): p.unlink()
        f.rmdir()


def picture(upload, size):
    """Re-encode an uploaded file, so that nothing but the picture is left of it."""
    try:
        im = Image.open(io.BytesIO(upload.file.read(8_000_001)), formats=["JPEG", "PNG", "WEBP"])
        if im.width * im.height > 50_000_000: raise ValueError
        im = im.convert("RGB")
    except Exception: no(400, f"bad_picture:{upload.filename}")
    im.thumbnail(size)
    return im


@app.post("/api/worlds")
def make_world(me=Depends(member), lang=Depends(tongue), doc: str = Form(), cover: UploadFile = File(None), shots: list[UploadFile] = File([]), id: str = Form("")):
    try: d = json.loads(doc); text = lambda k, n: " ".join(str(d.get(k, "")).split()) if n < 200 else str(d.get(k, "")).strip()  # noqa: E731
    except ValueError: no(400, "bad_world")
    limits = {"title": (2, 50), "line": (5, 90), "genre": (2, 24), "text": (80, 8000), "scene": (80, 3000)}
    got = {}
    for k, (low, high) in limits.items():
        got[k] = text(k, high)
        if not low <= len(got[k]) <= high: no(400, f"length:{k}:{low}:{high}:{len(got[k])}")
    replies = [str(r).strip()[:200] for r in d.get("replies", []) if str(r).strip()]
    if len(replies) != 3: no(400, "three_replies")
    old = {}
    if id:
        w, old = find_world(id, me)
        if w["owner"] != me["id"]: no(403, "not_yours")
    whens = [str(s).strip()[:200] for s in d.get("shots", [])][:6]
    if not id and (not cover or not shots): no(400, "need_pictures")
    if shots and len(whens) != len(shots): no(400, "need_captions")
    ready_cover, ready = cover and picture(cover, (1000, 1500)), [picture(s, (1600, 1100)) for s in shots]
    world = id or "w-" + secrets.token_hex(5)
    place = base.DATA / "worlds" / world
    place.mkdir(parents=True, exist_ok=True)
    if ready_cover: ready_cover.save(place / "cover.jpg", quality=88)
    if ready:
        for p in place.glob("shot*.jpg"): p.unlink()
        for n, im in enumerate(ready, 1): im.save(place / f"shot{n}.jpg", quality=88)
    pictures = {f"shot{n}": when or "any scene" for n, when in enumerate(whens, 1)} if ready else old["shots"]
    full = {"title": got["title"], "line": got["line"], "genre": got["genre"], "about": str(d.get("about", "")).strip()[:1500], "text": got["text"], "cover": "cover", "shots": pictures, "lang": old.get("lang", lang),
            "opening": {"shot": next(iter(pictures)), "scene": got["scene"], "replies": replies}}
    with db() as b:
        b.execute("insert into worlds(id, owner, public, doc) values(?,?,?,?) on conflict(id) do update set public=excluded.public, doc=excluded.doc",
                  (world, me["id"], int(d.get("public") is True), json.dumps(full, ensure_ascii=False)))
    return {"id": world}


@app.delete("/api/worlds/{world}")
def drop_world(world: str, me=Depends(member)):
    w, _ = find_world(world, me)
    if w["owner"] != me["id"]: no(403, "not_yours")
    with db() as b:
        players = [r["user"] for r in b.execute("select distinct user from rides where world=?", (world,))]
        b.execute("delete from worlds where id=?", (world,))
    for p in players: engine.memory.forget(f"{p}:{world}")
    sweep()
    wipe(world)


# -- rides ------------------------------------------------------------------

def find_ride(ride, me):
    with db() as b: r = b.execute("select * from rides where id=? and user=?", (ride, me["id"] if me else 0)).fetchone()
    return r or no(404, "no_story")


@app.post("/api/rides")
def begin(request: Request, response: Response, me=Depends(me), lang=Depends(tongue), world=Body(), role=Body(""), ref=Body(None)):
    """A new ride. Characters greet a returning player themselves: the first scene then comes as a move."""
    w, doc = find_world(str(world), me); lang = lang if speaks(doc, lang) else doc.get("lang", "ru"); doc = told(doc, lang)
    who = next((r for r in doc.get("roles", []) if r["name"] == role), None)
    if doc.get("roles") and not who: no(400, "pick_role")
    with db() as b:
        user = me["id"] if me else people.newcomer(b, ref)
        if not me: remember(response, request, people.open_session(b, user))
        known = engine.memory.met(f"{user}:{w['id']}")
        ride = b.execute("insert into rides(user, world, role, lang) values(?,?,?,?)", (user, w["id"], f"{who['name']}. {who['line']}" if who else "", lang)).lastrowid
        if not known: engine.save(b, ride, None, doc["opening"])
    return {"id": ride}


@app.get("/api/rides")
def rides(me=Depends(me)):
    with db() as b:
        rows = b.execute("select rides.id, world, role, rides.lang, updated, doc, (select scene from turns where ride=rides.id order by id desc limit 1) as scene, "
                         "(select shot from turns where ride=rides.id order by id desc limit 1) as shot, (select max(id) from turns where ride=rides.id) as turn, (select art from turns where ride=rides.id order by id desc limit 1) as art, (select count(*) from turns where ride=rides.id and said is not null) as moves "
                         "from rides join worlds on worlds.id=world where user=? order by updated desc, rides.id desc limit 100", (me["id"] if me else 0,)).fetchall()
    return [{**{k: r[k] for k in ("id", "world", "shot", "updated", "moves")}, "role": r["role"].split(".")[0], "art": r["turn"] if artist.state(r["art"]) == "ready" else None, "title": told(json.loads(r["doc"]), r["lang"])["title"], "last": (r["scene"] or "").split("\n")[-1][:140]} for r in rows]


@app.get("/api/rides/{ride}")
def one_ride(ride: int, me=Depends(me)):
    r = find_ride(ride, me)
    w, doc = find_world(r["world"], me); doc = told(doc, r["lang"])
    with db() as b: all_turns = engine.turns(b, ride)
    return {"id": ride, "world": {**card(w, doc, me), "shots": list(doc["shots"]), "ambience": doc.get("ambience", "")}, "writing": ride in engine.busy, "lang": r["lang"] or "ru", "fixes": r["fixes"], "style": r["style"],
            "notes": next((t["notes"] for t in reversed(all_turns) if t["notes"]), ""), "draws": bool(artist.COMMAND), "speaks": bool(sound.COMMAND),
            "turns": [{**{k: t[k] for k in ("id", "said", "shot", "panel", "scene", "inner", "replies")}, "art": artist.state(t["art"])} for t in all_turns]}


def sweep(): artist.sweep(); sound.sweep()


def paint_key(turn):
    """Every scene has a key for its picture and sound. Scenes of earlier versions get it here."""
    with db() as b:
        b.execute("update turns set art=? where id=? and art=''", (secrets.token_hex(8), turn))
        return b.execute("select art from turns where id=?", (turn,)).fetchone()["art"]


def paint(turn):
    """Start the picture of this scene. Says whether there is something to wait for."""
    key = paint_key(turn)
    with db() as b:
        t = b.execute("select turns.*, world, lang from turns join rides on rides.id=ride where turns.id=?", (turn,)).fetchone()
        before = b.execute("select art, notes from turns where ride=? and id<? order by id desc limit 1", (t["ride"], turn)).fetchone()
        doc = told(json.loads(b.execute("select doc from worlds where id=?", (t["world"],)).fetchone()["doc"]), t["lang"])
    artist.draw(key, doc, folder(t["world"]), t["shot"], "\n\n".join(["WHERE IT STANDS WHEN THE SCENE BEGINS:\n" + "\n".join((before and before["notes"] or "-").split("\n")[:2]), "THE PLAYER: " + (t["said"] or "-"), t["scene"]])[:4200], before and before["art"])
    return artist.state(key)


def find_turn(turn, me):
    with db() as b: t = b.execute("select turns.* from turns join rides on rides.id=ride where turns.id=? and user=?", (turn, me["id"] if me else 0)).fetchone()
    return t or no(404, "no_story")


@app.get("/art/{turn}")
def art(turn: int, me=Depends(me)):
    """The picture of a scene, 202 while it is being drawn."""
    key = find_turn(turn, me)["art"]; state = artist.state(key)
    if state == "ready": return FileResponse(artist.path(key), media_type="image/jpeg", headers={"Cache-Control": "private, no-cache"})
    return Response(status_code=202) if state else no(404, "no_picture")


@app.post("/api/art/{turn}")
def draw(turn: int, me=Depends(me)):
    find_turn(turn, me); return {"art": paint(turn)}


@app.post("/api/sound/{turn}")
def perform(turn: int, me=Depends(me)):
    """Prepare a scene to be played aloud: who says what. The sound itself comes line by line."""
    t = find_turn(turn, me)
    if not sound.COMMAND: no(404, "no_voice")
    key = t["art"] or paint_key(turn)
    with casting:   # a scene is cast once, even if it is asked for twice at the same time
        if not sound.read(key):
            with db() as b: ride = b.execute("select * from rides where id=?", (t["ride"],)).fetchone()
            known = json.loads(ride["voices"] or "{}"); sound.write(key, engine.perform(t["scene"], t["inner"], known, me["id"]))
            with db() as b: b.execute("update rides set voices=? where id=?", (json.dumps(known, ensure_ascii=False), t["ride"]))
    return [{"who": l["who"], "text": l["text"], "inner": bool(l.get("inner"))} for l in sound.read(key)]


@app.get("/sound/{turn}/{n}")
def listen(turn: int, n: int, me=Depends(me)):
    t = find_turn(turn, me)
    with db() as b: lang = b.execute("select lang from rides where id=?", (t["ride"],)).fetchone()["lang"]
    lines = sound.read(t["art"]) or no(404, "no_voice")
    f = sound.line(t["art"], n, engine.TONGUES[lang or "ru"]["name"]) if 0 <= n < len(lines) else None
    return FileResponse(f, media_type="audio/mpeg", headers={"Cache-Control": "private, max-age=604800"}) if f else no(404, "no_voice")


@app.patch("/api/rides/{ride}")
def correct(ride: int, me=Depends(me), fixes=Body(None), style=Body(None)):
    """What the player says the story got wrong: the model is told to believe it over everything else. And the manner of the telling."""
    find_ride(ride, me)
    with db() as b:
        if fixes is not None: b.execute("update rides set fixes=? where id=?", (str(fixes).strip()[:1000], ride))
        if style is not None: b.execute("update rides set style=? where id=?", (style if style in engine.STYLES else "", ride))


@app.post("/api/rides/{ride}/branch")
def branch(ride: int, me=Depends(me), turn=Body(embed=True)):
    """Go back to an earlier scene: a copy that ends there. The story it was made from stays as it is."""
    r = find_ride(ride, me)
    with db() as b:
        kept = [t for t in engine.turns(b, ride) if t["id"] <= int(turn)]
        if not kept: no(400, "no_story")
        new = b.execute("insert into rides(user, world, role, lang, fixes, style, voices, root) values(?,?,?,?,?,?,?,?)", (r["user"], r["world"], r["role"], r["lang"], r["fixes"], r["style"], r["voices"], r["root"] or ride)).lastrowid
        for t in kept:
            b.execute("update turns set notes=? where id=?", (t["notes"], engine.save(b, new, t["said"], t, t["memory"])))
    return {"id": new}


@app.delete("/api/rides/{ride}")
def drop_ride(ride: int, me=Depends(me)):
    r = find_ride(ride, me)
    with db() as b:
        notes = [t["memory"] for t in b.execute("select memory from turns where ride=? and memory is not null", (ride,))]
        b.execute("delete from rides where id=?", (ride,))
        notes = engine.unused(b, notes)
    engine.memory.forget(engine.person(r), notes); sweep()


@app.post("/api/rides/{ride}/move")
def move(ride: int, me=Depends(me), said=Body(None), redo=Body(False), wish=Body(None), twist=Body(None)):
    r = find_ride(ride, me)
    _, doc = find_world(r["world"], me); doc = told(doc, r["lang"])
    said = str(said).strip()[:500] if said else None
    with db() as b:
        last = b.execute("select * from turns where ride=? order by id desc limit 1", (ride,)).fetchone()
        played = b.execute("select count(distinct memory) from turns join rides on rides.id=ride where user=? and said is not null", (me["id"],)).fetchone()[0]
    if redo and not (last and last["said"]): no(400, "nothing_to_replay")
    if not redo and not me["email"] and played >= GUEST_MOVES: no(402, "need_account")
    if not redo and not said and last: no(400, "say_something")
    note = None
    if twist in engine.TWISTS and said and not redo:
        n = random.randint(1, 20); note = engine.TWISTS[twist].replace("{n}", str(n))
        if twist == "luck": said = f"{said} {n} / 20"
    parts = queue.Queue()
    if note: parts.put({"said": said})

    def write():   # in its own thread: the scene is finished and kept even if the page is closed
        try:
            for part in engine.move(r, doc, said, redo is True, mode_of(me), wish if redo is True and wish in engine.WISHES else None, note, me["about"]):
                if "done" in part: part["done"]["art"] = paint(part["done"]["id"])
                parts.put(part)
                if "done" in part: parts.put(None)   # the page is free, the notes are still being written
        finally: parts.put(None)
    threading.Thread(target=write, daemon=True).start()
    response = StreamingResponse(lines := (json.dumps(part, ensure_ascii=False) + "\n" for part in iter(parts.get, None)), media_type="application/x-ndjson")
    response.lines = lines
    return response


# -- pages -----------------------------------------------------------------

@app.get("/static/{name}")
def static(name: str):
    f = HERE / "static" / name
    return FileResponse(f, headers={"Cache-Control": "no-cache"}) if re.fullmatch(r"[a-z]+\.(js|css|svg|woff2)", name) and f.is_file() else no(404, "no_file")


@app.get("/{path:path}")
def page(path: str):
    if path.startswith(("api/", "art/", "media/", "sound/", "static/")): no(404, "no_address")
    return FileResponse(HERE / "static/index.html", headers={"Cache-Control": "no-cache"})

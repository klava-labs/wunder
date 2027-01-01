"""Wunder: http://127.0.0.1:8100. Start with ./start.sh, which also brings up the model gateway."""
import io, json, queue, re, secrets, threading
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import Body, Cookie, Depends, FastAPI, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from PIL import Image

import base, engine, people
from base import base as db
from people import COOKIE, no

HERE = Path(__file__).parent
GUEST_MOVES = 5
SHELVES = (HERE / "worlds", HERE / "more")   # our worlds; more/ stays out of the repository
KEYS = ("title", "line", "genre")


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
        return JSONResponse({"detail": "Чужой сайт"}, 403)
    if int(request.headers.get("content-length") or 0) > 30_000_000: return JSONResponse({"detail": "Слишком большой файл"}, 413)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' blob:; style-src 'self'; frame-ancestors 'none'"
    return response


def me(wunder: str = Cookie(None)): return people.who(wunder)
def member(me=Depends(me)): return me if me and me["email"] else no(401, "Нужно войти")


def remember(response, request, token):
    response.set_cookie(COOKIE, token, max_age=people.MONTH, httponly=True, samesite="lax", secure=request.url.scheme == "https")


# -- people ---------------------------------------------------------------------

@app.get("/api/me")
def get_me(me=Depends(me)):
    if not me: return None
    with db() as b:
        came = b.execute("select count(*) from users where came_from=? and email is not null", (me["id"],)).fetchone()[0]
        moves = b.execute("select count(*) from turns join rides on rides.id=ride join users on users.id=rides.user where came_from=? and said is not null", (me["id"],)).fetchone()[0]
    return {"name": me["name"], "email": me["email"], "code": me["code"], "guest": not me["email"], "came": came, "moves": moves}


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
def change(me=Depends(member), wunder: str = Cookie(None), name=Body(None), old=Body(None), new=Body(None)):
    people.change(me, wunder, name and str(name), old and str(old), new and str(new))


@app.delete("/api/me")
def leave(response: Response, me=Depends(member), password=Body("", embed=True)):
    if not people.fits(str(password), me["pass"]): no(403, "Пароль не подходит")
    with db() as b:
        seen = [f"{me['id']}:{r['world']}" for r in b.execute("select distinct world from rides where user=?", (me["id"],))]
        mine = [r["id"] for r in b.execute("select id from worlds where owner=?", (me["id"],))]
        b.execute("delete from users where id=?", (me["id"],))
    for p in seen: engine.memory.forget(p)
    for w in mine: wipe(w)
    response.delete_cookie(COOKIE)


# -- worlds ---------------------------------------------------------------------

def find_world(world, me):
    with db() as b: w = b.execute("select worlds.*, name from worlds left join users on users.id=owner where worlds.id=?", (world,)).fetchone()
    if not w or not (w["public"] or me and w["owner"] == me["id"]): no(404, "Такого мира нет")
    return w, json.loads(w["doc"])


def card(w, doc, me, players=0):
    return {"id": w["id"], **{k: doc[k] for k in KEYS}, "cover": doc["cover"], "wide": next(iter(doc["shots"])), "accent": doc.get("accent", "#e0a94a"), "by": w["name"] or "Вундер",
            "mine": bool(me and w["owner"] == me["id"]), "public": bool(w["public"]), "players": players}


@app.get("/api/worlds")
def worlds(me=Depends(me)):
    with db() as b:
        rows = b.execute("select worlds.*, name, (select count(distinct user) from rides where world=worlds.id) as players from worlds "
                         "left join users on users.id=owner where public=1 or owner=? order by owner is not null, players desc, worlds.rowid", (me["id"] if me else 0,)).fetchall()
    return [card(w, json.loads(w["doc"]), me, w["players"]) for w in rows]


@app.get("/api/worlds/{world}")
def one_world(world: str, me=Depends(me)):
    w, doc = find_world(world, me)
    with db() as b:
        last = b.execute("select id from rides where world=? and user=? order by updated desc limit 1", (world, me["id"] if me else 0)).fetchone()
    full = {**card(w, doc, me), "about": doc.get("about", ""), "roles": doc.get("roles", []), "comic": doc.get("comic"), "last": last and last["id"]}
    return {**full, "edit": {"text": doc["text"], "shots": doc["shots"], "opening": doc["opening"]}} if full["mine"] else full


def folder(world): return next((s / world for s in SHELVES if (s / world).is_dir()), base.DATA / "worlds" / world)


@app.get("/media/{world}/{name}")
def media(world: str, name: str):
    f = folder(world) / f"{name}.jpg"
    if not re.fullmatch(r"[a-z0-9-]+", world) or not re.fullmatch(r"[a-z0-9]+", name) or not f.is_file(): no(404, "Нет картинки")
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
    except Exception: no(400, f"Не получилось открыть картинку «{upload.filename}». Подойдут JPG, PNG и WEBP до 8 МБ")
    im.thumbnail(size)
    return im


@app.post("/api/worlds")
def make_world(me=Depends(member), doc: str = Form(), cover: UploadFile = File(None), shots: list[UploadFile] = File([]), id: str = Form("")):
    try: d = json.loads(doc); text = lambda k, n: " ".join(str(d.get(k, "")).split()) if n < 200 else str(d.get(k, "")).strip()  # noqa: E731
    except ValueError: no(400, "Не получилось прочитать мир")
    limits = {"title": (2, 50, "Название"), "line": (5, 90, "Строка о мире"), "genre": (2, 24, "Жанр"), "text": (80, 8000, "Мир и герои"), "scene": (80, 3000, "Первая сцена")}
    got = {}
    for k, (low, high, label) in limits.items():
        got[k] = text(k, high)
        if not low <= len(got[k]) <= high: no(400, f"{label}: от {low} до {high} знаков, сейчас {len(got[k])}")
    replies = [str(r).strip()[:200] for r in d.get("replies", []) if str(r).strip()]
    if len(replies) != 3: no(400, "Нужны три первых ответа")
    old = {}
    if id:
        w, old = find_world(id, me)
        if w["owner"] != me["id"]: no(403, "Это не твой мир")
    whens = [str(s).strip()[:200] for s in d.get("shots", [])][:6]
    if not id and (not cover or not shots): no(400, "Нужны обложка и хотя бы одна картинка")
    if shots and len(whens) != len(shots): no(400, "У каждой картинки должно быть написано, когда её показывать")
    ready_cover, ready = cover and picture(cover, (1000, 1500)), [picture(s, (1600, 1100)) for s in shots]
    world = id or "w-" + secrets.token_hex(5)
    place = base.DATA / "worlds" / world
    place.mkdir(parents=True, exist_ok=True)
    if ready_cover: ready_cover.save(place / "cover.jpg", quality=88)
    if ready:
        for p in place.glob("shot*.jpg"): p.unlink()
        for n, im in enumerate(ready, 1): im.save(place / f"shot{n}.jpg", quality=88)
    pictures = {f"shot{n}": when or "любая сцена" for n, when in enumerate(whens, 1)} if ready else old["shots"]
    full = {"title": got["title"], "line": got["line"], "genre": got["genre"], "about": str(d.get("about", "")).strip()[:1500], "text": got["text"], "cover": "cover", "shots": pictures,
            "opening": {"shot": next(iter(pictures)), "scene": got["scene"], "replies": replies}}
    with db() as b:
        b.execute("insert into worlds(id, owner, public, doc) values(?,?,?,?) on conflict(id) do update set public=excluded.public, doc=excluded.doc",
                  (world, me["id"], int(d.get("public") is True), json.dumps(full, ensure_ascii=False)))
    return {"id": world}


@app.delete("/api/worlds/{world}")
def drop_world(world: str, me=Depends(member)):
    w, _ = find_world(world, me)
    if w["owner"] != me["id"]: no(403, "Это не твой мир")
    with db() as b:
        players = [r["user"] for r in b.execute("select distinct user from rides where world=?", (world,))]
        b.execute("delete from worlds where id=?", (world,))
    for p in players: engine.memory.forget(f"{p}:{world}")
    wipe(world)


# -- rides ------------------------------------------------------------------

def find_ride(ride, me):
    with db() as b: r = b.execute("select * from rides where id=? and user=?", (ride, me["id"] if me else 0)).fetchone()
    return r or no(404, "Такой истории нет")


@app.post("/api/rides")
def begin(request: Request, response: Response, me=Depends(me), world=Body(), role=Body(""), ref=Body(None)):
    """A new ride. Characters greet a returning player themselves: the first scene then comes as a move."""
    w, doc = find_world(str(world), me)
    who = next((r for r in doc.get("roles", []) if r["name"] == role), None)
    if doc.get("roles") and not who: no(400, "Выбери, кем ты будешь")
    with db() as b:
        user = me["id"] if me else people.newcomer(b, ref)
        if not me: remember(response, request, people.open_session(b, user))
        known = engine.memory.met(f"{user}:{w['id']}")
        ride = b.execute("insert into rides(user, world, role) values(?,?,?)", (user, w["id"], f"{who['name']}. {who['line']}" if who else "")).lastrowid
        if not known: engine.save(b, ride, None, doc["opening"])
    return {"id": ride}


@app.get("/api/rides")
def rides(me=Depends(me)):
    with db() as b:
        rows = b.execute("select rides.id, world, role, updated, doc, (select scene from turns where ride=rides.id order by id desc limit 1) as scene, "
                         "(select shot from turns where ride=rides.id order by id desc limit 1) as shot, (select count(*) from turns where ride=rides.id and said is not null) as moves "
                         "from rides join worlds on worlds.id=world where user=? order by updated desc, rides.id desc limit 100", (me["id"] if me else 0,)).fetchall()
    return [{**{k: r[k] for k in ("id", "world", "shot", "updated", "moves")}, "role": r["role"].split(".")[0], "title": json.loads(r["doc"])["title"], "last": (r["scene"] or "").split("\n")[-1][:140]} for r in rows]


@app.get("/api/rides/{ride}")
def one_ride(ride: int, me=Depends(me)):
    r = find_ride(ride, me)
    w, doc = find_world(r["world"], me)
    with db() as b: all_turns = engine.turns(b, ride)
    return {"id": ride, "world": {**card(w, doc, me), "shots": list(doc["shots"])}, "writing": ride in engine.busy, "turns": [{k: t[k] for k in ("said", "shot", "panel", "scene", "replies")} for t in all_turns]}


@app.delete("/api/rides/{ride}")
def drop_ride(ride: int, me=Depends(me)):
    r = find_ride(ride, me)
    with db() as b:
        notes = [t["memory"] for t in b.execute("select memory from turns where ride=? and memory is not null", (ride,))]
        b.execute("delete from rides where id=?", (ride,))
    engine.memory.forget(engine.person(r), notes)


@app.post("/api/rides/{ride}/move")
def move(ride: int, me=Depends(me), said=Body(None), redo=Body(False)):
    r = find_ride(ride, me)
    _, doc = find_world(r["world"], me)
    said = str(said).strip()[:500] if said else None
    with db() as b:
        last = b.execute("select * from turns where ride=? order by id desc limit 1", (ride,)).fetchone()
        played = b.execute("select count(*) from turns join rides on rides.id=ride where user=? and said is not null", (me["id"],)).fetchone()[0]
    if redo and not (last and last["said"]): no(400, "Переигрывать нечего")
    if not redo and not me["email"] and played >= GUEST_MOVES: no(402, "Дальше нужна регистрация")
    if not redo and not said and last: no(400, "Напиши, что ты делаешь")
    parts = queue.Queue()

    def write():   # in its own thread: the scene is finished and kept even if the page is closed
        try:
            for part in engine.move(r, doc, said, redo is True):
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
    return FileResponse(f, headers={"Cache-Control": "no-cache"}) if re.fullmatch(r"[a-z]+\.(js|css|svg)", name) and f.is_file() else no(404, "Нет файла")


@app.get("/{path:path}")
def page(path: str):
    if path.startswith(("api/", "media/", "static/")): no(404, "Нет такого адреса")
    return FileResponse(HERE / "static/index.html", headers={"Cache-Control": "no-cache"})

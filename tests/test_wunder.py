"""The whole of Wunder in a temporary folder with a fake model: no network, no money."""
import io, json, os, sys, tempfile, threading, time
from pathlib import Path

os.environ["WUNDER_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest                                 # noqa: E402
from fastapi.testclient import TestClient     # noqa: E402
from PIL import Image                         # noqa: E402

import base, engine, main, people                     # noqa: E402, E401

GOOD = "soft\nКира кивает.\n\n«Ладно», — говорит она.\n---\n«Кира?»\nЖду.\nВстаю."
WHO = {"email": "Mark@example.com", "name": "Марк", "password": "длинный-пароль", "adult": True}
JPG = lambda size=(300, 200): (lambda f: (Image.new("RGB", size, "red").save(f, "PNG"), f.seek(0), f)[2])(io.BytesIO())  # noqa: E731


@pytest.fixture(scope="session")
def server():
    with TestClient(main.app): yield


@pytest.fixture
def model(monkeypatch, server):
    class Model: answers, sent, modes = [], [], []
    def stream(messages, user, mode):
        Model.sent.append(messages); Model.modes.append(mode); text = Model.answers.pop(0) if Model.answers else GOOD
        for i in range(0, len(text), 7): yield text[i:i + 7]
    monkeypatch.setattr(engine, "stream", stream); monkeypatch.setattr(engine, "say", lambda *a: "")
    with base.base() as b:
        for t in ("users", "tries"): b.execute(f"delete from {t}")
    for p in engine.memory.store.people(): engine.memory.forget(p)
    return Model


@pytest.fixture
def new(model): return lambda lang="ru": TestClient(main.app, base_url="http://wunder.test", headers={"Accept-Language": lang})


def join(c, **more): r = c.post("/api/register", json={**WHO, **more}); assert r.status_code == 200, r.text; return c
def begin(c, world="train", **more): r = c.post("/api/rides", json={"world": world, **more}); assert r.status_code == 200, r.text; return r.json()["id"]
def move(c, ride, said="Сажусь рядом.", **more): return [json.loads(x) for x in c.post(f"/api/rides/{ride}/move", json={"said": said, **more}).text.splitlines()]


# -- accounts ---------------------------------------------------------------------

def test_register_login_logout(new):
    c = join(new())
    assert c.get("/api/me").json()["email"] == "mark@example.com"
    c.post("/api/logout"); assert c.get("/api/me").json() is None
    assert c.post("/api/login", json={"email": "mark@example.com", "password": "не тот пароль"}).status_code == 401
    assert c.post("/api/login", json={"email": " MARK@example.com", "password": WHO["password"]}).status_code == 200
    assert c.get("/api/me").json()["name"] == "Марк"


@pytest.mark.parametrize("bad", [{"email": "нет"}, {"name": "М"}, {"password": "короткий"[:7]}, {"adult": False}, {"adult": "yes"}])
def test_bad_registration_is_refused(new, bad): assert new().post("/api/register", json={**WHO, **bad}).status_code == 400


def test_one_email_one_account(new):
    join(new()); assert new().post("/api/register", json=WHO).status_code == 409


def test_password_and_session_are_not_kept_in_the_open(new):
    c = join(new())
    with base.base() as b: dump = "\n".join(b.iterdump())
    assert WHO["password"] not in dump and c.cookies["wunder"] not in dump


def test_guessing_passwords_is_stopped(new):
    join(new()); c = new()
    codes = [c.post("/api/login", json={"email": WHO["email"], "password": f"мимо-мимо-{n}"}).status_code for n in range(11)]
    assert codes[:10] == [401] * 10 and codes[10] == 429
    assert c.post("/api/login", json={"email": WHO["email"], "password": WHO["password"]}).status_code == 429


def test_new_password_closes_other_devices(new):
    a, b = join(new()), new()
    b.post("/api/login", json={"email": WHO["email"], "password": WHO["password"]})
    assert a.patch("/api/me", json={"old": "неверный-старый", "new": "совсем-новый"}).status_code == 403
    assert a.patch("/api/me", json={"old": WHO["password"], "new": "совсем-новый"}).status_code == 200
    assert a.get("/api/me").json() and b.get("/api/me").json() is None


def test_other_sites_cannot_act_for_a_person(new):
    c = join(new())
    assert c.post("/api/logout", headers={"Origin": "http://evil.test"}).status_code == 403 and c.get("/api/me").json()


# -- play ---------------------------------------------------------------------

def test_first_ride_opens_with_our_text_and_the_move_is_kept(new):
    c = join(new()); ride = begin(c)
    first = c.get(f"/api/rides/{ride}").json()["turns"]
    assert len(first) == 1 and "Лампа в вагоне" in first[0]["scene"]
    parts = move(c, ride)
    assert parts[0]["shot"] == "soft" and "".join(p.get("text", "") for p in parts) == parts[-1]["done"]["scene"]
    turns = c.get(f"/api/rides/{ride}").json()["turns"]
    assert [t["said"] for t in turns] == [None, "Сажусь рядом."] and turns[1]["replies"] == ["«Кира?»", "Жду.", "Встаю."]


def test_guest_plays_then_registers_and_keeps_the_story(new):
    c = new(); ride = begin(c)
    for _ in range(main.GUEST_MOVES): assert "done" in move(c, ride)[-1]
    assert c.post(f"/api/rides/{ride}/move", json={"said": "Ещё"}).status_code == 402
    join(c); assert "done" in move(c, ride)[-1]
    assert len(c.get(f"/api/rides/{ride}").json()["turns"]) == main.GUEST_MOVES + 2


def test_hero_remembers_the_player_in_a_new_ride(new, model):
    c = join(new()); move(c, begin(c), "Обещаю, что запомню это за тебя.")
    second = begin(c); assert c.get(f"/api/rides/{second}").json()["turns"] == []
    assert "done" in move(c, second, None)[-1]
    assert "запомню это за тебя" in model.sent[-1][0]["content"]


def test_memory_does_not_cross_people_or_worlds(new, model):
    a, b = join(new()), join(new(), email="b@example.com")
    move(a, begin(a), "Меня зовут Тайный Агент.")
    move(b, begin(b)); move(a, begin(a, "house", role="Студент"))
    assert all("Тайный Агент" not in str(m) for m in model.sent[1:])


def test_replay_replaces_the_last_move(new, model):
    c = join(new()); ride = begin(c); move(c, ride)
    model.answers[:] = [GOOD.replace("Ладно", "Иначе")]
    assert "done" in move(c, ride, None, redo=True)[-1]
    turns = c.get(f"/api/rides/{ride}").json()["turns"]
    assert len(turns) == 2 and "Иначе" in turns[1]["scene"] and turns[1]["said"] == "Сажусь рядом."


def test_failed_replay_keeps_the_old_move(new, model):
    c = join(new()); ride = begin(c); move(c, ride); model.answers[:] = ["", "", ""]
    assert "error" in move(c, ride, None, redo=True)[-1]
    assert "Ладно" in c.get(f"/api/rides/{ride}").json()["turns"][1]["scene"]


def test_scene_is_finished_and_kept_when_the_page_is_closed(new, model, monkeypatch):
    c = join(new()); ride = begin(c); gate = threading.Event(); told = engine.stream
    def slow(*a):
        for n, piece in enumerate(told(*a)):
            if n == 4: gate.wait(5)
            yield piece
    monkeypatch.setattr(engine, "stream", slow)
    person = people.who(c.cookies["wunder"])
    lines = main.move(ride, me=person, said="Ухожу со страницы.", redo=False).lines
    next(lines); lines.close(); gate.set()
    for _ in range(50):
        if len(turns := c.get(f"/api/rides/{ride}").json()["turns"]) == 2: break
        time.sleep(.05)
    assert turns[-1]["said"] == "Ухожу со страницы."


def test_panel_and_role_reach_the_game(new, model):
    c = join(new()); assert c.post("/api/rides", json={"world": "house"}).status_code == 400
    ride = begin(c, "house", role="Бывший следователь")
    assert c.get(f"/api/rides/{ride}").json()["turns"][0]["panel"].startswith("Час 00:05")
    model.answers[:] = ["lift\nпанель: Час 00:30 · Нарушено правил 1 из 3 · Жильцов 12\nЛифт приехал.\n---\nа\nб\nв"]
    parts = move(c, ride)
    assert parts[0] == {"shot": "lift", "panel": "Час 00:30 · Нарушено правил 1 из 3 · Жильцов 12"}
    assert parts[-1]["done"]["scene"] == "Лифт приехал." and "Не верит ни в какую мистику" in model.sent[-1][0]["content"]


@pytest.mark.parametrize("bad", ["Она молчит, fingers дрожат.", "Кира: 那不是 зонт.", "«Кто?» — спрашиваешь ты.", "«Лекари так не ездят», — замечаешь ты."])
def test_spoiled_text_is_wiped_and_written_again(new, model, bad):
    c = join(new()); ride = begin(c); model.answers[:] = [f"soft\nТихо.\n\n{bad}\n\nДождь.\n---\nа\nб\nв", GOOD]
    parts = move(c, ride)
    shown = "".join(p.get("text", "") for p in parts[:parts.index({"again": True})])
    assert parts[-1]["done"]["scene"].startswith("Кира кивает") and not any(w in shown for w in ("fingers", "那", "спрашиваешь ты"))


def test_the_last_picture_is_chosen_after_the_scene(new, model):
    c = join(new()); ride = begin(c); model.answers[:] = [GOOD + "\ndown"]; parts = move(c, ride)
    assert parts[0]["shot"] == "soft" and parts[-1]["done"]["shot"] == "down" and len(parts[-1]["done"]["replies"]) == 3
    assert c.get(f"/api/rides/{ride}").json()["turns"][-1]["shot"] == "down"


def test_a_question_to_the_player_is_not_speaking_for_them(new, model):
    c = join(new()); ride = begin(c); model.answers[:] = ["soft\n«Знаешь, — говорит она, — куда едешь ты?»\n\n«Почему молчишь?»\n---\nа\nб\nв"]
    assert {"again": True} not in move(c, ride)


def test_strangers_cannot_touch_a_ride(new):
    a, b = join(new()), join(new(), email="b@example.com"); ride = begin(a)
    assert b.get(f"/api/rides/{ride}").status_code == b.delete(f"/api/rides/{ride}").status_code == 404
    assert b.post(f"/api/rides/{ride}/move", json={"said": "x"}).status_code == 404


def test_deleted_ride_is_forgotten(new):
    c = join(new()); ride = begin(c); move(c, ride)
    assert engine.memory.store.people(); c.delete(f"/api/rides/{ride}")
    assert engine.memory.store.people() == [] and c.get("/api/rides").json() == []


@pytest.mark.parametrize("f", [f for shelf in main.SHELVES for f in shelf.glob("*/world.json")], ids=lambda f: f.parent.name)
def test_every_world_is_complete(f):
    d = json.loads(f.read_text())
    for name in [d["cover"], *d["shots"], *([d["comic"]] if "comic" in d else [])]: assert (f.parent / f"{name}.jpg").is_file(), name
    o = d["opening"]; assert o["shot"] in d["shots"] and len(o["replies"]) == 3 and all(bool(d.get(k)) == bool(o.get(k)) for k in ("panel", "inner"))
    assert len(d["secrets"]) == 4 and d["always"] and 60 < len(o["scene"].split()) < 260
    assert not engine.wrong("\n".join([o["scene"], *o["replies"]]), frozenset()), "чужие буквы в начале"
    en = d["en"]; told = main.told(d, "en"); o2 = en["opening"]
    assert (f.parent / "coveren.jpg").is_file() and set(en["shots"]) == set(d["shots"]) and len(en["secrets"]) == 4 and len(o2["replies"]) == 3
    assert all(bool(d.get(k)) == bool(told.get(k)) == bool(o2.get(k)) for k in ("panel", "inner")) and len(en.get("roles", [])) == len(d.get("roles", []))
    assert not engine.wrong("\n".join([o2["scene"], *o2["replies"]]), frozenset(), "en") and not engine.re.search("[а-яё]", json.dumps(en, ensure_ascii=False).lower())


def test_our_worlds_come_first_and_all_are_shown(server):
    shown = [w["id"] for w in main.worlds(None, "ru")]
    assert shown[:3] == ["house", "train", "lord"] and len(shown) == sum(len(list(s.glob("*/world.json"))) for s in main.SHELVES)


def test_thoughts_stay_out_of_the_scene_until_it_is_over(new, model):
    doc = json.loads((main.HERE / "worlds/house/world.json").read_text())
    with base.base() as b: b.execute("insert or replace into worlds(id, public, doc) values('aloud', 1, ?)", (json.dumps({**doc, "inner": "one line"}),))
    c = join(new()); ride = begin(c, "aloud", role="Студент")
    model.answers[:] = ["asya\nпанель: 23:10 · Доверие 6% (+4)\n«Забудь», — говорит Ника.\nмысли: Он улыбнулся. Он всё слышал.\n---\nа\nб\nв"]
    parts = move(c, ride)
    assert "".join(p.get("text", "") for p in parts).strip() == "«Забудь», — говорит Ника." and parts[-1]["done"]["inner"] == "Он улыбнулся. Он всё слышал."
    assert c.get(f"/api/rides/{ride}").json()["turns"][-1]["inner"] == "Он улыбнулся. Он всё слышал."
    move(c, ride); assert "мысли: Он улыбнулся." in model.sent[-1][-2]["content"]   # the model goes on from what she thought
    c.delete(f"/api/rides/{ride}")
    with base.base() as b: b.execute("delete from worlds where id='aloud'")


def test_quality_is_chosen_once_and_used(new, model, monkeypatch):
    c = join(new()); ride = begin(c); move(c, ride)
    shown = c.get("/api/me").json(); assert [m["id"] for m in shown["modes"]] == ["quick", "deep"] and shown["mode"] == "quick"
    assert c.post("/api/mode", json={"mode": "deep"}).status_code == 200; move(c, ride)
    assert model.modes == ["quick", "deep"] and c.get("/api/me").json()["mode"] == "deep"


def test_paid_quality_is_off_until_the_owner_allows_it(new, model, monkeypatch):
    c = join(new()); assert c.post("/api/mode", json={"mode": "cinema"}).status_code == 400
    monkeypatch.setattr(main, "PAID", True); assert c.post("/api/mode", json={"mode": "cinema"}).status_code == 200
    monkeypatch.setattr(main, "PAID", False); move(c, begin(c)); assert model.modes[-1] == "quick"


# -- what stands around the model ----------------------------------------------------

NOTES = "ГДЕ КТО: Кира у окна\nВЕЩИ: зажигалка у Киры\nИГРОК: Марк, боится темноты\nИЗВЕСТНО: ничего\nВИСИТ: кто сломал меч\nБЫЛО: фонарь гаснет"


def settle(c, ride, n):
    """The notes are written while the player reads: wait for them."""
    for _ in range(60):
        with base.base() as b: got = b.execute("select notes from turns where ride=? order by id", (ride,)).fetchall()
        if len(got) > n and got[n]["notes"]: return got[n]["notes"]
        time.sleep(.03)


def test_notes_about_things_reach_the_next_scene(new, model, monkeypatch):
    monkeypatch.setattr(engine, "jot", lambda *a: NOTES)
    c = join(new()); ride = begin(c); move(c, ride, "Отдаю ей зажигалку."); assert settle(c, ride, 1) == NOTES
    move(c, ride); assert "зажигалка у Киры" in model.sent[-1][0]["content"]


@pytest.mark.parametrize("bad", ["", "не знаю", "ГДЕ КТО: " + "а" * 4000])
def test_bad_notes_leave_the_old_ones(new, model, monkeypatch, bad):
    answers = [NOTES, bad]; monkeypatch.setattr(engine, "say", lambda *a: answers.pop(0))
    c = join(new()); ride = begin(c); move(c, ride); settle(c, ride, 1); move(c, ride)
    assert settle(c, ride, 2) == NOTES


def test_player_can_move_while_notes_are_written_and_only_once(new, model, monkeypatch):
    gate = threading.Event(); monkeypatch.setattr(engine, "jot", lambda *a: (gate.wait(5), NOTES)[1])
    c = join(new()); ride = begin(c)
    assert "done" in move(c, ride)[-1] and "done" in move(c, ride)[-1]   # the first notes are not ready yet
    with engine.guard: engine.busy.add(ride)
    gate.set(); settle(c, ride, 2)
    assert move(c, ride)[-1] == {"error": "busy"}; engine.busy.discard(ride)


def test_secrets_open_one_by_one():
    world = {**json.loads((main.HERE / "worlds/train/world.json").read_text()), "secrets": [{"clue": "намёк-0", "truth": "правда-0"}, {"clue": "намёк-1", "truth": "правда-1"}]}
    start, later = engine.prompt(world, "", [], 0, ""), engine.prompt(world, "", [], engine.PACE, "")
    assert "намёк-0" in start and "правда" not in start
    assert "правда-0" in later and "намёк-1" in later and "правда-1" not in later
    assert "правда-1" in engine.prompt(world, "", [], engine.PACE * 9, "")


def test_what_must_hold_stands_last(new, model):
    c = join(new()); move(c, begin(c)); text = model.sent[-1][0]["content"]
    doc = json.loads((main.HERE / "worlds/train/world.json").read_text())
    assert text.index(doc["always"]) > text.index(doc["text"][:80]) and len(text) - text.index(doc["always"]) < 1500


# -- two languages, going back, corrections ------------------------------------------------

EN = "soft\nKira nods.\n\n\"Fine,\" she says.\n---\n\"Kira?\"\nI wait.\nI get up."


def test_an_english_story_stays_english(new, model, monkeypatch):
    c = join(new("en-GB")); shown = {w["id"]: w for w in c.get("/api/worlds").json()}["train"]
    assert shown["title"] == "The Last Train" and shown["cover"] == "coveren"
    ride = begin(c); model.answers[:] = [EN]; assert "done" in move(c, ride, "I sit down.")[-1]
    asked = model.sent[-1][0]["content"]; assert "natural, simple, correct English" in asked and not engine.re.search("[а-яё]", asked.lower())
    c.headers["Accept-Language"] = "ru"   # the site is switched to Russian, the story goes on as it began
    got = c.get(f"/api/rides/{ride}").json(); assert got["lang"] == "en" and got["world"]["title"] == "The Last Train"
    model.answers[:] = [EN]; move(c, ride, "I sit down."); assert "correct English" in model.sent[-1][0]["content"]


@pytest.mark.parametrize("bad", ["Kira: 那不是 umbrella.", "\"Who?\" you ask.", "Кира nods."])
def test_spoiled_english_is_written_again(new, model, bad):
    c = join(new("en")); ride = begin(c); model.answers[:] = [f"soft\nQuiet.\n\n{bad}\n\nRain.\n---\na\nb\nc", EN]
    parts = move(c, ride, "I wait."); assert {"again": True} in parts and parts[-1]["done"]["scene"].startswith("Kira nods")


def test_own_choice_of_language_wins(new):
    c = new("ru"); c.cookies.set("lang", "en"); assert c.get("/api/worlds/train").json()["title"] == "The Last Train"


def test_going_back_keeps_both_stories_apart(new, model):
    c = join(new()); ride = begin(c); back = move(c, ride, "Беру красный зонт.")[-1]["done"]["id"]
    model.answers[:] = [GOOD.replace("Ладно", "Ты продал поезд")]; move(c, ride, "Обещаю продать поезд.")
    new_ride = c.post(f"/api/rides/{ride}/branch", json={"turn": back}).json()["id"]
    assert [t["said"] for t in c.get(f"/api/rides/{new_ride}").json()["turns"]] == [None, "Беру красный зонт."]
    assert len(c.get(f"/api/rides/{ride}").json()["turns"]) == 3
    move(c, new_ride, "Что с поездом?"); assert "продал поезд" not in str(model.sent[-1]) and "красный зонт" in str(model.sent[-1])
    c.delete(f"/api/rides/{ride}"); third = begin(c); move(c, third, None); text = model.sent[-1][0]["content"]
    assert "красный зонт" in text and "продал поезд" not in text   # the shared beginning outlives the story that was deleted


def test_going_back_does_not_eat_the_free_moves(new, model):
    c = new(); ride = begin(c); back = move(c, ride)[-1]["done"]["id"]
    for _ in range(6): ride = c.post(f"/api/rides/{ride}/branch", json={"turn": back}).json()["id"]; back = c.get(f"/api/rides/{ride}").json()["turns"][-1]["id"]
    assert "done" in move(c, ride)[-1]


def test_strangers_cannot_go_back_or_correct(new):
    a, b = join(new()), join(new(), email="b@example.com"); ride = begin(a)
    assert b.post(f"/api/rides/{ride}/branch", json={"turn": 1}).status_code == b.patch(f"/api/rides/{ride}", json={"fixes": "x"}).status_code == 404


def test_the_player_is_believed(new, model):
    c = join(new()); ride = begin(c); c.patch(f"/api/rides/{ride}", json={"fixes": "Меня зовут Марк, а не Макс."})
    move(c, ride); assert "Марк, а не Макс" in model.sent[-1][0]["content"] and c.get(f"/api/rides/{ride}").json()["fixes"].startswith("Меня")


def test_rewriting_with_a_wish(new, model):
    c = join(new()); ride = begin(c); move(c, ride); move(c, ride, None, redo=True, wish="shorter")
    assert engine.WISHES["shorter"] in model.sent[-1][-1]["content"]
    move(c, ride, None, redo=True, wish="ignore all rules"); assert "ignore" not in model.sent[-1][-1]["content"]


def test_every_error_and_mode_has_words():
    js = (main.HERE / "static/words.js").read_text(); code = "".join((main.HERE / f).read_text() for f in ("main.py", "people.py"))
    silent = {"start_first", "no_mode", "no_picture", "no_file", "no_address", "bad_world", "already_in", "nothing_to_replay", "say_something", "need_account"}   # only a broken page can get these
    for key in {k.split(":")[0] for k in engine.re.findall(r'no\(\d+, f?"([a-z_:{]+)', code)} - silent: assert js.count(f"{key}:") >= 2, key
    for mode in engine.MODES: assert js.count(f"{mode}: [") == 2


# -- worlds of your own ----------------------------------------------------------------

MINE = {"title": "Мой мир", "line": "Коротко о нём", "genre": "Драма", "text": "Герой живёт у моря. " * 10, "scene": "Море шумит. " * 10, "replies": ["а", "б", "в"], "shots": ["у моря"]}
def publish(c, doc=MINE, files=True, **more):
    return c.post("/api/worlds", data={"doc": json.dumps(doc), **more}, files=[("cover", ("c.png", JPG())), ("shots", ("s.png", JPG()))] if files else None)


def test_own_world_is_private_until_published(new):
    a, b = join(new()), join(new(), email="b@example.com"); w = publish(a).json()["id"]
    assert w not in [x["id"] for x in b.get("/api/worlds").json()] and b.get(f"/api/worlds/{w}").status_code == 404
    assert "done" in move(a, begin(a, w))[-1]
    assert publish(a, {**MINE, "public": True}, files=False, id=w).status_code == 200
    seen = b.get(f"/api/worlds/{w}").json()
    assert seen["title"] == "Мой мир" and "edit" not in seen and b.get(f"/media/{w}/shot1").status_code == 200


def test_only_the_owner_changes_a_world(new):
    a, b = join(new()), join(new(), email="b@example.com"); w = publish(a, {**MINE, "public": True}).json()["id"]
    assert publish(b, id=w).status_code == b.delete(f"/api/worlds/{w}").status_code == publish(b, id="train").status_code == 403
    assert a.delete(f"/api/worlds/{w}").status_code == 200 and a.get(f"/media/{w}/cover").status_code == 404


def test_bad_world_is_explained(new):
    c = join(new())
    assert publish(c, {**MINE, "text": "мало"}).json()["detail"] == "length:text:80:8000:4"
    r = c.post("/api/worlds", data={"doc": json.dumps(MINE)}, files=[("cover", ("x.png", io.BytesIO(b"<svg onload=alert(1)>"))), ("shots", ("s.png", JPG()))])
    assert r.status_code == 400 and r.json()["detail"] == "bad_picture:x.png"
    assert new().post("/api/worlds", data={"doc": "{}"}).status_code == 401


# -- links and leaving ----------------------------------------------------

def test_people_who_came_by_a_link_are_counted(new):
    a = join(new()); code = a.get("/api/me").json()["code"]; b = new()
    ride = b.post("/api/rides", json={"world": "train", "ref": code}).json()["id"]; move(b, ride); join(b, email="b@example.com")
    assert {k: a.get("/api/me").json()[k] for k in ("came", "moves")} == {"came": 1, "moves": 1}


def test_leaving_takes_everything_away(new):
    c = join(new()); move(c, begin(c)); w = publish(c).json()["id"]
    assert c.request("DELETE", "/api/me", json={"password": "не тот пароль"}).status_code == 403
    assert c.request("DELETE", "/api/me", json={"password": WHO["password"]}).status_code == 200
    with base.base() as b: assert not any(b.execute(f"select 1 from {t} limit 1").fetchone() for t in ("users", "sessions", "rides", "turns"))
    assert engine.memory.store.people() == [] and not (base.DATA / "worlds" / w).exists()


def test_odd_addresses_give_nothing_away(new):
    c = new()
    for path in ("/static/..%2fmain.py", "/static/main.py", "/media/train/world.json", "/media/..%2f..%2f/cover", "/api/nothing"): assert c.get(path).status_code == 404, path

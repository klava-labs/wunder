"""The film crew: every scene gets a frame, and no frame reaches the player unchecked.

director   reads the scene and plans one frame that can be drawn: who stands where, what every hand does, what must not be there
artist     draws two takes
inspector  looks at both with the plan in hand: place, people, facts, every hand, lettering
retake     the better take goes back with the exact list of corrections, up to twice; a frame that stays broken is never shown
notebook   mistakes of a world become rules that the director and the artist read next time

Who draws is up to you. WUNDER_ARTIST names a program; it gets one argument, a JSON file {"prompt", "references": [paths], "shape": "square" or "portrait", "out": path},
and must leave a picture at "out". Without it the game shows the ready pictures of the world.
Director and inspector are one model that can see: the role "crew" of the gateway, free. Or your own program in WUNDER_BRAIN: it gets a JSON file
{"system", "text", "pictures": [paths]} and prints the answer."""
import base64, json, os, re, subprocess, tempfile, threading, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import httpx
from PIL import Image

import base, economy
from base import base as db

HERE = Path(__file__).parent
TUNNEL = os.getenv("TUNNEL", "http://127.0.0.1:4000") + "/chat/completions"
COMMAND, BRAIN = os.getenv("WUNDER_ARTIST"), os.getenv("WUNDER_BRAIN")
ART = base.DATA / "art"     # files are named by the key of the picture: numbers of scenes are used again after a deletion
CREW = base.DATA / "crew"   # a folder for every world: the sheet of its hero and the notebook
TAKES, RETAKES = 2, 2
drawing, hands, writing = {}, threading.Semaphore(4), threading.Lock()   # drawing: key -> what the crew is doing now
STYLE = "Drawing style: {style}. Keep exactly this style, and the same people with the same faces, hair and clothes as in the references.\n{references}"
SQUARE = "Square frame; everything that matters stays inside the middle two thirds, both ways, because the edges may be cut off."
RULES = """Draw only the hands that are described, each with a clear thumb and four fingers; no other hands anywhere. No speech bubbles, no captions, no frame border, no watermark, no lettering except what is asked for. Everyone is an adult, fully clothed, nothing suggestive, no gore."""
SHEET = """A model sheet of the main character for the animators: the same person three times on an empty light grey background, no scenery and no furniture: full figure from the front, full figure in three-quarter view, a close portrait. Arms hang relaxed, both hands visible and correct. Facts to keep, each on the correct side of the body:
{facts}"""


def path(key): return ART / f"{key}.jpg"
def log(key): return ART / f"{key}.json"
def state(key): return "ready" if key and path(key).is_file() else "drawing" if key in drawing else ""
def making(key): return json.loads(log(key).read_text()) if key and log(key).is_file() else None
def words(name): return (HERE / f"prompts/{name}.txt").read_text()


def data(text):
    """The JSON inside an answer, or {}."""
    try: got = json.loads(text[text.index("{"):text.rindex("}") + 1])
    except ValueError: return {}
    return got if isinstance(got, dict) else {}


def think(system, text, pictures=(), quick=False):
    """One question to the director, the inspector, the guard or the keeper of the notebook. ``quick``: somebody waits, ask the model of the gateway."""
    if BRAIN and not quick:
        with tempfile.TemporaryDirectory() as t:
            job = Path(t) / "job.json"; job.write_text(json.dumps({"system": system, "text": text, "pictures": [str(p) for p in pictures]}, ensure_ascii=False))
            return subprocess.run([BRAIN, str(job)], timeout=120, check=True, capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout
    key = re.search(r"(?m)^LITELLM_MASTER_KEY=(.+)$", (Path.home() / ".wunder-tunnel/env").read_text())[1]
    seen = [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(Path(p).read_bytes()).decode()}} for p in pictures]
    body = {"model": "crew", "user": "wunder-crew", "max_tokens": 7000, "messages": [{"role": "system", "content": system}, {"role": "user", "content": [{"type": "text", "text": text}, *seen]}]}
    r = httpx.post(TUNNEL, json=body, headers={"Authorization": "Bearer " + key}, timeout=150, trust_env=False); r.raise_for_status()
    got = r.json(); economy.spent("crew", "crew", got.get("usage") or {})
    return got["choices"][0]["message"]["content"] or ""


def shoot(prompt, references, out, tall=False):
    """One take. ``references``: path -> what it is for."""
    references = {p: about for p, about in references.items() if Path(p).is_file()}
    about = "\n".join(f"Reference {n}: {text}." for n, text in enumerate(references.values(), 1))
    with hands, tempfile.TemporaryDirectory() as t:
        job, raw = Path(t) / "job.json", Path(t) / "picture"
        job.write_text(json.dumps({"prompt": prompt.replace("{references}", about), "references": [str(p) for p in references], "shape": "portrait" if tall else "square", "out": str(raw)}, ensure_ascii=False))
        try: subprocess.run([COMMAND, str(job)], timeout=240, check=True, stdin=subprocess.DEVNULL); im = Image.open(raw).convert("RGB")
        except Exception as e: print("artist:", type(e).__name__, str(e)[:200], flush=True); return None
    economy.note("crew", "picture", economy.PICTURE)
    im.thumbnail((1536, 1536)); im.save(out, "JPEG", quality=88)
    return out


def inspect(frame, facts, scene, plan, language):
    """Problems of a frame, the worst first. None: the inspector is not there."""
    try: got = data(think(words("inspect").replace("{LANGUAGE}", language), f"FACTS\n{facts}\n\nTHE SCENE\n{scene}\n\nTHE PLAN\n{json.dumps(plan, ensure_ascii=False)}", [frame]))
    except Exception as e: print("inspector:", type(e).__name__, str(e)[:200], flush=True); return None
    if not isinstance(got.get("problems"), list): return None
    return sorted(({"kind": str(p.get("kind", "")), "what": str(p.get("what", "")), "fix": str(p.get("fix", "")), "say": str(p.get("say", ""))[:80], "serious": int(p.get("serious") or 1)} for p in got["problems"] if isinstance(p, dict)),
                  key=lambda p: -p["serious"])


def weight(problems): return sum({3: 10, 2: 3}.get(p["serious"], .5) for p in problems or [])
def good(problems): return not any(p["serious"] > 1 and p["kind"] in ("hands", "facts", "place") for p in problems or []) and weight(problems) <= 3.5


def draw(key, world, place, **scene):
    """In the background. ``place``: (id of the world, its folder). ``scene``: shot, text, facts, earlier (keys of the frames before), language."""
    if not COMMAND or state(key): return
    drawing[key] = {"stage": "plan"}
    threading.Thread(target=work, args=(key, world, place), kwargs=scene, daemon=True, name="crew " + key).start()


def work(key, world, place, shot, text, facts, earlier, language):
    began, takes, plan, home = time.time(), [], {}, CREW / place[0]
    try:
        home.mkdir(parents=True, exist_ok=True); ART.mkdir(exist_ok=True)
        facts = "\n".join(filter(None, [world["text"][:2500], world.get("always", ""), facts]))
        notes = (home / "notebook.txt").read_text() if (home / "notebook.txt").is_file() else ""
        lessons = f"\n\nFROM THE NOTEBOOK OF THE STUDIO, mistakes made in this world before:\n{notes}" if notes else ""
        last = "\n".join("- " + str(m["plan"].get("moment", ""))[:200] + " Camera: " + str(m["plan"].get("camera", ""))[:200] for m in map(making, earlier[:3]) if m)
        try: plan = data(think(words("plan").replace("{LANGUAGE}", language), f"FACTS\n{facts}\n\nTHE LAST FRAMES, newest first\n{last or '-'}\n\n{text}{lessons}"))
        except Exception as e: print("director:", type(e).__name__, str(e)[:200], flush=True)

        sheet = home / "sheet.jpg"
        people = {sheet: "the model sheet of the main character: face, hair, clothes and marks"} if sheet.is_file() else {place[1] / f"{next(iter(world['shots']))}.jpg": "the main character and the style. Take nothing of the place"}
        references = {**people, place[1] / f"{shot}.jpg": "the style and the light of this world. Take nothing of the place unless the plan says so"}
        if earlier and state(earlier[0]) == "ready" and plan.get("same_place_as_last_frame", True): references[path(earlier[0])] = "the frame just before this one: the same place. Do not repeat its composition"
        what = "THE FRAME, planned by the director. Follow it exactly:\n" + json.dumps(plan, ensure_ascii=False, indent=1) if plan else "THE SCENE. Draw its last clear visual moment, seen through the eyes of the player (\"you\"), who is never shown:\n" + text
        prompt = "\n\n".join([STYLE.replace("{style}", world.get("style", "the style of the references")), what, SQUARE, RULES]) + lessons

        with tempfile.TemporaryDirectory() as t, ThreadPoolExecutor(TAKES) as both:
            def take(n, prompt, references):
                f = shoot(prompt, references, Path(t) / f"{n}.jpg")
                return f and {"file": f, "problems": inspect(f, facts, text, plan, language)}
            drawing[key] = {"stage": "draw"}
            for x in as_completed([both.submit(take, n, prompt, references) for n in range(TAKES)]):
                if x := x.result(): takes.append(x)
                if x and good(x["problems"]): break   # the first clean take goes to the player, nobody waits for the other one
            best = min(takes, key=lambda x: weight(x["problems"]), default=None)
            for n in range(RETAKES):
                if not best or good(best["problems"]): break
                wrong = [p for p in best["problems"] if p["serious"] > 1]; drawing[key] = {"stage": "retake", "note": wrong[0]["say"]}
                fixes = "\n".join(f"- {p['what']} CORRECT: {p['fix']}" for p in wrong)
                if any(p["serious"] > 2 and p["kind"] in ("place", "people") for p in wrong): new = take(TAKES + n, f"{prompt}\n\nTHE LAST TAKE WAS REJECTED. Do not make these mistakes again:\n{fixes}", references)
                else: new = take(TAKES + n, f"Correct this frame. Reference 1 is the frame: keep its composition, drawing and light, and change only what is listed.\n{{references}}\n\nCORRECTIONS\n{fixes}\n\n{SQUARE} {RULES}\n\nWhat the frame shows:\n{json.dumps(plan, ensure_ascii=False)}", {best["file"]: "the frame to correct", **people})
                if new: takes.append(new); best = min(takes, key=lambda x: weight(x["problems"]))
            shown = bool(best) and not any(p["serious"] > 2 and p["kind"] in ("hands", "facts", "place") for p in best["problems"] or [])
            with db() as b: wanted = b.execute("select 1 from turns where art=?", (key,)).fetchone()   # the scene may have been rewritten meanwhile
            if wanted and shown:
                log(key).write_text(json.dumps({"plan": plan, "takes": [x["problems"] for x in takes], "chosen": takes.index(best), "seconds": round(time.time() - began)}, ensure_ascii=False))
                part = path(key).with_suffix(".part"); part.write_bytes(best["file"].read_bytes()); part.rename(path(key))
            drawing.pop(key, None)
            print(f"crew: {len(takes)} takes, {time.time() - began:.0f} s, {'shown' if shown else 'thrown away'}:", *(f"{p['kind']}{p['serious']}" for p in (best or {}).get("problems") or []), flush=True)
    except Exception as e: print("crew:", type(e).__name__, str(e)[:200], flush=True)   # a scene without its own picture is still a scene
    finally: drawing.pop(key, None)
    learn(home, [p for x in takes for p in x["problems"] or [] if p["serious"] > 1])
    if takes and not (home / "sheet.jpg").is_file(): model_sheet(home, world, place[1], facts, language)


def learn(home, mistakes):
    """The notebook of a world is rewritten after every few mistakes."""
    with writing:
        f = home / "mistakes.json"; seen = (json.loads(f.read_text()) if f.is_file() else []) + [f"{p['kind']}: {p['what']} Right: {p['fix']}" for p in mistakes]
        if len(seen) >= 6:
            book = home / "notebook.txt"
            try: new = think(words("notebook"), f"OLD NOTEBOOK\n{book.read_text() if book.is_file() else '-'}\n\nNEW MISTAKES\n" + "\n".join(seen)).strip()
            except Exception as e: print("notebook:", type(e).__name__, str(e)[:200], flush=True); new = ""
            if 20 < len(new) < 2500: book.write_text(new); seen = []
        if home.is_dir(): f.write_text(json.dumps(seen[-40:], ensure_ascii=False))


def model_sheet(home, world, folder, facts, language):
    """Once for a world: its hero without any background, so that the place of an old picture does not leak into the new ones."""
    f, shots = home / "sheet.jpg", list(world["shots"]); best = None
    with tempfile.TemporaryDirectory() as t:
        for n in range(2):
            new = shoot("\n\n".join([STYLE.replace("{style}", world.get("style", "the style of the references")), SHEET.replace("{facts}", facts[:3000]), "No lettering, no watermark. Fully clothed."]), {folder / f"{s}.jpg": "the main character" for s in shots[:2]}, Path(t) / f"{n}.jpg")
            if not new: return
            wrong = inspect(new, facts, "No scene: a model sheet of the main character, three figures of the same person on an empty background.", {}, language)
            if best is None or weight(wrong) < best[0]: best = (weight(wrong), new)
            if best[0] <= 3.5: break
        if home.is_dir() and not f.is_file(): f.write_bytes(best[1].read_bytes())


def sweep():
    """Pictures of scenes that are no more, and the papers of worlds that are no more."""
    with db() as b: kept, worlds = {r["art"] for r in b.execute("select art from turns")}, {r["id"] for r in b.execute("select id from worlds")}
    for p in [*ART.glob("*.jpg"), *ART.glob("*.json")]:
        if p.stem not in kept: p.unlink()
    for d in CREW.glob("*"):
        if d.name not in worlds:
            for p in d.glob("*"): p.unlink()
            d.rmdir()

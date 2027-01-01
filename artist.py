"""The picture of every scene: its last moment, drawn while the player reads.

Who draws is up to you. WUNDER_ARTIST names a program; it gets one argument, a JSON file {"prompt", "references": [paths], "out": path},
and must leave a picture at "out". Without it the game shows the ready pictures of the world."""
import json, os, subprocess, tempfile, threading
from pathlib import Path

from PIL import Image

import base
from base import base as db

COMMAND = os.getenv("WUNDER_ARTIST")
ART = base.DATA / "art"   # files are named by the key of the picture: numbers of scenes are used again after a deletion
drawing, hands = set(), threading.Semaphore(3)
PROMPT = """The next frame of an illustrated story. Drawing style: {style}. Keep exactly the same style, and the same people with the same faces, hair and clothes as in the references.
{references}

WHO IS WHO AND WHERE, only so that you know how they look. Do not draw or letter anything from here that is not in the moment below, it would give the story away:
{looks}

THE SCENE. First decide from it in which room or place everybody is when it ends: it is often not the place of the references. Draw the last clear visual moment there, seen through the eyes of the player ("you"), who is never shown except for ordinary human hands:
{scene}

Show what the text says, not a portrait: the place, who stands where, the thing that matters, the light. Square frame; everything that matters stays inside the middle two thirds, both ways, because the edges may be cut off. If the text quotes something written, letter it exactly and briefly; no other words, no speech bubbles, no captions, no frame border, no watermark. Everyone is an adult, fully clothed, nothing suggestive, no gore."""


def path(key): return ART / f"{key}.jpg"
def state(key): return "ready" if key and path(key).is_file() else "drawing" if key in drawing else ""


def draw(key, world, folder, shot, scene, before):
    """In the background. ``before``: the picture of the scene before, it shows the place as it was a moment ago."""
    if not COMMAND or state(key): return
    drawing.add(key)
    threading.Thread(target=work, args=(key, world, folder, shot, scene, before), daemon=True).start()


def work(key, world, folder, shot, scene, before):
    try:
        known = list(world["shots"])
        pictures = {folder / f"{known[0]}.jpg": "the main character and the style", folder / f"{shot}.jpg": "the same world in a close mood"}
        if state(before) == "ready": pictures[path(before)] = "the moment just before this one. If the player has gone somewhere else since, take only the people from it and draw the new place from nothing"
        prompt = PROMPT.format(style=world.get("style", "the style of the references"), looks=world["text"][:2500], scene=scene,
                               references="\n".join(f"Reference {n}: {text}." for n, text in enumerate(pictures.values(), 1)))
        with hands, tempfile.TemporaryDirectory() as t:
            job, out = Path(t) / "job.json", Path(t) / "picture"
            job.write_text(json.dumps({"prompt": prompt, "references": [str(p) for p in pictures], "out": str(out)}, ensure_ascii=False))
            subprocess.run([COMMAND, str(job)], timeout=240, check=True, stdin=subprocess.DEVNULL)
            im = Image.open(out).convert("RGB")
        im.thumbnail((1536, 1536))
        with db() as b: wanted = b.execute("select 1 from turns where art=?", (key,)).fetchone()   # the scene may have been rewritten meanwhile
        if wanted:
            ART.mkdir(exist_ok=True); part = path(key).with_suffix(".part")
            im.save(part, "JPEG", quality=88); part.rename(path(key))
    except Exception as e: print("artist:", type(e).__name__, str(e)[:200], flush=True)   # a scene without its own picture is still a scene
    finally: drawing.discard(key)


def sweep():
    """Pictures of scenes that are no more."""
    with db() as b: kept = {r["art"] for r in b.execute("select art from turns")}
    for p in ART.glob("*.jpg"):
        if p.stem not in kept: p.unlink()

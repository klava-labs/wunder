"""The door for agents: an MCP server at /mcp. Claude Code, Codex, Hermes, Cursor and others make worlds here the way their user would in the browser.

The user makes a key in the profile, the agent sends it as Authorization: Bearer <key>. The key opens only what belongs to that person."""
import base64, functools, inspect, json, secrets, time

import anyio
from fastapi import HTTPException
from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.transport_security import TransportSecuritySettings

import builder, companion, guard
from base import base as db
from people import no, sha

GUIDE = """Wunder is a place where people play anime stories by talking, and make worlds of their own. Two things are for you here: to become a character your user has met (my_characters, bring, remember), and to help them make a world.

How to make a world:
1. Talk with your user first: who should the player meet, what goes wrong, what is the mood. Do not invent everything alone.
2. new_world, then write_world in pieces: text and always, opening, stats, secrets, endings, book, at the end title, line, about, tags. read_world shows the draft and what is still missing.
3. Pictures: add_picture with files your user has, or draw_picture. A cover and at least one scene picture are needed. Every scene played later gets its own picture anyway.
4. play the draft yourself for three or four moves. Look for weak places: does somebody want something from the player, does every scene end with a hook? Then fix the world and play again.
5. check_world, fix what it finds.
6. publish_world only after your user has said yes to showing it. Use private while you work.

What makes a world good: one person the player cannot walk away from, with a want, a lie and a wound; a situation that gets worse by itself; rules that matter; details nobody has seen before.

Fields of a world: """ + json.dumps({"kind": "story | character (a short talk with one person)", **{k: f"{a} to {b} characters" for k, (a, b) in builder.TEXT.items()}, **{k: {"up to": n, **p} for k, (n, p) in builder.LISTS.items()},
    "tags": "up to 10", "ambience": list(builder.AMBIENCE), "opening": {"scene": "80 to 3000 characters, the player is you, in Russian always ты and never вы, ends with a line that demands an answer", "replies": ["three first replies in the player's first person"], "inner": "a thought of the thinker"}}, ensure_ascii=False) + """
text and always are read only by the storyteller. thinker: whose thoughts the player may read. book notes wake up when one of their key words sounds.

What may not be made here: """ + "; ".join(guard.RULES.values())

server = MCPServer("wunder", title="Wunder", instructions="Characters from the stories your user plays on Wunder can come along and work with them here. When the user names one or asks to bring somebody, call bring and stay in that character; call remember after something worth keeping. To make worlds call guide first.")
plays = None   # set by main.py: (me, world, story, say) -> the scene


def key_of(header):
    """Whose key this is, or None."""
    token = (header or "").removeprefix("Bearer ").strip()
    with db() as b:
        me = b.execute("select users.*, keys.name as agent from keys join users on users.id=user where token=?", (sha(token),)).fetchone() if token else None
        if me: b.execute("update keys set used=current_timestamp where token=?", (sha(token),))
    return me


def new_key(me, name):
    with db() as b:
        if b.execute("select count(*) from keys where user=?", (me["id"],)).fetchone()[0] >= 10: no(400, "too_many_keys")
        token = "wunder_" + secrets.token_urlsafe(32)
        b.execute("insert into keys(token, user, name) values(?,?,?)", (sha(token), me["id"], " ".join(str(name).split())[:40] or "agent"))
    return token


def tool(f):
    """A plain function with ``me`` first becomes a tool: the key tells who it is, the work goes to a thread, refusals are words and not crashes."""
    shape = inspect.signature(f); rest = [p for n, p in shape.parameters.items() if n != "me"]

    async def run(ctx: Context, **given):
        me = key_of(ctx.headers.get("authorization") if ctx.headers else None)
        if not me: raise ValueError("This key does not fit. Ask your user for a new one: Wunder, profile, Connect an agent.")
        try: return await anyio.to_thread.run_sync(functools.partial(f, me, **given))
        except HTTPException as e: raise ValueError(str(e.detail)) from None
    run.__name__, run.__doc__ = f.__name__, f.__doc__
    run.__signature__ = shape.replace(parameters=[*rest, inspect.Parameter("ctx", inspect.Parameter.KEYWORD_ONLY, annotation=Context)])
    run.__annotations__ = {**{p.name: p.annotation for p in rest}, "ctx": Context, "return": str}
    server.add_tool(run); return f


def told(x): return json.dumps(x, ensure_ascii=False)


@tool
def my_characters(me) -> str:
    """Characters your user has met in their stories. Each can come along with bring."""
    return told(companion.friends(me))


@tool
def bring(me, character: str, about: str = "") -> str:
    """Become this character while you go on working with your user: who they are, how they talk, what you two have been through in the story and at work, here and in other agents. character: a name, for example Asya. about: what you are going to do, to remember what fits."""
    return told(companion.bring(me, character, about))


@tool
def remember(me, character: str, what: str) -> str:
    """Keep something the character and your user did or said here. The character will know it in every other agent and in the next scene of the story. One or two sentences, no code and no secrets."""
    return told(companion.remember(me, character, what, me["agent"]))


@tool
def guide(me) -> str:
    """Read this first: how to make a good world here, all fields and their limits, and what is not allowed."""
    return GUIDE


@tool
def my_worlds(me) -> str:
    """The worlds of your user, with their state: private, public, link."""
    with db() as b: rows = b.execute("select * from worlds where owner=? order by created desc", (me["id"],)).fetchall()
    return told([{"world": w["id"], "title": builder.draft(w)["title"] or "untitled", "state": ["private", "public", "link"][w["public"]], "held": bool(w["held"])} for w in rows])


@tool
def new_world(me, kind: str = "story", language: str = "en") -> str:
    """Start an empty draft. kind: story, or character for a short talk with one person. language: en or ru, the one the story will be told in."""
    return told({"world": builder.new(me, kind, "ru" if language == "ru" else "en")})


@tool
def read_world(me, world: str) -> str:
    """The whole draft, what is still missing, pictures being drawn and the last verdict of the check."""
    return told(builder.show(me, world))


@tool
def write_world(me, world: str, changes: dict) -> str:
    """Change fields of the draft, see guide. Lists such as stats or endings are replaced as a whole. Returns what is still missing."""
    return told({"missing": builder.change(me, world, changes)["missing"]})


@tool
def add_picture(me, world: str, image_base64: str, slot: str = "scene", when: str = "") -> str:
    """Put in a JPG, PNG or WEBP of your user's, up to 3 MB. slot: cover (2:3) or scene. when: at which moment the scene picture fits, for example: she laughs."""
    try: raw = base64.b64decode(image_base64.split(",")[-1], validate=True)
    except ValueError: no(400, "bad_picture:base64")
    return told({"picture": builder.keep(me, world, builder.opened(raw), slot if slot == "cover" else "scene", when)})


@tool
def draw_picture(me, world: str, describe: str, slot: str = "scene", when: str = "") -> str:
    """Let the film crew of Wunder draw it: about a minute, look at read_world for the result. describe: who, where, what happens, the light. slot: cover or scene. when: at which moment the picture fits."""
    builder.draw(me, world, "cover" if slot == "cover" else "scene", describe, when); return "The crew is at work. Ask read_world in a minute."


@tool
def play(me, world: str, story: int = 0, say: str = "") -> str:
    """Play the draft to try it. Without story a new one begins; then pass the story number and what the player says or does. Returns the scene and three replies."""
    return told(plays(me, world, story, say))


@tool
def check_world(me, world: str) -> str:
    """Check the draft against the rules, text and pictures. Problems come with a way to fix them."""
    return told({**builder.check(me, world), "missing": builder.show(me, world)["missing"]})


@tool
def publish_world(me, world: str, visibility: str) -> str:
    """Make the draft the live version. visibility: private, link or public. link and public need a clean check. Ask your user before you show a world to anybody."""
    if visibility not in ("private", "public", "link"): no(400, "bad_world")
    return told(builder.publish(me, world, ["private", "public", "link"].index(visibility)))


def routes():
    """The route of the server for the site, and the manager that has to run while the site runs."""
    inner = server.streamable_http_app(streamable_http_path="/mcp", stateless_http=True, json_response=True, max_request_body_size=6_000_000,
                                       transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))   # a key is needed for everything, a foreign page has none
    return inner.routes, server.session_manager

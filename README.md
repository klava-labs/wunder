<img src="docs/worlds.jpg" alt="Three posters: a girl with a broken sword on a night platform, a girl in an open lift drawn in black ink, a huge purple demon with a cup of coffee" width="100%">

# Wunder

Anime you play by talking. You say or do anything, the characters answer, the picture changes with the scene, and they remember you the next time you come.

A web app you run yourself: accounts, a catalogue of worlds, saved stories, a world editor, invite links. The interface and the worlds are in Russian. It works on a laptop and is not deployed anywhere yet.

| | |
|---|---|
| <img src="docs/play.jpg" alt="A play screen: the demon lord blushes over a tiny cup, the scene and three replies on the right"> | <img src="docs/phone.jpg" alt="The same on a phone: a black and white horror world with a red panel" width="300"> |

## What you can do

- Play five moves as a guest, then register and go on from the same line
- Tap one of three replies, edit it first, or write your own
- Leave in the middle of a scene: it is finished and kept without you
- Come back a week later: the character opens the conversation with something you did
- Build a world of your own: who lives in it, the first scene, up to six pictures
- Share a link and see how many people it brought

## How it works

```mermaid
flowchart LR
  P[Player] -->|a move| E[Engine]
  W[(World:<br/>text, pictures,<br/>secrets, rules)] --> E
  N[(Notes:<br/>who is where,<br/>who holds what)] --> E
  M[(Klava Mind:<br/>earlier moves<br/>and promises)] --> E
  E --> G[Gateway: LiteLLM]
  G --> A[Model] -. down .-> B[Backup model]
  G -->|text as it is written| C{Check}
  C -->|foreign words, wrong form,<br/>speaks for the player| E
  C --> S[Screen: picture, panel,<br/>scene, three replies]
  S --> J[Script supervisor] --> N
  S --> M
```

**Gateway** (`tunnel/`). The game asks for a role, not for a model: `move`, `scene`, `free`. Which model plays it, which one steps in when it fails, what a token costs and how much one player may spend a day is decided in one file. Reasoning is turned down on purpose: with it on, a free model once thought for 83 seconds and returned nothing.

**Engine** (`engine.py`). Builds the request, streams the answer and checks it on the way. A draft with a word in another language, or with a line spoken for the player, disappears from the screen and is written again. Only a whole turn is saved.

**Memory** (`memory.py`). The store and the search of [Klava Mind](https://github.com/klava-labs/klava-mind), on your own disk. The model sees the last six turns in full. Older ones come back when the move is about them, and promises and names always do. Every player has a separate memory in every world, and deleting a story erases it from there too.

**A world** is a folder with `world.json` and pictures: the text for the model, when to show which picture, what must never be contradicted, and four secrets.

**Accounts** (`people.py`). scrypt for passwords, hashed session keys, a limit on guessing, same-origin checks, uploaded pictures re-encoded from scratch.

## Does the model need all this?

We played twelve moves in each of three worlds on the same free model and looked at where it broke. It took off the scarf that is drawn on the heroine, and on move seven it told the secret the whole story was built on. So the engine got three parts:

- **Secrets open one by one**, every six moves. The model is not shown a closed one: what you do not know, you cannot blurt out. Until then it gets a clue to plant
- **A script supervisor.** After each scene a second call rewrites six lines: who is where, who holds what, what the player said and promised, what is known, what is open, what has been used up. It runs while the player reads, so nobody waits
- **A last check**: what must hold in this world stands at the very end of the request

Then the same twelve moves again. A stronger model judged both without knowing which was which:

| three worlds, twelve moves each | before | after |
|---|---:|---:|
| which game holds together better, each pair judged twice | 0 of 6 | **6 of 6** |
| which one would you go on playing | 3 of 6 | 3 of 6 |
| small slips counted: a repeated gesture, a picture that does not fit | 41 | 44 |

So the parts around the model keep a story in one piece. They do not make it livelier, and they do not stop a small model from repeating a gesture. That part is up to the model. One game per world is little, so read this as a direction, not as a benchmark.

## Run it

You need Python 3.11 to 3.13, Node, a running Postgres and an [OpenRouter](https://openrouter.ai) key. The free models are enough to play.

```bash
./install.sh          # packages, databases, memory; everything goes to ~/.wunder-tunnel
./start.sh            # http://127.0.0.1:8100
./tunnel/setup.sh 1   # once, while it runs: a limit of 1 USD a day per player
```

The first start prepares the search model of the memory, about 475 MB, checked against a fixed checksum.

```bash
~/.wunder-tunnel/venv/bin/pytest -q tests     # the app, with a fake model, seconds
~/.wunder-tunnel/venv/bin/pytest -q tunnel    # the gateway, with a fake provider, about a minute
```

## Not there yet

- Mail: no address confirmation and no "forgot my password"
- Payments, and money for those who bring players. Only the count is there
- A check of worlds before other people see them, terms, a privacy policy. Do not open it to the public without these
- English

The pictures were drawn with GPT Image 2.

<img src="docs/banner.jpg" alt="Wunder. Five heroes from five worlds, each drawn in its own style: a girl in black ink with a red thread on her wrist, a girl in a mustard scarf on a night train, the Dark Lord with a tiny cup, a demon queen with a goblet, a laughing hero in yellow" width="100%">

# Wunder

Anime you play by talking. A character looks at you and says something. You answer with whatever comes to mind, and the story goes where you pushed it. Come back in a week and they remember what you promised.

Every scene gets its own picture, drawn from what has just happened. Press Play and the scene is performed: each character in a voice of their own, the picture slowly moving, the words below. Then it is your turn.

It is a whole web app you run on your own machine: accounts, a catalogue of worlds, saved stories, a world editor, invite links. In English and Russian. It plays on free models.

<img src="docs/play.jpg" alt="The Dark Lord stares at a signature on his laptop that is not his, a goblin chews a chair, your finger points at the cell. On the right the scene, what he really thinks, and three replies" width="100%">

## Made for the things that usually go wrong

Anyone who has played a long story with an AI knows how it falls apart. We went through the complaints one by one.

**It forgets.** Here the last six scenes are in front of the model word for word. Everything older sits in [Klava Mind](https://github.com/klava-labs/klava-mind) on your disk and comes back when your move touches it. Promises and names always come back, even when you start that world over months later.

**It gives away the ending.** Each world has four secrets, and the model is not told a secret until its time comes. It cannot blurt out what it does not know. Until then it only has a clue to plant.

**It mixes up who holds the key.** After every scene a script supervisor writes down who is where, who has what, what you said about yourself and what is still open. You can open these notes and read them. If something is wrong, say so, and the story believes you over itself.

**The picture has nothing to do with the text.** Most games show one of a few ready pictures. Here the last moment of the scene is drawn while you read it: the note on the wall, the name in the ledger, the hand on the glass. All of them gather in an album.

**One bad scene ruins it.** Rewrite it: shorter, warmer, more action, more talk. Or go back to any earlier moment and take another turn. The story you left stays in your list, and the two never mix. None of this costs a move.

**It speaks for you.** The text is checked while it appears. If the model puts words in your mouth or slips into another language, the draft is wiped and written again before you get to the end of it.

**Everyone says exactly what they feel.** In some worlds you also see what the character thinks while saying something else.

**It costs money.** The default storyteller is a free model. A thoughtful one is free too and takes half a minute. Stronger paid ones are in the same menu, switched off until you allow them.

<table><tr>
<td width="62%"><img src="docs/memory.jpg" alt="The memory of a story: who is where, things, player, known, open, and a field to correct it"></td>
<td><img src="docs/phone.jpg" alt="Two phone screens: the front page where the Dark Lord speaks to you, and a black and white horror story"></td>
</tr></table>

## Play the scene

<img src="docs/cinema.jpg" alt="A scene playing: a black and white drawing of a girl drinking from a thermos behind a fogged window, her line below as a subtitle" width="100%">

The storyteller model casts the scene: who speaks, how old they are, how the line sounds. [Qwen3-TTS](https://huggingface.co/collections/Qwen/qwen3-tts) speaks it on your own Mac, free and offline, a few lines ahead of you. Everybody keeps their voice through the whole story. Rain, wind, a fire or the hum of a lamp runs under it. When the scene is over, pick an answer and the next one plays.

No words of your own? Roll the dice, let something happen, or ask for the ending your choices have earned.

## The worlds inside

- **Entrance 4.** Your first night as a concierge. Seven rules hang on the wall, and the last one, in red, is about the girl who just brought you tea
- **The Dark Lord's Intern.** He has to conquer the world by Friday and the spreadsheet will not add up
- **The Last Train.** She is forgetting herself. You promised to remember

You can make your own in the browser: a character, a first scene, up to six pictures. Keep it to yourself or show it to everybody and see how many people your link brought.

## How it works

```mermaid
flowchart LR
  P[Your move] --> E[Engine]
  W[(World:<br/>text, pictures,<br/>secrets, rules)] --> E
  N[(Notes:<br/>who is where,<br/>who holds what)] --> E
  F[(Your<br/>corrections)] --> E
  M[(Klava Mind:<br/>earlier scenes<br/>and promises)] --> E
  E --> G[Gateway: LiteLLM]
  G --> A[Model] -. down .-> B[Backup model]
  G -->|text as it is written| C{Check}
  C -->|foreign words, wrong form,<br/>speaks for the player| E
  C --> S[Screen: picture, panel,<br/>scene, three replies]
  S --> J[Script supervisor] --> N
  S --> D[Artist] --> S
  S --> V[Voices] --> S
  S --> M
```

- `engine.py`: one move. Gathers what the model must know, streams the scene, checks it on the way and saves only a whole turn. The scene is finished even if you close the page
- `artist.py`: the picture of a scene. It hands the text, the style of the world and the previous picture to a drawing program you name
- `sound.py`, `voice/`: cuts a scene into lines, casts it and keeps the speaking a few lines ahead
- `memory.py`: the store and the search of Klava Mind. Every player has a separate memory in every world, and deleting a story erases it there too
- `tunnel/`: the gateway. The game asks for a role such as `free` or `scene`, and one file decides which model plays it, who steps in when it fails and how much one player may spend a day
- `people.py`: scrypt for passwords, hashed session keys, a limit on guessing. Uploaded pictures are encoded again from scratch
- `worlds/`: a folder per world with `world.json` and pictures
- `static/`: the page. Plain JavaScript, no build step

## Does the model need all this?

We played twelve moves in each of three worlds on the same free model, first bare and then with the secrets, the notes and the last check around it. A stronger model compared the games without knowing which was which.

| | bare | with everything |
|---|---:|---:|
| holds together better, each pair judged twice | 0 of 6 | **6 of 6** |
| which one would you go on playing | 3 of 6 | 3 of 6 |
| small slips: a repeated gesture, a picture that does not fit | 41 | 44 |

So it keeps a story in one piece. It does not make a small model livelier. Thinking does: with hard reasoning on, the judge preferred the scene in 10 comparisons of 12, at 26 to 54 seconds instead of 9 to 15. That is why it is a choice in the corner of the screen and not the default.

One game per world is little. Read it as a direction, not as a benchmark.

## Run it

You need Python 3.11 to 3.13, Node, a running Postgres and an [OpenRouter](https://openrouter.ai) key. The free models are enough.

```bash
./install.sh          # packages, databases, memory; everything goes to ~/.wunder-tunnel
./start.sh            # http://127.0.0.1:8100
./tunnel/setup.sh 1   # once, while it runs: a limit of 1 USD a day per player
```

Voices, on a Mac with Apple Silicon (about 6 GB on disk, 2.5 GB of memory while somebody speaks):

```bash
./voice/install.sh
```

Pictures: put `WUNDER_ARTIST=/path/to/program` into `~/.wunder-tunnel/app.env`. The program gets one argument, a JSON file with `prompt`, `references` (paths of pictures) and `out`, and leaves a picture at `out`. Any image model that accepts reference pictures will do; ours takes 30 to 50 seconds a scene. Without it the game shows the ready pictures of the world.

The first start prepares the search model of the memory, about 475 MB, checked against a fixed checksum.

```bash
~/.wunder-tunnel/venv/bin/pytest -q tests     # the app, with a fake model, ten seconds
~/.wunder-tunnel/venv/bin/pytest -q tunnel    # the gateway, with a fake provider, two minutes
```

## Not there yet

- Mail: no address confirmation and no "forgot my password"
- Payments, and a share for those who bring players. Only the count is there
- A check of worlds before other people see them, terms, a privacy policy. Do not open it to the public without these

The pictures were drawn with GPT Image 2, the Russian voices were designed with Qwen3-TTS. The fonts are Golos Text, Literata and Dela Gothic One, all under the [Open Font License](static/fonts-license).

## License

[MIT](LICENSE): the code, the three worlds with their pictures, and the Russian voices. The fonts keep their own license.

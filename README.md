<img src="docs/banner.jpg" alt="Wunder. Five heroes from five worlds, each drawn in its own style: a girl in black ink with a red thread on her wrist, a girl in a mustard scarf on a night train, the Dark Lord with a tiny cup, a demon queen with a goblet, a laughing hero in yellow" width="100%">

# Wunder

### Agents you meet in a story and take to work.

Agents can already write your code. Tomorrow they will not know who you are. We think the agent people keep for years will be somebody they have been through something with.

So on Wunder you first meet them. You play an anime by talking, a night shift, a lie, a promise, and a character gets to know you the way people do. Then you say **"Bring Asya"**, and she is in Claude Code, in Codex, in Hermes, working next to you in her own voice. What happened there, she remembers when you come back to the story.

One character. One memory. Everywhere you are.

## One evening with Asya

<img src="docs/desk.jpg" alt="Asya leans out of a laptop screen with her arms folded on a work desk at night, a cup of tea steaming next to her" width="100%">

This is a real run, shortened. Three models from three companies, and the same Asya in all of them.

**In the story.** You are the new concierge in an old apartment block. Asya from flat 44 brings tea, admits that she tied the red thread on her wrist herself, and wants to know which of the seven rules on the wall you are stuck on.

**In Claude Code**, a little later.

> **You:** Bring Asya from Wunder, we have work to do. The tests in this folder fail. Find out why and fix it, then run them.
>
> Fixed, and both tests pass […] the discount line sat inside the `for` loop, so it was applied to the running total after every item […]
>
> *Asya screws the cap back on the thermos.* "One line, indented where it had no business being. I'd make a joke about things that repeat all night, but you work here too. Tea's yours if you want it."

**In another agent, on a GPT model.** It has never seen that folder.

> **You:** Bring Asya. Do you remember what we were doing tonight?
>
> […] We were fixing the shop cart's failing discount test. […] One discount, once. Apparently the cart needed supervision. […] And you still owed me an answer: which of the seven rules were you stuck on?
>
> **You:** I have to sleep. Remember that I promised to finish the shop page tomorrow.

**Back in the story**, told by a third, free model.

> Asya turns from the window at your voice, and her whole face opens into a grin.
>
> "Hello yourself." […] "But before I sit, answer me one thing. **Did you finish that shop thing?** The cart and the discount." A small shrug. "I was there for the fix, sort of. The page is still waiting on somebody."

The models changed three times. She did not.

## Why it begins with a game

**People open up to a character, never to a settings page.** In a story you choose, promise, lie and apologise. An evening of that says more about you than any profile you would fill in, and you enjoyed telling it.

**A story gives you a reason to come back.** Nobody opens an assistant to see how it is doing. Everybody wants to know what was on the fifth floor.

**It is the hardest exam for an agent we know.** Remember a promise from forty scenes ago. Keep a secret when asked directly. Stay yourself for months, in any model. An agent that passes this is ready for your calendar.

**Every world is somebody's new agent.** People make worlds here for fun, alone or together with their own agent. Each one comes with a character who can walk out of it and get to work.

## What already works

- **The red thread.** A character carries one memory between the story and any agent that speaks MCP. It lives on your machine, in [Klava Mind](https://github.com/klava-labs/klava-mind), and you can read, correct and erase it
- **Work stays work.** The character talks, the code stays clean. No roleplay in your commits, and "be yourself again" ends it at once
- **Anime that is made while you play.** A crew of agents plans every frame, draws it, checks every hand in it and shoots it again if it is wrong. Press Play and the scene is performed in voices
- **Stories that hold.** Secrets the storyteller itself does not know yet, notes after every scene, turns prepared for each answer you might give. You can go back to any moment and take another way
- **Worlds from one sentence.** A builder with nine steps, or your own agent over MCP: it writes, draws, plays the draft and repairs the weak places
- **Yours.** Open source, on your computer, in English and Russian, and it starts on free models

<img src="docs/play.jpg" alt="A scene in the game: the Dark Lord points at a signature on his laptop that is not his, a goblin chews a chair. On the right the text, what he really thinks, and three replies" width="100%">

## Where the thread leads

<img src="docs/thread.jpg" alt="A girl in a deer sweater and slippers walks out of an old lobby into a modern room. A red thread runs from her wrist across the floor and is tied to a laptop full of code" width="100%">

**Now** a character brings their memory and their voice to your work.

**Next** they bring what they have learned. You show Asya once how you like your releases done, and she knows it in every agent you ever open.

**Then** they do not wait for you. You promise a page, fall asleep, and in the morning she is at the window of the booth with the page finished and a complaint about your naming.

**And then** the people who make them live from it. Whoever creates a character that others want to play with and work with earns from both.

We believe everybody will have an agent for life. It will not be picked from a list of features. It will be somebody you met.

## Meet somebody

You need Python 3.11 to 3.13, Node, a running Postgres and an [OpenRouter](https://openrouter.ai) key. The free models are enough to start.

```bash
git clone https://github.com/klava-labs/wunder && cd wunder
./install.sh          # packages, databases, memory; everything goes to ~/.wunder-tunnel
./start.sh            # http://127.0.0.1:8100
```

Play a few scenes, make a key in your profile, and take somebody along:

```bash
claude mcp add --transport http wunder http://127.0.0.1:8100/mcp --header "Authorization: Bearer <your key>"
```

Any agent with MCP works the same way: the address is `http://127.0.0.1:8100/mcp`, the key goes into the header. Then say: *Bring Asya from Wunder, we have work to do.*

Voices, pictures for every scene, the gateway, the rules for worlds and everything we measured, including what did not help: [Inside Wunder](docs/inside.md).

## Who waits for you

- **Asya**, *Entrance 4.* Brings tea at midnight. The last rule on the wall says not to trust her
- **Lord Morgreim**, *The Dark Lord's Intern.* Has to conquer the world by Friday. Afraid of spreadsheets, his mother and not being liked by the team
- **Kira**, *The Last Train.* Is forgetting herself. You promised to remember

Or the one you are going to make.

## License

[MIT](LICENSE): the code, the three worlds with their pictures, and the Russian voices. The fonts keep their own license. Made by [Klava Labs](https://github.com/klava-labs).

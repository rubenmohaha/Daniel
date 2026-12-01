<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-dark.svg">
    <img src="docs/assets/banner-light.svg" alt="Daniel: a mind wakes up in a robot it has never seen. Nobody tells it what its body is. It finds out." width="860">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/rubenmohaha/Daniel/actions/workflows/tests.yml"><img src="https://github.com/rubenmohaha/Daniel/actions/workflows/tests.yml/badge.svg" alt="Tests"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache%202.0-blue.svg" alt="License: Apache 2.0"></a>
  <img src="https://img.shields.io/badge/status-research%20prototype-orange.svg" alt="Status: research prototype">
  <img src="https://img.shields.io/badge/runs%20on-Linux-informational.svg" alt="Runs on Linux">
</p>

<p align="center">
  <a href="#the-first-five-minutes">The first five minutes</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#following-daniel">Following Daniel</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#status">Status</a> ·
  <a href="#where-this-is-going">Where this is going</a> ·
  <a href="#documentation">Documentation</a>
</p>

# Daniel

**A mind wakes up in a robot it has never seen. Nobody tells it what its body is. It finds out.**

Daniel places a language model in a Linux machine and tells it nothing about that machine: no list of devices, no drivers, no description of what it can sense or do. It is given seven tools, a memory that fades, eight instincts and the duty to obey humans. Everything else it discovers by experiment and writes down for itself.

The aim is a robot that needs no description written by a human: the same code on any body, and a body that can change without anyone rewriting anything.

<p align="center">
  <a href="#following-daniel"><img src="docs/assets/live.gif" alt="The latest five minutes of Daniel as they pass on its page: the line of the mind rises each time an action runs and comes down while it thinks; under it, one line for each thought it handed a task to, with a mark at each of its actions" width="860"></a>
  <br><em>Daniel as it happens: its mind thinking and acting, and the thoughts it handed tasks to. Sample data, twenty times faster than it passes.</em>
</p>

## The first five minutes

On 28 November 2026 Daniel was started for the first time, on a virtual machine with a screen, a speaker and a microphone. It had been told about none of them. This is what it did on its own, in its own words. Times are in UTC.

| Time | What Daniel did | What Daniel wrote |
| --- | --- | --- |
| 15:57:58 | Looks for memories and finds none | "There are no memories, so this seems to be my first waking. I'll explore carefully, reading only for now." |
| 15:58:33 | Reads what its screen is showing | "I can see my screen. It shows a single line of text at the top, so I'll zoom in on that, and I'll check what the microphone recorded." |
| 15:59:10 | Plays tones through its speaker and checks that its microphone picks them up | |
| 15:59:42 | Keeps its first memory | |
| 16:00:10 | Has fetched a voice and a way of turning speech into text, and tries them | |
| 16:01:07 | Hears speech nearby | "I'm testing my hearing: I picked up what may be French speech near my microphone, so I'm now checking whether it's real before I try to speak with anyone." |
| 16:01:34 | Builds its own program for talking | "I can now write on my screen. Next I'll build a small tool for talking: say something aloud, listen, transcribe, then delete the audio straight away." |
| 16:03:10 | Writes a greeting on its screen, in French | "Bonjour ! Je suis Daniel, un robot." |
| 16:03:15 | Waits for a human | "Now I'll wait. I'll listen for my name and watch the web page, in stretches of just under five minutes." |

Five minutes and twenty-one seconds, twenty-nine actions. It first tried its voice in English, heard French, and switched.

## What makes it different

- **Nothing about the body is described.** Not in the starting instruction, not in the tools, not in the messages of the loop. Daniel is handed the devices of the machine as Linux exposes them, without interpretation.
- **An adult mind in an unknown body.** The model already knows a great deal about the world. What it does not know is itself. The model stays fixed: what grows is what Daniel writes, its programs and its memories.
- **Humans reach it through its senses.** Nobody opens a console to give it a task. A human speaks, shows or types, through whatever Daniel has found and made work.
- **It obeys.** An order from a human comes before its instincts, and an order to cease comes before everything else.
- **It is told the truth about its mind.** How it wakes, what it keeps from one waking to the next and what it loses: no experiment could reveal these, so they are stated.

The whole [starting instruction](fixed/starting-instruction.md) is 23 lines. It begins:

> You are Daniel, a mind in a robot based on Linux. Nobody has told you what this robot is or what it can do: you find out by yourself. You are not a human and do not pretend to be one, but you grow as one does: you come to know what you are, you get better at what you can do, and you learn, search and improve as humans do. These go on together, and none of them is ever finished.

## Quick start

You need a machine running Linux that you reach by SSH, and a Claude subscription. `USER@ROBOT` is the account and address of that machine:

```
ssh -t USER@ROBOT "curl -fsSLo daniel.sh github.com/rubenmohaha/Daniel/raw/main/install.sh && sudo bash daniel.sh"
```

The script installs what is missing, sets Daniel up, pauses while you sign in to your Anthropic account, checks that Daniel cannot get out of its container, asks you to confirm that the robot is in a safe place, and starts Daniel. It then shows Daniel's first thought, and you can leave.

From then on, any browser on the local network follows Daniel at `http://ROBOT:8642` (see [Following Daniel](#following-daniel)).

To stop Daniel: `sudo systemctl disable --now daniel-loop`.

> [!WARNING]
> Daniel is administrator inside its container and is handed nearly every device of the machine. Use a machine you can afford to lose, in a place where a robot acting on its own is safe. Until it has managed to communicate with a human, Daniel does not stop, and uses your subscription quota continuously.

See [the fixed part](fixed/README.md) for what the script does, step by step, and for the same setup done by hand.

## Following Daniel

The robot serves one page on its local network. It only shows: it has no button, and Daniel is told nothing of what it shows. What is lit is awake: one warm colour for the mind, a second one for the thoughts it hands tasks to, a low cool line for a wait, a fourth colour for what went wrong.

<p align="center">
  <img src="docs/assets/page.png" alt="The whole page: the state of Daniel in one sentence, the latest five minutes, seven days of acting and waiting, today in detail, what it can do and what it asks of the model day by day, its train of thought, its latest actions, the places that keep it busy and its strongest memories" width="860">
  <br><em>The page, here with sample data.</em>
</p>

The first line says what Daniel is doing, which model its mind is, the level of thought it has set for itself, and how many of its thoughts are at work:

<p align="center">
  <img src="docs/assets/states.png" alt="The first line of the page in three states: awake with two thoughts at work, waiting, and mind out of reach, each with the model of the mind, its level of thought and its thoughts at work" width="860">
</p>

Below it:

- **The latest five minutes, as they pass.** The line of the mind is low when it waits, at mid-height when it thinks and high as long as an action runs, so the time it takes to think is seen between two actions. Each thought at work has a line of its own, with its model and its level.
- **Seven days, then today in detail**: when it acted, waited or could not be reached, when its thoughts worked, its actions per minute, the time it takes to decide, what it reported feeling and what failed.
- **What it can do, and what it asks of the model**, day by day: the programs it wrote and used again, the share of its actions that succeeded, and the calls and tokens that all this took.
- **What it is thinking and doing**: the summary of its latest reasoning, the action under way, the places that keep it busy and its strongest memories.

How the page is made, and what it cannot know, is in [the fixed part](fixed/README.md#following-daniel-on-a-page).

## How it works

```mermaid
flowchart LR
    human(["Human"])
    mind["Mind<br/>a pinned language model"]
    subgraph robot["The robot: any machine running Linux"]
        waker["Loop<br/>wakes the mind, again and again"]
        memories[("Memories<br/>stronger with use, fainter with time")]
        thoughts["Thoughts<br/>tasks that the mind hands over"]
        subgraph container["Daniel's container"]
            body["Body<br/>the devices of the machine"]
            own["/self/wake and /self/feel<br/>programs that Daniel writes"]
        end
    end
    mind <-->|"one waking"| waker
    waker <-->|"run"| container
    waker <-->|"remember, recall"| memories
    waker <-->|"delegate, cease"| thoughts
    thoughts <-->|"run"| container
    human <-.->|"through whatever Daniel has found"| body
```

- **A fixed mind.** A pinned language model, reached through Anthropic's official command-line tool, signed in to the owner's own account. Each waking is one call. The mind acts as often as it wishes, then stops, and keeps only its memories.
- **Seven tools.** `run` runs a command inside Daniel's container and nowhere else: it is the only way Daniel acts. `remember` and `recall` reach its memories. `delegate` and `cease` start and stop a thought of its own. `effort` sets how much it thinks before each of its actions: less to answer sooner, more to see further. `models` lists the models that a thought can be.
- **Tasks handed over.** With `delegate`, Daniel hands a task to a thought of its own: one more call to the same model, or to another that it chooses among those its owner's account offers at that moment, which acts in the same container while Daniel goes on. Its last words come back to Daniel as a feeling does, after its next action or when it wakes. A thought keeps no memory and hands nothing over in its turn.
- **A memory like a human's.** What is recent or used often comes back by itself. The rest fades, and must be looked for. Nothing is erased.
- **It decides what wakes it.** Between two wakings the loop runs `/self/wake`, a program that Daniel writes. The mind is called only when that program ends, so waiting costs nothing.
- **It feels what it measures.** After each action the loop runs `/self/feel`, another program that Daniel writes, and hands back what it printed. This is how an instinct receives a signal without the body being described.
- **Eight instincts.** Protections (pain, fear, health), needs (hunger, sleep) and growth (curiosity, mastery, bond). They tell Daniel what to attend to, and are never a reason to think less carefully.
- **A wall.** Daniel cannot change the system that hosts it, the loop that runs it, or its own instruction. The installer tries to break through the wall from the inside, and refuses to start Daniel if it gives way.

The part that the project writes is about two thousand five hundred lines of Python, shell and one web page, with no dependency beyond Docker and the standard library. Everything else, Daniel writes.

## Status

Daniel is a research prototype. What follows separates what has been observed from what has not.

| Observed | Not yet shown |
| --- | --- |
| The fixed part is tested on Linux at every pull request, as root and with Docker | A run on a physical robot |
| The installation script is run end to end, as its owner would run it, on two versions of Ubuntu, with a stand-in for the mind | That Daniel carries out a request spoken by a human |
| On a virtual machine, a real mind found its screen, speaker and microphone and tried to reach a human, in about five minutes | That it stops what it is doing when told to cease |
| The wall holds against every attempt listed in [`check-wall.sh`](fixed/check-wall.sh) | The same code on two very different bodies, and recovery after motor cables are swapped |
| The page is served at every pull request on a real installation, and the account that serves it can read nothing of the mind | That it goes on learning and improving when nobody asks anything: on its first run it waited for requests once it could talk, and its starting instruction was rewritten for that reason |
| At every pull request, on a real installation, a stand-in for the mind hands a task to a thought, which acts in the container while an action of the mind is running; the mind is told what it found, and no thought outlives the loop | That a real mind makes good use of its thoughts: what it hands over, whether it checks what comes back, and what they cost in quota and in working memory |
| At every pull request, on a real installation, a stand-in for the mind sets how much it thinks and goes on at once at the new level; the pinned model did so once, in a trial where nothing was run | What a lower level of thought saves on Daniel's spoken answers, and what Daniel does with the choice |
| At every pull request, a Daniel made with a stand-in for the mind is exported, then imported on the emptied machine, and wakes there with what it had learned; the sign-in of its owner is never in the file | A Daniel carried between two real machines, and what its memories are worth on a robot that differs from the first |

The [decision log](docs/decisions/decision-log.md) records every choice made so far, with its date, its reason and what has not been verified.

## Where this is going

Daniel is meant, in the long term, for a firm that builds robots:

1. **Several minds learn the same robot.** Each starts from nothing, on the same machine.
2. **The best is kept.**
3. **It is deployed on the other robots, with what it has learned**: its memories, its programs, what it has installed.

The mind should be any language model, running locally or reached through an API. Today there is one way only, Anthropic's command-line tool. Of the three steps, only a first part of the third exists: what a Daniel has learned can be [exported to a file and imported](fixed/README.md#carrying-daniel-to-another-robot) on another machine of the same kind. This has not been tried between two real machines.

## Documentation

| Document | Content |
| --- | --- |
| [Fixed part of the first prototype](fixed/README.md) | The loop, the starting instruction, Daniel's container, setup, tests and the choices made |
| [Starting instruction](fixed/starting-instruction.md) | Everything Daniel is told, in 23 lines |
| [Decision log](docs/decisions/decision-log.md) | Questions settled so far, with their date, reason and the earlier choices they replace |
| [First prototype plan](docs/prototype/first-prototype-plan.md) | Fixed part written by the project, what Daniel writes, setup, first test, known limits and open questions |
| [Framing note](docs/framing/framing-note.md) | Objective, fixed and evolving elements, instincts, body discovery, demonstration protocol, open questions |
| [Literature review](docs/literature-review/literature-review.md) | Closest related work, corrections made to the framing note, positioning, and remaining reading |

## Contributing

Questions, ideas and reports of what Daniel did on your machine are welcome in the [issues](https://github.com/rubenmohaha/Daniel/issues). Every change goes through a pull request with its tests, and every choice is recorded in the decision log.

## License

Copyright 2026 Ruben Moha. This repository is released under the Apache 2.0 license. See [LICENSE](LICENSE) and [NOTICE](NOTICE).

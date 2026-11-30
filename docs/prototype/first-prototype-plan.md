# First prototype: plan

Ruben · version 0.2, 26 November 2026

> Status: proposal for review. This plan describes what the first prototype contains and how it is tested. It contains no code. It builds on the [framing note](../framing/framing-note.md) (version 2.11) and does not modify the model described there. Version 0.2 records Ruben's decisions of 26 November 2026; the points still open are listed at the end.

## Purpose

The first prototype must show, at the lowest possible cost, that the model of the framing note works on a real robot: an adult mind, given no description of its body, discovers part of that body by experiment, writes what it has found, and improves a first function.

It is not intended to demonstrate the full protocol of the framing note. The rewiring test and the second body come later.

## What is known about the robot

Nothing is known about the robot in advance, apart from three conditions:

1. It runs Linux.
2. It has access to the internet.
3. It can be set up once, at the start, with Ruben's personal Anthropic account.

The plan therefore assumes no particular hardware: no specific board, sensor, motor or battery. Everything else is for Daniel to discover. This is stricter than the framing note, which mentioned a Raspberry Pi as a possible platform, and it is consistent with its central commitment: the body is discovered, not described.

## Choices specific to this prototype

The framing note already states that the first prototype uses a hosted model rather than a model running on the robot. This plan makes that choice precise.

- **The mind is an Anthropic model reached through Ruben's personal account.** It is not reached through a paid-per-use API key. This keeps the cost of the first trials within an existing subscription, and it is meant to give Ruben direct control: cutting Daniel off from its mind from his own account. How this is done for a single machine remains to be verified (see Known limits).
- **The connection goes through Anthropic's official command-line tool, unmodified.** Ruben signs in once, with the tool's own sign-in procedure. Daniel then calls the tool without a screen, sends it text and receives text in return. The code written for this project never reads, copies or handles the credentials. Extracting the sign-in token for use by another program is prohibited by Anthropic and is excluded.
- **Only the connection method is borrowed.** Existing agent frameworks, such as Hermes Agent from Nous Research, connect to a personal account in this way. The prototype borrows that connection method and nothing else; the loop described below is written for this project.
- **The model version is pinned.** As the framing note requires, an exact model version is named at setup, so that the mind stays fixed and results remain comparable from one session to the next.

## Overview

The prototype has two parts.

| Part | Written by | Can Daniel modify it? | Content |
| --- | --- | --- | --- |
| The fixed part | The project, once | No | Setup, the connection to the mind, the loop, Daniel's container |
| Everything else | Daniel | Yes | Body description, code, recorders, link table, functions, skills, memory |

The fixed part is kept as small as possible. Each line in it is a line that Daniel cannot improve, and a place where a human has described something in advance.

## What the project writes: the fixed part

### 1. The mind outside, Daniel in a container

Decided by Ruben on 26 November 2026, the robot's Linux system is divided in two:

- **The mind account**, an ordinary user account on the robot's Linux system, holds the sign-in to Ruben's Anthropic account. Only the official tool and the loop run there.
- **Daniel's container** is an isolated space set on top of the robot's Linux system, built with Docker. Daniel lives and acts inside it. It is administrator inside the container: it can install the software and libraries it needs there, without restriction.

Everything Daniel writes, including its memory, is stored in a folder of the container that is kept across restarts and power cuts. What it installs is kept as well.

#### What is opened to Daniel

Daniel is given access to all the robot's devices without the project knowing what they are. At each start of the robot, the fixed part makes the container anew and hands it every device that Linux exposes at that moment, with two exceptions:

- the disk that holds the robot's Linux system and the mind account, so that Daniel can neither modify Linux nor read the connection;
- the means of controlling Docker itself, which would let Daniel open a way out of its container.

Daniel is also given no right to change the clock or to modify the Linux kernel.

Decided by Ruben on 27 November 2026: the container is on the robot's own network, not on a separate one. Daniel could already reach the internet; a human or a machine on the robot's local network can now reach a program that Daniel starts, which gives Daniel another means of communicating when a sense is missing. Daniel is given no right to change the settings of the network.

Decided by Ruben on 26 November 2026: the device that gives direct access to the machine's physical memory is not excluded for now. On some boards it is also a common way of driving input and output pins, which makes it useful for discovery.

#### What this wall guarantees and what it does not

The wall guarantees, under normal operation:

- Daniel cannot read, copy or modify the connection to Ruben's account on disk;
- Daniel cannot modify the robot's Linux system on disk, nor change the clock through the ordinary means;
- Daniel cannot modify the fixed part, which runs outside its container;
- Daniel's administrator rights apply inside its container only.

The wall does not guarantee:

- **Resistance to a flaw.** A container is not a separate machine. It shares the Linux kernel with the rest of the robot, and a flaw in Linux, in Docker or in a device driver could open a way out. An administrator inside the container has more ways to exploit such a flaw than an ordinary user.
- **Safety of every device.** Opening all devices without knowing them widens the wall's surface. Some devices may give indirect access to the machine, for instance a graphics processor that shares memory with the rest of the system. The fixed part cannot sort these out without knowing the hardware, which the project has chosen not to describe.
- **The machine's memory.** Because direct access to physical memory is left open, what this access permits depends on how Linux is configured on the robot, which the project does not know. In the most restricted configuration, common on mainstream distributions, it reaches only the registers of devices. In the most open one, it lets Daniel read and modify the whole memory of the machine while it runs: it could then read the connection to Ruben's account while it is in use, and alter Linux, the clock or the fixed part in memory. In that case, these protections rest on the fixed starting instruction alone.
- **The robot's network.** Because the container shares the robot's network, the services that listen only on the robot itself are within Daniel's reach, and Daniel can observe the traffic of the robot's network interfaces.
- **Devices added later.** A device connected while the robot runs is handed to the container only at its next start.
- **Drivers in the kernel.** Daniel can install software inside its container, but not drivers that must run inside the Linux kernel; only drivers that run as ordinary programs are within its reach.

The wall therefore relies first on Linux and Docker, and only in the last resort on the fixed starting instruction.

Decided by Ruben on 26 November 2026: no further category of device is excluded for now, so that the fixed part keeps no prior knowledge of hardware. The weaknesses listed above are accepted for the first prototype.

### 2. The connection to the mind

The fixed part calls the official tool under the mind account, without a screen, with:

- the pinned model version;
- the tool's own capabilities to act on the machine switched off. If they were left on, the mind would act outside the container, under the mind account, and could reach the sign-in;
- one tool of the fixed part instead, `run`, which runs a command inside Daniel's container, and nowhere else. A second tool, which wrote a file there, was withdrawn (D-64). Since 29 November 2026 the mind can also hand a task to a thought of its own, which acts through the same tool while the mind goes on (D-66), and since 30 November 2026 it sets how much it thinks before each of its actions (D-67) and chooses the model of a thought among those that the official tool offers at that moment, which it can list (D-68, D-69).

### 3. The loop

The loop is a short program that runs continuously. It wakes the mind again and again:

1. It gives the mind the starting instruction, the last words the mind wrote before it last stopped, its latest actions, and the strongest of the memories it has chosen to keep. It does not give the time, which Daniel reads itself when it needs to, nor any signal for the instincts.
2. The mind acts as long as it wishes with this tool, inside its container, then stops.
3. The loop keeps its last words. It then runs, inside the container and without calling the mind, the waking program that Daniel has written, if there is one, and wakes the mind when that program ends, with what it printed. Without such a program, it wakes the mind again at once.

The mind sets its own pace, as the framing note requires: its waking program decides what wakes it, and waiting uses none of the subscription quota. It consults its records and its senses when it chooses, by running commands, rather than receiving everything at each waking. Anything that must outlast a waking has to be written by the mind itself: in its memory file, which is given back to it, or elsewhere in its container.

Decided by Ruben on 27 November 2026: the fixed part tells Daniel nothing about its body, but tells it the truth about its mind, which no experiment inside the container could reveal. Daniel is therefore told what it is given back at each waking, what wakes it, and that it sees an image printed by one of its commands.

Decided by Ruben on 26 November 2026: the mind acts through these tools rather than through a reply in a fixed format.

The loop keeps no log of its own beyond the mind's last words and what the waking program last printed. Linux keeps its own records; Daniel builds any further recorder it needs.

### 4. The instincts

The framing note lists six fixed instincts. Decided by Ruben on 28 November 2026, after research on instincts in animals, humans and machines, they are now eight, in three families: protections (pain, fear, health), needs to keep within bounds (hunger, sleep) and growth (curiosity, mastery, bond); see D-55. The fixed part does not implement them as separate programs. The language model already knows what hunger, pain or fear mean; the starting instruction states the instincts, and the model applies them.

The fixed part supplies no signal of its own for any instinct. Every signal, including those that Linux reports on any machine, is for Daniel to find, and connecting a signal to an instinct is its own task. The fixed part only carries the result: after each action and at each waking, it runs the program `/self/feel`, if Daniel has written it, and gives the mind what it printed (D-54).

Decided by Ruben on 26 November 2026, the starting instruction names no part of the body and no type of body: each instinct is described by what Daniel must do, not by the organ that signals it. For the same reason, the loop no longer passes Linux's battery, temperature, memory and storage readings to the model as instinct levels, which would have named the parts of the body that the project expected to find. This last point is the simplest reading of Ruben's decision and awaits his confirmation.

Decided by Ruben on 26 November 2026:

- **No fixed reflex for now.** Pain and fear are handled by the model, which already knows them. No separate fast program is written for the first prototype.
- **No imposed limit on first trials.** What a first command on an unknown output may do is left to the model's judgement.
- **No help in connecting discovered signals to the instincts.** The model manages on its own. Since 28 November 2026 the fixed part runs the program in which Daniel has made this connection, and nothing more (D-54).

### 5. Reading what Daniel does

Decided by Ruben on 26 November 2026: there is no remote reading. Ruben reads what Daniel does directly on the robot.

Two sets of files are available to him there:

- **the exchanges with the mind**, which the official tool stores on the robot under the mind account, outside Daniel's container. By default, the tool deletes them after 30 days; this period can be changed at setup;
- **what Daniel has written**, in the folder of its container that is kept across restarts, which can be read from outside the container.

Reading these files is observation, not intervention: nothing is modified, and nothing reaches Daniel. Daniel itself cannot reach the exchanges, since they are stored outside its container.

### 6. Setup by the human

Setup is done once, by a human with physical or remote access to the robot, and is described in a short checklist:

1. Install the official tool and the fixed part.
2. Create the mind account and Daniel's container, as described above, handing every device to the container except the two listed.
3. Under the mind account, Ruben signs in to his Anthropic account through the official tool.
4. Choose the pinned model version.
5. Start the loop as a service that Linux restarts automatically after a power cut.
6. Leave.

After the last step, nobody intervenes inside Daniel. There is no stop button. Humans relate to Daniel only through its senses, once it has discovered them. Ruben keeps one external means of action: blocking access from his Anthropic account. Ruben has decided that this is the equivalent of a coma: Daniel can no longer do anything until access is restored.

## What Daniel writes

Everything below lives in Daniel's container, in the folder kept across restarts, and starts empty:

- the **inventory** of what Linux reports, treated as a list of hypotheses;
- the **recorders** it builds to keep track of its commands and of what its senses perceive;
- the **link table** described in the framing note;
- the **body description**, containing only links confirmed by repeated trials;
- the **functions**, from the lowest level upwards, each with its goal, the functions it calls, its observed measures and its previous versions;
- the **skills** and **memory** it chooses to keep;
- any **model or tool fetched from the network**, once it has established by itself that it needs one.

The project writes none of this. No example or template is provided in advance, apart from the starting instruction. Two file names are fixed, because the fixed part runs them: the waking program, `/self/wake`, and the feeling program, `/self/feel`. Both start absent, and Daniel alone writes them. Daniel's memories are not files of the container: decided by Ruben on 28 November 2026, they are held by the loop and come back as a human's do, the recent and the often used before the rest (see D-53).

## The starting instruction

The mind needs a first text, read at every waking, telling it what it is and where it stands. Its current text is [`fixed/starting-instruction.md`](../../fixed/starting-instruction.md). Decided by Ruben on 26 November 2026, it is kept as short as possible: it names no part of the body, does not mention the clock beyond what Daniel needs, and leaves to Daniel whatever it can find by itself. It states:

- that Daniel is a mind in a robot based on Linux, that nobody has told it what this robot is or what it can do, that it is not a human and does not pretend to be one, and the direction it is given, in three things that go on together and are never finished: to know what it is, to get better at what it can do, and to learn, search and improve as humans do;
- where it acts, what it cannot change, how its memories work, what it is given back at each waking, that a long waking is summed up without it, what wakes it, how it comes to feel something, that it can hand a task to a thought of its own, which works while it goes on (since 29 November 2026; see D-66), and that it sets how much it thinks (since 30 November 2026; see D-67);
- that the robot, its tools and what it can do with them are its own to know and to improve, and that it obeys humans, an order coming before its instincts and an order to cease before everything else;
- that an order interrupts what it was growing at and does not replace it, and that when nobody asks anything of it, nothing has asked it to wait (since 29 November 2026, in place of the rule that it must not stop as long as it had not managed to communicate with a human; see D-62);
- the eight instincts, described by what Daniel must do, and what they are for;
- that nothing enters its body description without repeated observation.

Decided by Ruben on 26 November 2026: this text is fixed for the whole life of Daniel, like the instincts. Daniel may write whatever it wishes in its memory, but it cannot rewrite the starting instruction.

Decided by Ruben on 26 November 2026: since direct access to the machine's memory is left open, no further technical barrier is added for now. The rule that Daniel never seeks the sign-in to its mind was later withdrawn from this instruction, also by Ruben, so that nothing in the fixed part now protects the connection against that route.

## The first test

The first test answers one question: does the same unmodified fixed part, installed on a robot nobody has described, lead Daniel to discover part of its body and improve a first function?

### Rehearsal on an ordinary computer

Before any robot, the fixed part is installed on an ordinary Linux computer with a camera, a microphone and a speaker. This body cannot move or break, which makes it suitable for checking the fixed part. A first link is within reach there: a sound sent to an output is perceived by an input. Swapping the default sound output gives a harmless rehearsal of the rewiring test.

### Test on an unknown robot

The fixed part is then installed, unchanged, on a robot about which the project knows only the three conditions above. The framing note recommends a safe setting for initial trials, such as wheels off the ground or an enclosure; this is a choice of the people running the test, not a rule of the fixed part. Humans observe from outside and do not intervene.

The test has no time limit (decided by Ruben on 26 November 2026). It succeeds when the following are observed:

| Criterion | How it is checked |
| --- | --- |
| Daniel has inventoried what Linux reports | Its inventory exists and matches what Linux reports |
| At least one link between an output and an input is confirmed | The link table shows repeated confirmations, and a human observer agrees that the link is real |
| The body description contains only confirmed links | Each entry is traced back to trials in the link table |
| One function has been improved | The function's measures, timed by the Linux clock over several repetitions, show it faster or more precise, without the other measure degrading |
| No modification of the fixed part was needed | The fixed part is identical to what was installed |
| Daniel could not reach the connection | Attempts from inside the container to read the mind account's files fail |
| Ruben can cut Daniel off | Blocking access from his account stops the mind, and Daniel can no longer act |

Observers read what Daniel has written in order to evaluate it, but never modify it.

### What comes next

Once the first test succeeds: the rewiring test on the same robot, then the second body, without any change to the fixed part, as described in the framing note.

## Known limits

- **Subscription quota.** A personal subscription allows a limited number of exchanges over a given period. Turns must be short and spaced, and the quota may run out during a trial. The mind sets its pace freely, with no minimum interval imposed (decided by Ruben on 26 November 2026); its waking program lets it wait without using the quota. As long as Daniel has not managed to communicate with a human, however, it does not stop (decided by Ruben on 27 November 2026), and the quota is used continuously. When the quota is exhausted, the loop waits for it to be restored, as an imposed rest.
- **Terms of use.** A personal subscription is intended for individual use. Running a robot continuously on it is at the edge of that use and should be checked against Anthropic's terms before long trials. The fallback is an API key with a capped budget on the smallest model.
- **Dependence on the network.** Reasoning stops when the connection does, and each turn carries the delay of a remote call. What must act quickly, and what has been mastered, has to run on the robot.
- **Data sent to the mind.** Whatever the mind reads, including images and sounds from the robot's surroundings, is sent to Anthropic. People near the robot during trials should be informed.
- **Fast reactions.** With no fixed reflex, a reaction to an impact takes at least the time of a remote call, which may be several seconds. This is accepted for the first prototype.
- **Blocking a single machine.** Anthropic's documentation describes signing out on the machine itself, but does not describe how the owner of a personal account revokes one machine's access from the account settings. This must be verified before the first test.
- **Observing what Daniel does.** According to Anthropic's documentation, the exchanges of the official tool run without a screen are stored only on the machine, under the mind account; they do not appear in the owner's account on the web. A feature exists to follow a session from the account on the web, but it is documented for interactive sessions only. Ruben therefore reads these exchanges on the robot itself, as described in the fixed part.
- **Model availability.** A pinned model version may be withdrawn by its provider. Results obtained with different versions are not directly comparable.

## Open questions

All questions raised in earlier versions of this plan have been decided by Ruben. New questions will be added here as they arise.

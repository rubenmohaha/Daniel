#!/usr/bin/env python3
"""How much the mind thinks before each of its actions: a level that it sets itself.

The mind thinks at one of five levels, those of the official tool: `low`,
`medium`, `high`, `xhigh`, `max`. Less thought answers sooner, more thought
sees further. It begins at `medium`, and changes its level with the tool
`effort` (see daniel_body.py). The level is kept by the loop, next to the
mind's last words, and stays from one waking to the next.

The official tool sets the level of a call when it gives the mind a message,
never between two actions that follow one message. So that a change holds at
once, the loop has the official tool stop the mind right after the call of
`effort`, with a command that the tool runs after that call (a hook, named in
--settings), and starts it again in the same exchange, at the new level (see
`wake` in daniel_loop.py). The mind loses nothing of its waking, and no call
to the model is made for the change itself.

This program is that command: `daniel_level.py MIND LEVEL`, where LEVEL is
the level at which the mind was started. It asks for the stop when the level
that the mind has set is another one, and leaves a mark for the loop.

A level at which the mind cannot be reached right after it has set it is
given up: the loop goes back to the level before, and tells the mind at its
next waking. A mind must not be able to put itself to sleep for good.

A thought of the mind is started at the level that the mind gives it with the
task, or at the level of the mind at that moment (see daniel_thoughts.py). It
does not change it.
"""

import json
import os
import shlex
import sys

import daniel_memory as memories

LEVELS = ("low", "medium", "high", "xhigh", "max")
AT_FIRST = "medium"
ONE_OF = ", ".join(f"`{level}`" for level in LEVELS)
STORE = "level.json"     # the level that the mind has set, and the one that was given up, if any
PAUSED = "level.paused"  # present once the official tool has been asked to stop the mind for a change
TOOL = "mcp__body__effort"
WHY = "the loop sets your level of thought"  # the official tool gives this to the mind, after words of its own


def kept(mind):
    try:
        with open(os.path.join(mind, STORE)) as f:
            found = json.load(f)
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) and found.get("level") in LEVELS else {}


def now(mind):
    """The level at which the mind thinks."""
    return kept(mind).get("level", AT_FIRST)


def choose(mind, level):
    """Set the level of the mind. Return (what the mind is told, whether it was refused)."""
    if level not in LEVELS:
        return f"[not set: your level of thought is one of {ONE_OF}]", True
    before = now(mind)
    if level == before:
        return f"You think at `{level}` already.", False
    memories.keep(mind, STORE, json.dumps({"level": level}))
    return f"Your level of thought goes from `{before}` to `{level}`.", False


def told(mind):
    """What the mind is told of its level when it wakes. None as long as it has never set it."""
    found = kept(mind)
    if not found:
        return None
    line = f"Your level of thought: `{found['level']}`"
    if found.get("left") in LEVELS:
        line += f". You could not be reached at `{found['left']}`: the loop went back."
    return line


def give_up(mind, level, before):
    """The mind could not be reached at the level it has just set: go back to the one before."""
    memories.keep(mind, STORE, json.dumps({"level": before, "left": level}))


def heard(mind):
    """The mind has been told of the level that was given up: it is not told again."""
    found = kept(mind)
    if "left" in found:
        memories.keep(mind, STORE, json.dumps({"level": found["level"]}))


def watch(mind, level):
    """The settings with which the official tool stops the mind when its level is no longer `level`."""
    command = shlex.join([sys.executable, os.path.abspath(__file__), mind, level])
    return json.dumps({"hooks": {"PostToolUse": [{"matcher": TOOL, "hooks": [{"type": "command", "command": command}]}]}})


def paused(mind):
    """Whether the official tool was asked to stop the mind for a change of level. The mark is removed."""
    try:
        os.remove(os.path.join(mind, PAUSED))
    except OSError:
        return False
    return True


def main():
    mind, level = sys.argv[1:3]
    if now(mind) != level:
        memories.keep(mind, PAUSED, "")
        print(json.dumps({"continue": False, "stopReason": WHY}))


if __name__ == "__main__":
    main()

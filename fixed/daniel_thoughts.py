#!/usr/bin/env python3
"""The thoughts of the mind: tasks that Daniel hands over, carried out while it goes on.

With the tool `delegate`, the mind hands a task to a thought of its own. A
thought is another call to a model, through the official tool, with an
instruction of its own (thought-instruction.md) and the task as its message.
The model is that of the mind, unless the mind chose another for it: the
tool `models` shows the mind those that the official tool offers.
It acts in the same container, with the tool `run`, and looks in Daniel's
memories with the tool `recall`, without changing them: what must last is
kept by the mind itself. It hands nothing over in its turn.

The mind does not wait for it. When a thought stops, its last words are given
to the mind after its next action, or when it wakes, as what it feels is. The
mind takes a task back with the tool `cease`.

A thought is woken in the same folder as the mind (see `wake` in
daniel_loop.py). The official tool stores its exchange under an id that this
program chooses, which ends with a mark and the number of the thought: the
page that follows Daniel tells it by that from an exchange of the mind.

Each thought has a folder in the state of the loop, under `thoughts/`, named
by its number:

  task.json  the task, when it was handed over, the level at which the thought thinks,
             and its model when it is not that of the mind
  lock       held by the program that carries the thought out, as long as it lives
  pid        the number of that program
  cease      present once the mind has asked that the thought stop
  end.json   how it ended, and its last words
  given      present once the mind has been told
  journal    its actions, apart from those of the mind

This program carries one thought out: `daniel_thoughts.py NUMBER`. It is
started by the body's tools, under the mind account, with the configuration
of the loop (see daniel_loop.py). It ends with the loop: a thought does not
outlive it.
"""

import fcntl
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import uuid

import daniel_memory as memories

FOLDER = "thoughts"
WORKDIR = os.path.join(FOLDER, "workdir")  # where the thoughts were woken at first, and where the models are still listed from
MARK = "da71e1"      # the id of the exchange of a thought ends with this mark, then with its number
WORDS_LIMIT = 16000  # characters of a thought's last words given to the mind
TASK_SHOWN = 120     # characters of its task shown to the mind that wakes while it is at work
KEPT = 30            # thoughts kept once the mind has been told of them; earlier ones are removed
CEASE_WAIT = 15      # seconds given to a thought to stop when asked, before it is killed

started = []  # the programs started by this one, so that none stays behind once it has ended


def session(number):
    """An id for the exchange of a thought, as the official tool takes them, that ends with the mark and its number."""
    return f"{str(uuid.uuid4())[:24]}{MARK}{number % 10 ** 6:06d}"


def is_session(ident):
    """Whether an id is that of the exchange of a thought, and not of the mind."""
    return isinstance(ident, str) and re.fullmatch(r"[0-9a-f-]{24}" + MARK + r"\d{6}", ident) is not None


def place(mind, number, name=""):
    """The folder of a thought, or one of its files."""
    return os.path.join(mind, FOLDER, str(number), name)


def folders(mind):
    try:
        return sorted(int(name) for name in os.listdir(os.path.join(mind, FOLDER)) if name.isdigit())
    except FileNotFoundError:
        return []


def numbers(mind):
    """The thoughts that the mind has handed a task to, in order."""
    return [number for number in folders(mind) if os.path.exists(place(mind, number, "task.json"))]


def read(mind, number, name):
    try:
        with open(place(mind, number, name)) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def mark(mind, number, name):
    open(place(mind, number, name), "w").close()


def at_work(mind, number):
    """Whether the program that carries a thought out still lives: it holds the lock as long as it does."""
    for program in started:
        program.poll()
    try:
        lock = os.open(place(mind, number, "lock"), os.O_RDWR)
    except OSError:
        return False
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return True
    else:
        return False
    finally:
        os.close(lock)


def working(mind):
    return [number for number in numbers(mind) if at_work(mind, number)]


def end(mind, number, how, words=None, **more):
    """Write how a thought ended: stopped, limit, ceased, cut or unreachable."""
    memories.keep(place(mind, number), "end.json",
                  json.dumps({"ended": time.time(), "how": how, "words": words, **more}, ensure_ascii=False))


def settle(mind):
    """Note as cut the thoughts whose program is gone without having said how it ended."""
    for number in numbers(mind):
        if not at_work(mind, number) and not os.path.exists(place(mind, number, "end.json")):
            end(mind, number, "cut")


def forget(mind):
    """Remove the thoughts that the mind was told of long ago."""
    told = [number for number in numbers(mind) if os.path.exists(place(mind, number, "given"))]
    for number in told[:-KEPT] if KEPT else told:
        shutil.rmtree(place(mind, number), ignore_errors=True)


def hand_over(mind, task, most, env=None, level=None, model=None):
    """Start a thought on a task, at a level of thought, as the model of the mind or as another.

    Return (what the mind is told, whether it was refused, its number).
    """
    if len(working(mind)) >= most:
        return f"[not handed over: no more than {most} of your thoughts work at a time]", True, None
    forget(mind)
    number = max(folders(mind), default=0) + 1
    os.makedirs(place(mind, number))
    lock = os.open(place(mind, number, "lock"), os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)  # handed to the program below, which holds it from its first moment
        memories.keep(place(mind, number), "task.json",
                      json.dumps({"task": task, "started": time.time(), "level": level, "model": model},
                                 ensure_ascii=False))
        program = subprocess.Popen(
            [sys.executable, os.path.abspath(__file__), str(number)], env=env, pass_fds=[lock],
            start_new_session=True,  # apart from the tools of the mind, which end with its waking
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    finally:
        os.close(lock)
    memories.keep(place(mind, number), "pid", str(program.pid))
    started.append(program)
    return f"Thought {number} is at work.", False, number


def stop(mind, number, how):
    """Send a signal to the program that carries a thought out, and to all that it started."""
    try:
        with open(place(mind, number, "pid")) as f:
            os.killpg(int(f.read()), how)
    except (OSError, ValueError):
        pass


def cease(mind, number):
    """Stop a thought at the mind's request. Return (what the mind is told, whether it was refused)."""
    if number not in numbers(mind) or not at_work(mind, number):
        return f"[thought {number} is not at work]", True
    mark(mind, number, "cease")
    for how, wait in ((signal.SIGTERM, CEASE_WAIT), (signal.SIGKILL, 5)):
        stop(mind, number, how)
        limit = time.time() + wait
        while at_work(mind, number) and time.time() < limit:
            time.sleep(0.05)
    if not os.path.exists(place(mind, number, "end.json")):
        end(mind, number, "ceased")
    mark(mind, number, "given")  # the mind knows: it asked
    return f"Thought {number} is stopped.", False


def told(mind, number):
    """What the mind is told of a thought that has ended."""
    ended = read(mind, number, "end.json") or {}
    how, words = ended.get("how"), str(ended.get("words") or "").strip()
    if how == "stopped":
        if len(words) > WORDS_LIMIT:
            words = words[:WORDS_LIMIT] + f"\n[... only the first {WORDS_LIMIT} characters are given ...]"
        return f"Thought {number} has stopped. Its last words:\n{words or '[none]'}"
    if how == "limit":
        return f"Thought {number} was stopped after {ended.get('minutes', 0):g} minutes, before it had finished."
    if how == "unreachable":
        return f"Thought {number} could not be carried out: {words[:500]}"
    if how == "ceased":
        return f"Thought {number} is stopped, as you asked."
    return f"Thought {number} was cut before it had finished."


def news(mind):
    """What the mind has not yet been told of its thoughts that have ended.

    Return (one text for each, their numbers). They count as told from now on.
    """
    settle(mind)
    texts, given = [], []
    for number in numbers(mind):
        if os.path.exists(place(mind, number, "end.json")) and not os.path.exists(place(mind, number, "given")):
            texts.append(told(mind, number))
            given.append(number)
            mark(mind, number, "given")
    return texts, given


def untold(mind, given):
    """The mind could not be reached after all: these thoughts are told again next time."""
    for number in given:
        try:
            os.remove(place(mind, number, "given"))
        except OSError:
            pass


def still(mind, now=None):
    """One line for each thought at work, for the mind that wakes."""
    now = time.time() if now is None else now
    lines = []
    for number in working(mind):
        task = read(mind, number, "task.json") or {}
        text = " ".join(str(task.get("task", "")).split())
        shown = text[:TASK_SHOWN] + (" ..." if len(text) > TASK_SHOWN else "")
        lines.append(f"Thought {number} is at work, {int((now - task.get('started', now)) // 60)} min so far: {shown}")
    return lines


class Stopped(Exception):
    """The program was asked to stop: by the mind, or because the loop itself is stopped."""


def carry_out(number, env=os.environ):
    """Carry one thought out, from its task to the note of how it ended."""
    import daniel_loop as loop  # here, since the loop reads this module too

    def stopped(*_):
        raise Stopped()

    cfg = loop.Config(env)
    mind = cfg.state_dir
    signal.signal(signal.SIGTERM, stopped)
    try:
        with open(cfg.thought_instruction) as f:
            instruction = f.read().replace("{minutes}", f"{cfg.thought_minutes:g}")
        task = read(mind, number, "task.json")
        words = loop.wake(cfg, instruction, task["task"], thought=number, level=task.get("level"),
                          model=task.get("model"))
        outcome = {"how": "stopped", "words": words} if words is not None else \
                  {"how": "limit", "minutes": cfg.thought_minutes}
    except Stopped:
        outcome = {"how": "ceased" if os.path.exists(place(mind, number, "cease")) else "cut"}
    except Exception as error:  # whatever went wrong, the mind is told
        outcome = {"how": "unreachable", "words": str(error)}
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    end(mind, number, **outcome)


if __name__ == "__main__":
    carry_out(int(sys.argv[1]))

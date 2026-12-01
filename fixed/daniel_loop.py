#!/usr/bin/env python3
"""The loop: the part of Daniel that runs continuously and that Daniel cannot modify.

The loop wakes the mind, again and again. Each time, it gives the mind the
starting instruction, what the mind keeps for good, the last words it wrote
before it stopped, its latest actions and the strongest of its memories (see
daniel_memory.py). The
mind then acts as long as it wishes, with the body's tools (see
daniel_body.py), which act inside Daniel's container only. When it stops, its
last words are kept for the next waking. When a waking grows long, the
official tool replaces what the mind has done and seen in it by a summary,
and the waking goes on; the mind is told of this in the starting instruction,
and is given again, right after the summary, what it keeps for good.
The official tool is also asked to keep a summary of the mind's reasoning in
the exchanges it stores, for the humans who read them; a version of the tool
that does not know how is used without it.

Between two wakings, the loop runs the waking program that Daniel has
written in its container, if there is one, without calling the mind. The
mind is woken when that program ends, and receives what it printed. Without
such a program, the mind is woken again at once. Daniel thus decides what
wakes it, and waiting costs nothing.

At each waking the loop also runs the program in which Daniel says what it
feels, if it has written one, and gives the mind what it printed.

The mind can hand a task to a thought of its own, which is carried out while
it goes on (see daniel_thoughts.py). When it wakes, the mind is told what the
thoughts that have ended since have found, and which are still at work. A
thought is woken as the mind is, by `wake` below, with fewer tools and an
instruction of its own.

The mind sets how much it thinks before each of its actions (see
daniel_level.py). The official tool is told this level each time it is
started. When the mind changes it, the official tool stops the mind right
after that action, and the loop starts it again at once in the same exchange,
at the new level: the waking goes on. When the mind wakes, it is told the
level it has set.

The mind is reached through Anthropic's official command-line tool, `claude`,
unmodified, called without a screen. Its own tools are switched off; the only
tools it has are the body's. This program never reads, copies or handles the
credentials of the official tool.

The loop keeps the mind's last words, its memories, the journal of its
actions, and what the waking program printed until the mind has received it,
so that a restart resumes where it stopped. It also notes each time it starts,
each time the mind is woken, stops or is cut, and each time the mind or the
body cannot be reached, with the model that the mind is: the page on which a
human follows Daniel is drawn from these notes (see daniel_view.py).

Configuration, read from the environment (see daniel.env.example):

  DANIEL_MODEL       pinned model version, required
  DANIEL_CONTAINER   name of Daniel's container          (default: daniel-body)
  DANIEL_STATE_DIR   folder of the loop's state          (default: /var/lib/daniel/mind)
  DANIEL_INSTRUCTION path of the starting instruction    (default: next to this file)
  DANIEL_CLAUDE      command of the official tool        (default: claude)
  DANIEL_DOCKER      command of Docker                   (default: docker)
  DANIEL_THOUGHTS    thoughts at work at the same time, at most   (default: 3)
  DANIEL_THOUGHT_MINUTES     a thought is stopped beyond this    (default: 60)
  DANIEL_THOUGHT_INSTRUCTION path of the instruction of a thought (default: next to this file)
"""

import json
import os
import subprocess
import sys
import tempfile
import threading
import time

import daniel_level as levels
import daniel_memory as memories
import daniel_thoughts as thoughts
from daniel_body import OUTPUT_LIMIT, feel, limits

HERE = os.path.dirname(os.path.abspath(__file__))

SESSION_TIME_LIMIT = 6 * 3600      # seconds; a waking is stopped beyond this
THREAD_LIMIT = 200000              # tokens; near this, the official tool sums up the thread of a waking
WAIT_LIMIT = 24 * 3600             # seconds; the waking program is stopped beyond this
RETRY_FIRST, RETRY_MAX = 60, 3600  # waiting when the mind or the body cannot be reached
JOURNAL_LIMIT = 4000               # characters of its latest actions given back to the mind
BODY_TOOLS = ("mcp__body__run,mcp__body__remember,mcp__body__recall,mcp__body__delegate,mcp__body__cease,"
              + levels.TOOL + ",mcp__body__models")
THOUGHT_TOOLS = "mcp__body__run,mcp__body__recall"  # those of a thought of the mind
REASONING = ["--thinking-display", "summarized"]  # a summary of the mind's reasoning is kept with its exchanges
TOOL_SETTINGS = {"ENABLE_TOOL_SEARCH": "false"}   # the official tool then adds no tool of its own to the body's
LEVEL_SETTING = "CLAUDE_CODE_EFFORT_LEVEL"        # in the environment, it would override the level that the mind sets
WAKE_PROGRAM = "/self/wake"        # in the container: written by Daniel, run between two wakings
WAKINGS_ROOM = 200000              # bytes; the notes of the wakings are cut down to their latest half beyond twice this


class Config:
    def __init__(self, env=os.environ):
        self.model = env.get("DANIEL_MODEL", "").strip()
        if not self.model:
            raise SystemExit("DANIEL_MODEL is not set: the model version must be pinned at setup")
        self.container = env.get("DANIEL_CONTAINER", "daniel-body")
        self.state_dir = env.get("DANIEL_STATE_DIR", "/var/lib/daniel/mind")
        self.instruction = env.get("DANIEL_INSTRUCTION", os.path.join(HERE, "starting-instruction.md"))
        self.claude = env.get("DANIEL_CLAUDE", "claude")
        self.docker = env.get("DANIEL_DOCKER", "docker")
        try:
            self.thoughts, self.thought_minutes = limits(env)
        except ValueError:
            raise SystemExit("DANIEL_THOUGHTS and DANIEL_THOUGHT_MINUTES must be numbers")
        self.thought_instruction = env.get("DANIEL_THOUGHT_INSTRUCTION", os.path.join(HERE, "thought-instruction.md"))
        self.reasoning = True  # until the official tool says that it does not know the option


def body_config(cfg, thought=None):
    """The tools given to the mind: the body's, those of its memories and of its thoughts, and nothing else.

    The tools of the mind are also given the configuration of the loop, with which they start
    a thought. Those of a thought are given its number instead: it starts none.
    """
    env = {"DANIEL_CONTAINER": cfg.container, "DANIEL_DOCKER": cfg.docker, "DANIEL_STATE_DIR": cfg.state_dir}
    if thought is None:
        env.update({"DANIEL_MODEL": cfg.model, "DANIEL_CLAUDE": cfg.claude, "DANIEL_INSTRUCTION": cfg.instruction,
                    "DANIEL_THOUGHTS": str(cfg.thoughts), "DANIEL_THOUGHT_MINUTES": f"{cfg.thought_minutes:g}",
                    "DANIEL_THOUGHT_INSTRUCTION": cfg.thought_instruction})
        # Where the official tool and the sign-in are found, whatever the tool passes on of its own environment.
        env.update({name: os.environ[name] for name in ("PATH", "HOME") if name in os.environ})
    else:
        env["DANIEL_THOUGHT"] = str(thought)
    return json.dumps({"mcpServers": {"body": {
        "command": sys.executable,
        "args": [os.path.join(HERE, "daniel_body.py")],
        "env": env,
    }}})


def wake(cfg, instruction, message, thought=None, level=None, model=None):
    """Wake the mind once, or one of its thoughts. Return its last words, or None if it was cut at its time limit.

    The mind is the pinned model; a thought is the same, unless it is given another here.
    The mind thinks at the level it has set; a thought, at the level it is given here. When the mind
    changes its level, the official tool stops it there, and it is started again at once in the same
    exchange, at the new level, until it stops by itself.

    Raise RuntimeError if the mind could not be reached.
    """
    # An empty folder: no project files are loaded. The exchanges of the thoughts are stored apart.
    workdir = os.path.join(cfg.state_dir, "workdir" if thought is None else thoughts.WORKDIR)
    os.makedirs(workdir, exist_ok=True)
    end = time.time() + (SESSION_TIME_LIMIT if thought is None else cfg.thought_minutes * 60)
    settings = {name: value for name, value in os.environ.items() if name != LEVEL_SETTING}
    settings.update(TOOL_SETTINGS)
    level = level or levels.now(cfg.state_dir)
    exchange = before = None  # once the mind has changed its level: the exchange it goes on with, and the level it had
    while True:
        command = [
            cfg.claude, "-p",
            "--model", model or cfg.model,
            "--effort", level,
            "--tools", "",                       # none of the official tool's own tools
            "--strict-mcp-config",               # no connector but the body
            "--mcp-config", body_config(cfg, thought),
            "--allowedTools", BODY_TOOLS if thought is None else THOUGHT_TOOLS,  # they need no approval
            "--system-prompt", instruction,
            "--autocompact", str(THREAD_LIMIT),  # a long waking is summed up well before the model's own limit
            "--output-format", "json",
        ]
        hooks = memories.given_again(cfg.state_dir, thought is not None)  # after a summary: what is kept for good
        if thought is None:
            levels.paused(cfg.state_dir)         # nothing is left of an earlier stop
            hooks.update(levels.watch(cfg.state_dir, level))  # stopped where it changes its level
        command += ["--settings", json.dumps({"hooks": hooks})]
        if exchange:
            command += ["--resume", exchange]
        if cfg.reasoning:
            command += REASONING
        try:
            done = subprocess.run(command, input=message, capture_output=True, text=True,
                                  cwd=workdir, env=settings, timeout=max(end - time.time(), 1))
        except subprocess.TimeoutExpired:
            return None
        except OSError as error:
            raise RuntimeError(f"the official tool could not be started: {error}")
        if cfg.reasoning and done.returncode != 0 and "unknown option" in done.stderr and REASONING[0] in done.stderr:
            # The option is not among those the tool lists: a version without it must not keep the mind asleep.
            print(f"the official tool does not know {REASONING[0]}: the mind is woken without it, "
                  "and its reasoning is not kept", file=sys.stderr, flush=True)
            cfg.reasoning = False
            continue
        try:
            reply = json.loads(done.stdout)
        except ValueError:
            reply = None
        if done.returncode != 0 or not isinstance(reply, dict) or reply.get("is_error"):
            if exchange:  # it had just set this level: it must not keep itself asleep with it
                levels.give_up(cfg.state_dir, level, before)
            detail = (reply or {}).get("result") if isinstance(reply, dict) else None
            detail = detail or done.stderr.strip() or done.stdout.strip() or f"exit code {done.returncode}"
            raise RuntimeError(f"{'the mind' if thought is None else 'its model'} could not be reached: {detail[:500]}")
        if thought is None and levels.paused(cfg.state_dir) and reply.get("session_id"):
            before, level, exchange = level, levels.now(cfg.state_dir), reply["session_id"]
            message = f"You go on, at `{level}`."
            continue
        return str(reply.get("result", ""))


def in_body(cfg, limit, *command):
    """Run a command in Daniel's container, stopped after `limit` seconds."""
    try:
        return subprocess.run(
            [cfg.docker, "exec", cfg.container, "timeout", "-k", "5", str(limit), *command],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=limit + 30)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise RuntimeError(f"Daniel's container could not be reached: {error}")


def wait(cfg):
    """Run Daniel's waking program until it ends. Return what it printed, or None without one."""
    found = in_body(cfg, 30, "sh", "-c", f"[ -e {WAKE_PROGRAM} ] && echo yes || echo no")
    answer = found.stdout.strip()
    if answer not in (b"yes", b"no"):
        detail = found.stderr.decode(errors="replace").strip() or f"exit code {found.returncode}"
        raise RuntimeError(f"Daniel's container could not be reached: {detail[:500]}")
    if answer == b"no":
        return None
    try:
        program = subprocess.Popen(
            [cfg.docker, "exec", cfg.container, "timeout", "-k", "5", str(WAIT_LIMIT), WAKE_PROGRAM],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    except OSError as error:
        raise RuntimeError(f"Daniel's container could not be reached: {error}")
    guard = threading.Timer(WAIT_LIMIT + 30, program.kill)  # should Docker itself not return
    guard.start()
    try:
        kept = b""  # only the end is kept, however much is printed and however long it lasts
        while True:
            chunk = program.stdout.read1(65536)
            if not chunk:
                break
            kept = (kept + chunk)[-4 * OUTPUT_LIMIT:]
        code = program.wait()
    finally:
        guard.cancel()
        program.stdout.close()
    printed = kept.decode(errors="replace")
    if len(printed) > OUTPUT_LIMIT:
        printed = "[... the beginning is omitted ...]\n" + printed[-OUTPUT_LIMIT:]
    if printed and not printed.endswith("\n"):
        printed += "\n"
    if code == 124:
        printed += f"[stopped after the time limit of {WAIT_LIMIT} seconds]\n"
    return printed + f"[exit code {code}]"


def back(cfg, read, limit):
    """Return what the loop keeps of the mind's past, read by `read`, within `limit` characters."""
    try:
        return read(cfg.state_dir, limit)
    except (OSError, ValueError) as error:
        return f"[could not be read: {error}]"


def for_good(mind):
    """What the mind keeps for good. None when there is nothing, or when its memories cannot be read:
    the mind is then told so where its memories are given."""
    try:
        return memories.lasting(mind)
    except (OSError, ValueError):
        return None


def waking_message(last_words, actions, kept, printed, felt, handed_over=None, level=None, lasting=None):
    """What the mind receives when it wakes."""
    parts = []
    if lasting:
        parts.append(memories.FOR_GOOD + "\n" + lasting)
    if last_words:
        parts.append("Your last words:\n" + last_words)
    if actions:
        parts.append("Your latest actions:\n" + actions)
    if kept:
        parts.append("Your memories, the strongest first:\n" + kept)
    if printed is not None:
        parts.append(f"Printed by {WAKE_PROGRAM}:\n" + printed)
    if handed_over:
        parts.append("Your thoughts:\n" + handed_over)
    if level:
        parts.append(level)
    if felt:
        parts.append("You feel:\n" + felt)
    return "\n\n".join(parts) or "Begin."


def note(cfg, what, why="", **more):
    """Note that the loop has started, that the mind was woken, has stopped or was cut, or that it could not be reached.

    When it starts and when it wakes the mind, the loop also notes which model the mind is.
    """
    entry = {"at": time.time(), "what": what, **({"why": why[:200]} if why else {}), **more}
    path = os.path.join(cfg.state_dir, "wakings")
    try:
        os.makedirs(cfg.state_dir, exist_ok=True)
        with open(path, "a") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        if os.path.getsize(path) > 2 * WAKINGS_ROOM:
            with open(path) as f:
                lines = f.readlines()
            memories.keep(cfg.state_dir, "wakings", "".join(lines[len(lines) // 2:]))
    except OSError:
        pass  # a note that cannot be written must not keep the mind asleep


def load_state(cfg):
    try:
        with open(os.path.join(cfg.state_dir, "state.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"last_words": None}


def save_state(cfg, state):
    os.makedirs(cfg.state_dir, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=cfg.state_dir)
    with os.fdopen(handle, "w") as f:
        json.dump(state, f, ensure_ascii=False, indent=1)
    os.replace(temporary, os.path.join(cfg.state_dir, "state.json"))


def one_waking(cfg, instruction, state):
    """Wait as Daniel has chosen, then wake the mind once."""
    told = []  # the thoughts whose end the mind is told of at this waking
    try:
        if "printed" not in state:
            state["printed"] = wait(cfg)
            save_state(cfg, state)  # not lost if the mind cannot be reached, or if the loop restarts
        if in_body(cfg, 30, "true").returncode:  # the mind is never woken without its body
            raise RuntimeError("Daniel's container could not be reached: it does not answer")
        try:
            found, told = thoughts.news(cfg.state_dir)
            handed_over = "\n\n".join(found + thoughts.still(cfg.state_dir))
        except OSError as error:
            handed_over = f"[could not be read: {error}]"
        message = waking_message(state.get("last_words"), back(cfg, memories.latest, JOURNAL_LIMIT),
                                 back(cfg, memories.waking, OUTPUT_LIMIT), state["printed"],
                                 feel(cfg.container, cfg.docker), handed_over, levels.told(cfg.state_dir),
                                 for_good(cfg.state_dir))
        note(cfg, "woken", model=cfg.model)
        words = wake(cfg, instruction, message)
        levels.heard(cfg.state_dir)
    except RuntimeError as error:
        thoughts.untold(cfg.state_dir, told)  # what they found is not lost: the mind did not receive it
        note(cfg, "unreachable", str(error))
        raise
    note(cfg, "stopped" if words is not None else "cut")
    if words is None:  # the mind is told, so that it does not start the same waking again
        words = f"[none: your last waking was cut after {SESSION_TIME_LIMIT} seconds, before you had stopped]"
    state["last_words"] = words
    del state["printed"]


def main():
    cfg = Config()
    with open(cfg.instruction) as f:
        instruction = f.read()
    state = load_state(cfg)
    note(cfg, "started", model=cfg.model)
    retry = RETRY_FIRST
    while True:
        try:
            one_waking(cfg, instruction, state)
            retry = RETRY_FIRST
        except RuntimeError as error:
            # Quota exhausted, network down, access blocked from the account, or
            # container stopped: the mind is not woken until both answer again.
            print(f"{error}; next attempt in {retry} s", file=sys.stderr, flush=True)
            time.sleep(retry)
            retry = min(retry * 2, RETRY_MAX)
            continue
        save_state(cfg, state)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""The body's tools: the only way the mind can act.

A small server, in the format the official tool `claude` uses for tools
(MCP, JSON-RPC over standard input and output). The official tool starts it
under the mind account. One of its tools acts, inside Daniel's container only,
through `docker exec`:

  run  run a shell command in the container

Two others reach what the mind keeps from one waking to the next, which the
loop holds outside the container (see daniel_memory.py):

  remember  keep a memory under a name
  recall    look for memories by a few words

Two more let the mind hand a task to a thought of its own, which carries it
out while the mind goes on (see daniel_thoughts.py):

  delegate  hand a task to a thought
  cease     stop a thought

One sets how much the mind thinks before each of its actions (see
daniel_level.py):

  effort    set its level of thought

Each action is noted in the mind's journal, and strengthens the memories that
name what it touches.

A thought of the mind is given this server too, with `run` and `recall` only:
it hands nothing over, and thinks at the level it was started at. It is the
model of the mind, or another that the mind chose for it. One more tool shows
the mind which models there are:

  models    list the models that a thought can be

The list is not written here or in the configuration: it is asked of the
official tool each time, so that a model that appears can be used at once.
Its actions are noted in a journal of its own, and change nothing in the
memories: it looks, and the mind keeps.

After each action in the container, the server runs the program `/self/feel`
if Daniel has written it, and adds what it printed to the result: this is
what Daniel feels. The fixed part supplies no signal of its own, since it
knows nothing of the body; Daniel connects what it has found to this program.

What a command prints is given back to the mind as text. When it is an image,
the mind is shown the image itself: the model can see, and the body's tools
say nothing of where an image may come from.

Nothing else is offered: the official tool's own tools are switched off, so
the mind can act nowhere else, and never next to the sign-in.

After each call of a tool by the mind, the server adds what its thoughts that
have ended since have found.

Configuration: DANIEL_CONTAINER (default: daniel-body), DANIEL_DOCKER (default: docker),
DANIEL_STATE_DIR (default: /var/lib/daniel/mind), DANIEL_THOUGHTS (default: 3),
DANIEL_THOUGHT_MINUTES (default: 60), DANIEL_MODEL, the model of the mind, and
DANIEL_CLAUDE, the command of the official tool (default: claude). DANIEL_THOUGHT is set to its number when the
server is started for a thought. To start a thought, the server passes on the rest of
its environment, which the loop has filled with its own configuration.
"""

import base64
import json
import os
import subprocess
import sys

import daniel_level as levels
import daniel_memory as memories
import daniel_thoughts as thoughts

ACTION_TIME_LIMIT = 300        # seconds; the action is stopped beyond this
OUTPUT_LIMIT = 16000           # characters of an action's output given back to the mind
IMAGE_LIMIT = 8_000_000        # bytes; the official tool closes the connection on much heavier images
FEEL_PROGRAM = "/self/feel"    # in the container: written by Daniel, run after each action and at each waking
FEEL_TIME_LIMIT = 10           # seconds; the feeling program is stopped beyond this
FEEL_LIMIT = 2000              # characters of what it prints given to the mind
LIST_TIME_LIMIT = 30           # seconds; the official tool is given this long to say which models it offers

IMAGE_STARTS = [(b"\x89PNG\r\n\x1a\n", "image/png"), (b"\xff\xd8\xff", "image/jpeg"),
                (b"GIF87a", "image/gif"), (b"GIF89a", "image/gif")]

TOOLS = [
    {
        "name": "run",
        "description": f"Run a shell command (sh -c). Stopped after {ACTION_TIME_LIMIT} seconds. "
                       "If it prints an image (PNG, JPEG, GIF or WebP), you see the image.",
        "inputSchema": {
            "type": "object",
            "properties": {"command": {"type": "string"}},
            "required": ["command"],
        },
    },
    {
        "name": "remember",
        "description": "Keep a memory under a short name. The same name again replaces it. With `lasting` true, "
                       "it is kept for good: it does not fade, and is given to you whole at each waking and after "
                       f"each summary. All that you keep for good must fit in {memories.LASTING_ROOM} characters. "
                       "With `lasting` false, it fades again like the others.",
        "inputSchema": {
            "type": "object",
            "properties": {"name": {"type": "string"}, "text": {"type": "string"}, "lasting": {"type": "boolean"}},
            "required": ["name", "text"],
        },
    },
    {
        "name": "recall",
        "description": "Look for memories by a few words. Those found come back whole.",
        "inputSchema": {
            "type": "object",
            "properties": {"about": {"type": "string"}},
            "required": ["about"],
        },
    },
]
THOUGHT_TOOLS = ("run", "recall")  # what a thought of the mind is given


def limits(env=os.environ):
    """How many thoughts of the mind may work at the same time, and for how many minutes each."""
    return int(env.get("DANIEL_THOUGHTS", "3")), float(env.get("DANIEL_THOUGHT_MINUTES", "60"))


def listed(mind, env=os.environ):
    """Ask the official tool which models it offers at this moment. Return their names, in its order.

    It is asked as the developer kit asks it, without any message: no model is called, and no
    exchange is stored. Raise RuntimeError if it does not answer.
    """
    request = {"type": "control_request", "request_id": "models", "request": {"subtype": "initialize"}}
    command = [env.get("DANIEL_CLAUDE", "claude"), "-p", "--tools", "", "--strict-mcp-config",
               "--no-session-persistence", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose"]
    apart = os.path.join(mind, thoughts.WORKDIR)  # not the folder where the mind is woken
    try:
        os.makedirs(apart, exist_ok=True)
        done = subprocess.run(command, input=json.dumps(request) + "\n", capture_output=True, text=True,
                              timeout=LIST_TIME_LIMIT, cwd=apart)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise RuntimeError(str(error))
    names = []
    for line in done.stdout.splitlines():
        try:
            answer = json.loads(line)["response"]["response"]["models"]
        except (ValueError, KeyError, TypeError):
            continue  # not the answer to the request
        for model in answer if isinstance(answer, list) else []:
            name = (model.get("resolvedModel") or model.get("value")) if isinstance(model, dict) else None
            if isinstance(name, str) and name and name not in names:  # several short names can stand for one model
                names.append(name)
    if not names:
        raise RuntimeError((done.stderr.strip() or "the answer names none")[:300])
    return names


def offered(env=os.environ):
    """The tools offered: to the mind, or to one of its thoughts."""
    if env.get("DANIEL_THOUGHT"):
        return [tool for tool in TOOLS if tool["name"] in THOUGHT_TOOLS]
    most, minutes = limits(env)
    return TOOLS + [
        {
            "name": "delegate",
            "description": "Hand a task to a thought of yours. It works while you go on, and its last words "
                           "come back to you when it stops. With `effort` you set how much it thinks; without "
                           "it, it thinks as you do. With `model` you choose its model, among those that "
                           f"`models` lists; without it, it is yours. At most {most} at a time; each is stopped "
                           f"after {minutes:g} minutes.",
            "inputSchema": {
                "type": "object",
                "properties": {"task": {"type": "string"},
                               "effort": {"type": "string", "enum": list(levels.LEVELS)},
                               "model": {"type": "string"}},
                "required": ["task"],
            },
        },
        {
            "name": "cease",
            "description": "Stop a thought you have handed a task to.",
            "inputSchema": {
                "type": "object",
                "properties": {"thought": {"type": "integer"}},
                "required": ["thought"],
            },
        },
        {   # The same words whatever the level: the official tool reads what it has sent again only if nothing changed.
            "name": "effort",
            "description": "Set how much you think before each of your actions: `low`, `medium`, `high`, `xhigh` "
                           "or `max`. The loop stops you there and sets you going again at once, at the new level.",
            "inputSchema": {
                "type": "object",
                "properties": {"level": {"type": "string", "enum": list(levels.LEVELS)}},
                "required": ["level"],
            },
        },
        {
            "name": "models",
            "description": "List the models that a thought of yours can be. The list is read anew each time: "
                           "it can change.",
            "inputSchema": {"type": "object", "properties": {}},
        },
    ]


def shorten(text):
    if len(text) <= OUTPUT_LIMIT:
        return text
    half = OUTPUT_LIMIT // 2
    return (text[:half] + f"\n[... {len(text) - OUTPUT_LIMIT} characters omitted ...]\n"
            + text[-half:])


def image_type(data):
    """Return the type of the image that these bytes hold, or None."""
    for start, kind in IMAGE_STARTS:
        if data.startswith(start):
            return kind
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def said(text):
    return [{"type": "text", "text": text}]


def feel(container, docker):
    """Run the program in which Daniel says what it feels, if it has written one. Return what it printed."""
    try:
        done = subprocess.run(
            [docker, "exec", container, "timeout", "-k", "5", str(FEEL_TIME_LIMIT), "sh", "-c",
             f"[ -e {FEEL_PROGRAM} ] || exit 0; exec {FEEL_PROGRAM}"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            timeout=FEEL_TIME_LIMIT + 30)
    except (OSError, subprocess.TimeoutExpired) as error:
        return f"[{FEEL_PROGRAM} could not be run: {error}]"
    printed = done.stdout.decode(errors="replace").strip()
    if len(printed) > FEEL_LIMIT:
        printed = printed[:FEEL_LIMIT] + f"\n[... only the first {FEEL_LIMIT} characters are given ...]"
    if done.returncode == 124:
        printed += f"\n[stopped after the time limit of {FEEL_TIME_LIMIT} seconds]"
    elif done.returncode:
        printed += f"\n[exit code {done.returncode}]"
    return printed.strip()


def felt(container, docker):
    """What is added to the result of an action: what Daniel feels, if anything."""
    printed = feel(container, docker)
    return said("You feel:\n" + printed) if printed else []


def noted(mind, action, outcome="", thought=None):
    """Note an action in the journal, and strengthen the memories that name what it touches.

    The action of a thought is noted in the journal of that thought, and strengthens nothing.
    Return what to add to the mind's result: nothing, unless its memories could not be reached.
    """
    try:
        if thought:
            memories.note(thoughts.place(mind, thought), action, outcome)
        else:
            memories.note(mind, action, outcome)
            memories.stirred(mind, action)
    except (OSError, ValueError) as error:
        return f"\n[your memories could not be reached: {error}]"
    return ""


def given(arguments, key):
    """Return a text argument of a call, or nothing if it is missing, empty or not a text."""
    value = arguments.get(key)
    return value if isinstance(value, str) and value.strip() else ""


def act(name, arguments, container=None, docker=None, mind=None, thought=None):
    """Carry out one action of the mind, or of one of its thoughts. Return (what it receives, is_error)."""
    container = container or os.environ.get("DANIEL_CONTAINER", "daniel-body")
    docker = docker or os.environ.get("DANIEL_DOCKER", "docker")
    mind = mind or os.environ.get("DANIEL_STATE_DIR", "/var/lib/daniel/mind")
    thought = thought or os.environ.get("DANIEL_THOUGHT")
    if thought and name not in THOUGHT_TOOLS:
        return said(f"invalid call to {name}"), True
    if name == "delegate" and given(arguments, "task"):
        task = arguments["task"].strip()
        try:
            if arguments.get("effort", levels.AT_FIRST) not in levels.LEVELS:
                told, refused = f"[not handed over: its level of thought is one of {levels.ONE_OF}]", True
            elif "model" in arguments and not given(arguments, "model"):
                told, refused = "[not handed over: `model` is the name of a model, as `models` lists them]", True
            else:  # any name is taken: a model that cannot be reached is reported by the thought itself
                told, refused, number = thoughts.hand_over(mind, task, limits()[0],
                                                           model=given(arguments, "model").strip() or None,
                                                           level=arguments.get("effort") or levels.now(mind))
        except (OSError, ValueError) as error:
            return said(f"[the task could not be handed over: {error}]"), True
        outcome = "[not handed over]" if refused else f"[thought {number}]"
        return said(told + noted(mind, "delegate: " + task, outcome)), refused
    if name == "models":
        try:
            own = os.environ.get("DANIEL_MODEL")
            told, refused = "The models that a thought of yours can be, as of now:\n" + "\n".join(
                model + (" (yours)" if model == own else "") for model in listed(mind)), False
        except RuntimeError as error:
            told, refused = f"[the models could not be listed: {error}]", True
        return said(told + noted(mind, "models", "[not listed]" if refused else "")), refused
    if name == "effort" and given(arguments, "level"):
        level = arguments["level"].strip()
        try:
            told, refused = levels.choose(mind, level)
            memories.note(mind, "effort: " + level, "[not set]" if refused else "")
        except (OSError, ValueError) as error:
            return said(f"[your level of thought could not be set: {error}]"), True
        return said(told), refused
    if name == "cease" and type(arguments.get("thought")) is int:
        try:
            told, refused = thoughts.cease(mind, arguments["thought"])
            memories.note(mind, f"cease: thought {arguments['thought']}", "[not at work]" if refused else "")
        except (OSError, ValueError) as error:
            return said(f"[your thoughts could not be reached: {error}]"), True
        return said(told), refused
    if (name == "remember" and given(arguments, "name") and given(arguments, "text")
            and arguments.get("lasting") in (None, True, False)):
        try:
            told, refused = memories.remember(mind, arguments["name"], arguments["text"],
                                              lasting=arguments.get("lasting"))
            memories.note(mind, "remember: " + " ".join(arguments["name"].split()),
                          "[not kept]" if refused else "")
        except (OSError, ValueError) as error:
            return said(f"[your memories could not be reached: {error}]"), True
        return said(told), refused
    if name == "recall" and given(arguments, "about"):
        try:
            found = memories.recall(mind, arguments["about"], stronger=not thought)
            memories.note(thoughts.place(mind, thought) if thought else mind, "recall: " + arguments["about"])
        except (OSError, ValueError) as error:
            return said(f"[your memories could not be reached: {error}]"), True
        return said(found), False
    if name != "run" or not given(arguments, "command"):
        return said(f"invalid call to {name}"), True
    command = [docker, "exec", "-i", container,
               "timeout", "-k", "5", str(ACTION_TIME_LIMIT), "sh", "-c", arguments["command"]]
    action = "run: " + arguments["command"]
    try:
        done = subprocess.run(command, input=b"", capture_output=True,
                              timeout=ACTION_TIME_LIMIT + 30)
    except subprocess.TimeoutExpired:
        outcome = f"[stopped after the time limit of {ACTION_TIME_LIMIT} seconds]"
        return said(outcome + noted(mind, action, outcome, thought)) + felt(container, docker), True
    except OSError as error:
        outcome = f"[the action could not be started: {error}]"
        return said(outcome + noted(mind, action, outcome, thought)), True
    seen = []
    kind = image_type(done.stdout)
    if kind and len(done.stdout) <= IMAGE_LIMIT:
        seen = [{"type": "image", "data": base64.b64encode(done.stdout).decode("ascii"), "mimeType": kind}]
        output = ""
    elif kind:
        output = (f"[an image of {len(done.stdout)} bytes, too heavy to be shown:"
                  f" the limit is {IMAGE_LIMIT} bytes]\n")
    else:
        output = done.stdout.decode(errors="replace")
    output += done.stderr.decode(errors="replace")
    if done.returncode == 124:
        output += f"\n[stopped after the time limit of {ACTION_TIME_LIMIT} seconds]"
    outcome = f"[exit code {done.returncode}]"
    told = said(shorten(output + "\n" + outcome) + noted(mind, action, outcome, thought))
    return seen + told + felt(container, docker), done.returncode != 0


def found(mind=None):
    """What is added to the result of a call by the mind: what its thoughts that have ended since have found."""
    if os.environ.get("DANIEL_THOUGHT"):
        return []
    try:
        texts, _ = thoughts.news(mind or os.environ.get("DANIEL_STATE_DIR", "/var/lib/daniel/mind"))
    except OSError as error:
        return said(f"[your thoughts could not be reached: {error}]")
    return said("Your thoughts:\n" + "\n\n".join(texts)) if texts else []


def handle(request):
    """Answer one JSON-RPC request. Return the response, or None for a notification."""
    method, ident = request.get("method"), request.get("id")
    if ident is None:
        return None
    if method == "initialize":
        version = (request.get("params") or {}).get("protocolVersion", "2025-06-18")
        result = {"protocolVersion": version, "capabilities": {"tools": {}},
                  "serverInfo": {"name": "daniel-body", "version": "1"}}
    elif method == "tools/list":
        result = {"tools": offered()}
    elif method == "tools/call":
        params = request.get("params") or {}
        content, is_error = act(params.get("name"), params.get("arguments") or {})
        result = {"content": content + found(), "isError": is_error}
    elif method == "ping":
        result = {}
    else:
        return {"jsonrpc": "2.0", "id": ident,
                "error": {"code": -32601, "message": f"unknown method {method}"}}
    return {"jsonrpc": "2.0", "id": ident, "result": result}


def main():
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            request = json.loads(line)
        except ValueError:
            continue
        response = handle(request)
        if response is not None:
            sys.stdout.write(json.dumps(response) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()

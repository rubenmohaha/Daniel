#!/usr/bin/env python3
"""Stand-in for the official tool, for tests only. It never contacts Anthropic.

It records its arguments, the message it receives and the settings it is
started with. Each line of the file
named by FAKE_CLAUDE_REPLIES describes one waking, as JSON: either the text of
the mind's last words, "FAIL" to simulate an unreachable mind, "HANG" to
simulate a mind that does not stop, or an object
{"calls": [{"name": ..., "arguments": {...}}], "final": "..."}. For an object,
the stand-in starts the tool server named in --mcp-config, as the official
tool does, calls the tools in order, records their results, and ends with the
final text.

When FAKE_CLAUDE_REFUSES names an option, a call that carries it is refused as
the official tool refuses an option it does not know, and noted apart. When
FAKE_CLAUDE_REFUSES_LEVEL names a level of thought, a call that asks for it
fails as an unreachable mind does.

Like the official tool, it runs after each call of a tool the commands that
--settings names for that tool (hooks, PostToolUse), and stops there when one
of them answers {"continue": false}: what was left to do is kept under the
name of the exchange, which a later call takes up again with --resume. Such a
call does not use up a line of the file of answers.

When the object carries "summed_up_after": N, the stand-in does after the N-th
call what the official tool does once it has summed a thread up: it runs the
commands that --settings names for that moment (hooks, SessionStart, matcher
"compact") and records what each prints, which the official tool gives to the
mind.

A call made for a thought of the mind (its tool server is given DANIEL_THOUGHT)
is answered from a file of its own, named like the first one with `.thoughts`
added, by the line that bears the number of the thought, and is recorded in a
file of its own, named in the same way: thoughts work at the same time as the
mind, and as each other.

Asked without a message which models it offers, as the developer kit asks the
official tool (--input-format stream-json, then a request `initialize`), it
answers with the list named by FAKE_CLAUDE_MODELS (JSON; "FAIL" for a tool that
does not answer), notes the call apart, and wakes no mind. When
FAKE_CLAUDE_REFUSES_MODEL names a model, a call for that model fails as the
official tool fails for a model that does not exist.

It also stands in for the sign-in, as far as the installation script uses it:
`auth status` says whether a code has been received, and `auth login` asks for
a code. Like the official tool, it asks on its own terminal, whatever it is
given as input, and is not stopped when that terminal is not handed to it: it
then waits for a code that never comes. This was observed with the official
tool (version 2.1.332) started by sudo on Ubuntu 24.04.
"""
import json, os, signal, subprocess, sys, time

argv = sys.argv[1:]
if argv[:1] == ["auth"]:
    signed_in = os.path.expanduser("~/.fake-claude-signed-in")
    if argv[1] == "login":
        signal.signal(signal.SIGTTIN, signal.SIG_IGN)
        signal.signal(signal.SIGTTOU, signal.SIG_IGN)
        terminal = os.open("/dev/tty", os.O_RDWR)
        os.write(terminal, b"Paste code here if prompted > ")
        code, limit = b"", time.time() + 60
        while not code.endswith(b"\n"):
            if time.time() > limit:
                sys.exit(1)
            try:
                code += os.read(terminal, 1024)
            except OSError:  # the terminal is not handed to this program
                time.sleep(0.2)
        with open(signed_in, "wb") as f:
            f.write(code.strip())
    else:
        print(json.dumps({"loggedIn": os.path.exists(signed_in)}, indent=2))
    sys.exit(0)
if "--input-format" in argv:  # asked which models it offers: no message, no mind
    with open(os.environ["FAKE_CLAUDE_RECORD"] + ".listings", "a") as f:
        f.write(json.dumps({"argv": argv, "cwd": os.getcwd()}) + "\n")
    offered = os.environ.get("FAKE_CLAUDE_MODELS") or json.dumps([
        {"value": "default", "resolvedModel": "test-model-version"}, {"value": "other-model-version"}])
    if offered == "FAIL":
        sys.exit("error: the list of models is not at hand")
    for line in sys.stdin:
        request = json.loads(line)
        if request.get("type") == "control_request" and request["request"].get("subtype") == "initialize":
            print(json.dumps({"type": "control_response", "response": {
                "subtype": "success", "request_id": request["request_id"],
                "response": {"commands": [], "models": json.loads(offered)}}}), flush=True)
    sys.exit(0)
record, answers = os.environ["FAKE_CLAUDE_RECORD"], os.environ["FAKE_CLAUDE_REPLIES"]
thought = None
if "--mcp-config" in argv:
    thought = json.loads(argv[argv.index("--mcp-config") + 1])["mcpServers"]["body"].get("env", {}).get("DANIEL_THOUGHT")
if thought:
    record, answers = record + ".thoughts", answers + ".thoughts"
refused = os.environ.get("FAKE_CLAUDE_REFUSES")  # an option that this version of the tool does not know
if refused and refused in argv:
    with open(record + ".refused", "a") as f:
        f.write(json.dumps(argv) + "\n")
    sys.exit(f"error: unknown option '{refused}'")
entry = {"argv": argv, "stdin": sys.stdin.read(), "cwd": os.getcwd(), "results": [],
         "settings": {name: os.environ.get(name) for name in ("ENABLE_TOOL_SEARCH", "CLAUDE_CODE_EFFORT_LEVEL")}}
taken_up = argv[argv.index("--resume") + 1] if "--resume" in argv else None
kept = record + ".exchanges"  # what is left to do in each exchange that was stopped


def earlier():
    """The earlier calls that each used up a line of the file of answers."""
    if not os.path.exists(record):
        return 0
    with open(record) as f:
        return sum(1 for line in f if "resumed" not in json.loads(line))


if taken_up:
    entry["resumed"] = entry["exchange"] = taken_up
    with open(os.path.join(kept, taken_up)) as f:
        reply = json.load(f)
else:
    with open(answers) as f:
        replies = f.read().splitlines()
    calls = int(thought) if thought else earlier() + 1
    entry["exchange"] = f"thought-{thought}" if thought else f"exchange-{calls}"
    reply = json.loads(replies[min(calls, len(replies)) - 1])


def written():
    with open(record, "a") as f:
        f.write(json.dumps(entry) + "\n")


def said(text, why):
    print(json.dumps({"type": "result", "is_error": False, "result": text, "stop_reason": why,
                      "session_id": entry["exchange"]}))


unknown = os.environ.get("FAKE_CLAUDE_REFUSES_MODEL")
if unknown and argv[argv.index("--model") + 1] == unknown:
    written()
    print(json.dumps({"is_error": True, "result": f"There's an issue with the selected model ({unknown})."}))
    sys.exit(1)
level = os.environ.get("FAKE_CLAUDE_REFUSES_LEVEL")
if level and "--effort" in argv and argv[argv.index("--effort") + 1] == level:
    written()
    print(json.dumps({"is_error": True, "result": f"this level of thought is not accepted: {level}"}))
    sys.exit(1)

if isinstance(reply, dict):
    named = json.loads(argv[argv.index("--settings") + 1]).get("hooks", {}) if "--settings" in argv else {}
    hooks = named.get("PostToolUse", [])
    server = json.loads(argv[argv.index("--mcp-config") + 1])["mcpServers"]["body"]
    proc = subprocess.Popen([server["command"], *server["args"]], text=True,
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            env={**os.environ, **server.get("env", {})})
    def rpc(ident, method, params=None):
        proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": ident, "method": method,
                                     "params": params or {}}) + "\n")
        proc.stdin.flush()
        return json.loads(proc.stdout.readline())
    def stopped(call):
        """Whether a command that the settings name for this tool asks that the mind be stopped there."""
        asked = False
        for hook in hooks:
            if hook.get("matcher") == "mcp__body__" + call["name"]:
                for command in hook["hooks"]:
                    done = subprocess.run(command["command"], shell=True, capture_output=True, text=True,
                                          input=json.dumps({"tool_name": hook["matcher"], "tool_input": call["arguments"]}))
                    try:
                        asked = asked or json.loads(done.stdout).get("continue") is False
                    except ValueError:
                        pass
        return asked
    def summed_up():
        """What the commands named for the moment after a summary print, as the official tool gathers it."""
        return [subprocess.run(command["command"], shell=True, capture_output=True, text=True,
                               input=json.dumps({"hook_event_name": "SessionStart", "source": "compact"})).stdout
                for hook in named.get("SessionStart", []) if hook.get("matcher") == "compact"
                for command in hook["hooks"]]
    rpc(1, "initialize", {"protocolVersion": "2025-06-18"})
    proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
    entry["tools"] = [t["name"] for t in rpc(2, "tools/list")["result"]["tools"]]
    left = None
    for n, call in enumerate(reply["calls"]):
        entry["results"].append(rpc(10 + n, "tools/call", call)["result"])
        if reply.get("summed_up_after") == n + 1:
            entry["after_summary"] = summed_up()
        if stopped(call):
            left = {"calls": reply["calls"][n + 1:], "final": reply["final"]}
            break
    proc.stdin.close(); proc.wait()
    if left:
        os.makedirs(kept, exist_ok=True)
        with open(os.path.join(kept, entry["exchange"]), "w") as f:
            json.dump(left, f)
        written()
        said("", "tool_use")
        sys.exit(0)
    reply = reply["final"]

written()
if reply == "HANG":
    time.sleep(3600)
if reply == "FAIL":
    print(json.dumps({"is_error": True, "result": "usage limit reached"}))
    sys.exit(1)
said(reply, "end_turn")

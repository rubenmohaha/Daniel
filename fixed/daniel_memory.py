#!/usr/bin/env python3
"""Daniel's memories: what the mind keeps from one waking to the next.

The mind keeps nothing by itself. What it wants to keep, it gives a name and
keeps with the tool `remember`; it looks for it with the tool `recall`. The
memories are kept by the loop, next to the mind's last words, and are meant to
come back as a human's do:

- A memory grows stronger each time it is used, and fades with time. A use is
  keeping it or recalling it. Doing something that it names is a use too, once
  a day at most: each action is compared with the memories, and those that
  hold one of its words are stirred, as long as few memories hold that word
  and nothing has used them for a day.
- When the mind wakes, the strongest memories come back by themselves, whole.
  The next ones come back by their name only. The others must be looked for.
- Nothing is erased: a faint memory is harder to reach, not lost.
- What the mind keeps for good does not fade. It is given apart, whole, at
  each waking, after each summary of a long waking, and to each thought of the
  mind with its task. All of it must fit in a small room: the mind chooses
  what holds for good, an order of a human above all.

The strength of a memory is the sum, over its uses, of the age of the use
raised to the power -DECAY. This is the base-level learning equation of the
ACT-R theory of human memory: one rule gives both the advantage of what is
recent and the advantage of what is frequent.

The latest actions of the mind are also noted in a journal, whose end is
given back at each waking: the mind knows what it was doing, even when its
last waking was cut.

Called as a program, `daniel_memory.py MIND`, it prints what the mind keeps
for good, under a heading: the official tool runs it after it has summed a
thread up (a hook, named in --settings; see `given_again`), and gives the mind
what it prints. With one more word, `thought`, the heading is that of a
thought of the mind.
"""

import json
import os
import re
import shlex
import sys
import tempfile
import time

TEXT_LIMIT = 2000     # characters of one memory
NAME_LIMIT = 80       # characters of its name
USES_KEPT = 64        # the latest uses of a memory are kept one by one; earlier ones are counted
DECAY = 0.5           # a use that is t seconds old weighs t ** -DECAY
STIRRED_AFTER = 86400 # seconds; an action stirs a memory only when nothing has used it for this long
RARE = 3              # a word of an action points to a memory only if at most this many hold it
FOUND = 5             # memories that one recall gives whole
NAMES_LIMIT = 2000    # characters of the names given, at waking, for the memories not given whole
LASTING_ROOM = 4000   # characters, names included, of all that is kept for good
FOR_GOOD = "What you keep for good:"  # the heading under which it is given to the mind
FOR_GOOD_OF_DANIEL = "What Daniel keeps for good, and which holds for you too:"  # and to a thought
ACTION_LIMIT = 300    # characters of an action noted in the journal
JOURNAL_ROOM = 200000 # bytes; the journal is cut down to its latest half beyond twice this

WORD = re.compile(r"[a-z0-9_./:+-]{4,}")


def load(mind):
    """Return the memories kept in the folder `mind`: {name: {"text", "uses", "earlier"}}."""
    try:
        with open(os.path.join(mind, "memories.json")) as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def keep(mind, name, content):
    """Write a file of the folder `mind` in one step."""
    os.makedirs(mind, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=mind)
    with os.fdopen(handle, "w") as f:
        f.write(content)
    os.replace(temporary, os.path.join(mind, name))


def save(mind, store):
    keep(mind, "memories.json", json.dumps(store, ensure_ascii=False, indent=1))


def strength(memory, now):
    """How easily a memory comes back: each use counts, and counts less as it grows old."""
    uses = memory["uses"]
    total = sum(max(now - at, 1.0) ** -DECAY for at in uses)
    return total + memory.get("earlier", 0) * max(now - uses[0], 1.0) ** -DECAY


def use(memory, now):
    memory["uses"].append(now)
    extra = len(memory["uses"]) - USES_KEPT
    if extra > 0:
        del memory["uses"][:extra]
        memory["earlier"] = memory.get("earlier", 0) + extra


def whole(name, memory):
    return f"[{name}]\n{memory['text']}"


def for_good(store):
    """The names of what is kept for good, in the order in which it was made to last."""
    return sorted((name for name in store if store[name].get("lasting")), key=lambda name: store[name]["lasting"])


def room_taken(store, names):
    return sum(len(whole(name, store[name])) + 2 for name in names)


def remember(mind, name, text, now=None, lasting=None):
    """Keep a memory under a name. Return (what the mind is told, whether it was refused).

    With `lasting` true the memory is kept for good, with `lasting` false it fades again like
    the others; without it, a memory stays as it was.
    """
    now = time.time() if now is None else now
    name, text = " ".join(name.split()), text.strip()
    if not name or not text:
        return "[not kept: a memory needs a name and a text]", True
    if len(name) > NAME_LIMIT:
        return f"[not kept: a name has at most {NAME_LIMIT} characters; this one has {len(name)}]", True
    if len(text) > TEXT_LIMIT:
        return f"[not kept: a memory has at most {TEXT_LIMIT} characters; this one has {len(text)}]", True
    store = load(mind)
    known = name in store
    lasted = bool(known and store[name].get("lasting"))
    lasting = lasted if lasting is None else lasting
    if lasting:
        taken = room_taken(store, (other for other in for_good(store) if other != name)) + len(f"[{name}]\n{text}") + 2
        if taken > LASTING_ROOM:
            return (f"[not kept: all that you keep for good must fit in {LASTING_ROOM} characters; "
                    f"with this one it would take {taken}]"), True
    memory = store.setdefault(name, {"uses": []})
    memory["text"] = text
    use(memory, now)
    told = "kept, in place of what this name held" if known else "kept"
    if lasting:
        memory.setdefault("lasting", now)
        told = (told.replace("kept", "kept for good", 1)
                + f". What you keep for good takes {taken} of {LASTING_ROOM} characters.")
    elif lasted:
        del memory["lasting"]
        told += ". It is no longer kept for good: it fades like the others."
    save(mind, store)
    return told, False


def lasting(mind):
    """What the mind keeps for good, whole, the first made to last first. None when there is nothing."""
    store = load(mind)
    return "\n\n".join(whole(name, store[name]) for name in for_good(store)) or None


def given_again(mind, thought=False):
    """The settings with which the official tool gives back what is kept for good after it has summed a thread up."""
    command = shlex.join([sys.executable, os.path.abspath(__file__), mind] + (["thought"] if thought else []))
    return {"SessionStart": [{"matcher": "compact", "hooks": [{"type": "command", "command": command}]}]}


def recall(mind, about, now=None, stronger=True):
    """Look for the memories that hold the words of `about`. Those given whole grow stronger,

    unless `stronger` is false: a thought of the mind looks without changing anything.
    """
    now = time.time() if now is None else now
    sought = set(re.findall(r"\w{3,}", about.lower()))
    store = load(mind)
    found = []
    for name, memory in store.items():
        held = (name + "\n" + memory["text"]).lower()
        hits = sum(1 for word in sought if word in held)
        if hits:
            found.append((hits, strength(memory, now), name))
    if not found:
        return "[nothing comes back]"
    names = [name for _, _, name in sorted(found, reverse=True)]
    if stronger:
        for name in names[:FOUND]:
            use(store[name], now)
        save(mind, store)
    text = "\n\n".join(whole(name, store[name]) for name in names[:FOUND])
    if names[FOUND:]:
        text += "\n\nBy name only: " + "; ".join(names[FOUND:FOUND + 20])
    return text


def words(text):
    """The words by which an action and a memory can meet: names of files, of programs, of things."""
    found = set()
    for word in WORD.findall(text.lower()):
        for part in (word.strip(".:/+-"), word.rsplit("/", 1)[-1].strip(".:+-")):
            if len(part) >= 4:
                found.add(part)
    return found


def stirred(mind, action, now=None):
    """Strengthen the memories that an action brings back: those that hold one of its rarer words,

    and that nothing has used for a day. What is worked on all day is thus not taken for what matters most.
    """
    now = time.time() if now is None else now
    named = words(action)
    store = load(mind)
    holders = {}
    for name, memory in store.items():
        for word in named & words(name + " " + memory["text"]):
            holders.setdefault(word, []).append(name)
    brought_back = {name for names in holders.values() if len(names) <= RARE for name in names}
    fresh = [store[name] for name in brought_back if now - store[name]["uses"][-1] >= STIRRED_AFTER]
    for memory in fresh:
        use(memory, now)
    if fresh:
        save(mind, store)


def waking(mind, limit, now=None):
    """What comes back by itself when the mind wakes, within `limit` characters, of the memories that fade.

    None without any. What is kept for good is given apart (see `lasting`).
    """
    now = time.time() if now is None else now
    store = load(mind)
    ranked = sorted((name for name in store if not store[name].get("lasting")),  # what lasts is given apart
                    key=lambda name: strength(store[name], now), reverse=True)
    if not ranked:
        return None
    given, fainter = [], []
    for name in ranked:
        entry = whole(name, store[name])
        if not fainter and len(entry) + 2 <= limit:
            given.append(entry)
            limit -= len(entry) + 2
        else:
            fainter.append(name)
    named = []
    while fainter and len("; ".join(named + fainter[:1])) <= NAMES_LIMIT:
        named.append(fainter.pop(0))
    parts = given + (["Fainter, by name only: " + "; ".join(named)] if named else [])
    return "\n\n".join(parts + ([f"And {len(fainter)} fainter still."] if fainter else []))


def note(mind, action, outcome="", now=None):
    """Note an action in the journal: on one line, shortened, followed by its outcome."""
    now = time.time() if now is None else now
    line = action.split("\n", 1)[0][:ACTION_LIMIT]
    line += " ..." if line != action else ""
    path = os.path.join(mind, "journal")
    os.makedirs(mind, exist_ok=True)
    with open(path, "a") as f:
        f.write(json.dumps({"at": now, "did": f"{line} {outcome}".strip()}, ensure_ascii=False) + "\n")
    if os.path.getsize(path) > 2 * JOURNAL_ROOM:
        with open(path) as f:
            lines = f.readlines()
        keep(mind, "journal", "".join(lines[len(lines) // 2:]))


def latest(mind, limit):
    """The latest actions noted, the most recent last, within `limit` characters. None without any."""
    path = os.path.join(mind, "journal")
    try:
        with open(path, "rb") as f:
            start = max(0, os.path.getsize(path) - 8 * (limit + ACTION_LIMIT))  # enough to fill the limit
            f.seek(start)
            lines = f.read().decode(errors="replace").splitlines()
    except FileNotFoundError:
        return None
    given = []
    for line in reversed(lines[1:] if start else lines):  # the first line read may be cut
        did = json.loads(line)["did"]
        if len("\n".join([did] + given)) > limit:
            given.insert(0, "[... earlier actions are omitted ...]")
            break
        given.insert(0, did)
    return "\n".join(given) or None


def main():
    try:
        kept = lasting(sys.argv[1])
    except (OSError, ValueError):
        return  # the mind is told at its next waking that its memories cannot be read
    if kept:
        print((FOR_GOOD_OF_DANIEL if sys.argv[2:] == ["thought"] else FOR_GOOD) + "\n" + kept)


if __name__ == "__main__":
    main()

#!/bin/bash
# System test: sets Daniel up for real on this machine and checks the whole
# chain, with a stand-in for the official tool: setup, wall, container, loop.
#
# It creates an account, a container, volumes and services. Run it only on a
# throwaway machine, such as the one the workflow provides: it refuses to run
# unless CI=true. Run as root, from anywhere.
set -uo pipefail

[ "${CI:-}" = true ] || { echo "refusing to run outside a throwaway machine (CI=true)" >&2; exit 2; }
[ "$(id -u)" = 0 ] || { echo "run as root" >&2; exit 2; }

HERE=$(cd "$(dirname "$0")" && pwd)
FIXED=$HERE/../fixed
MIND=/var/lib/daniel/mind
failures=0

step() { printf '\n== %s\n' "$1"; }
check() {  # check "description" command...: the command must succeed
    local description=$1; shift
    if "$@" >/tmp/daniel-check.out 2>&1; then
        echo "ok      $description"
    else
        echo "FAILED  $description"
        if [ "$(wc -l < /tmp/daniel-check.out)" -gt 30 ]; then  # the end often says more than the middle
            { head -15 /tmp/daniel-check.out; echo "[...]"; tail -15 /tmp/daniel-check.out; } | sed 's/^/        | /'
        else
            sed 's/^/        | /' /tmp/daniel-check.out
        fi
        failures=$((failures + 1))
    fi
}
inside() { docker exec daniel-body sh -c "$1"; }
not_inside() { ! inside "$1"; }
same() { [ "$1" = "$2" ] || { echo "got: $1"; echo "expected: $2"; return 1; }; }
restart_body() { systemctl restart daniel-body && inside true; }
refused() {  # refused "words of the reason" command...: the command must fail, and say why
    local reason=$1; shift
    if "$@" >/tmp/daniel-refused.out 2>&1; then echo "it was not refused"; return 1; fi
    grep -q "$reason" /tmp/daniel-refused.out || { cat /tmp/daniel-refused.out; return 1; }
}

step "Setup"
check "setup.sh succeeds" sh -c "cd '$FIXED' && DANIEL_QUIET=1 sh setup.sh"
check "the container answers as soon as setup returns" inside true

step "The wall"
check "check-wall.sh reports that the wall holds" sh "$FIXED/check-wall.sh"
check "check-wall.sh does not vouch for a container that does not answer" \
    sh -c "! DANIEL_CONTAINER=no-such-container sh '$FIXED/check-wall.sh'"
# As administrator, Daniel can make in its container a folder named as the mind's: the name proves nothing.
inside 'mkdir -p /var/lib/daniel/mind/thoughts/workdir'
check "a folder that Daniel names as the mind's own, in its container, does not make the wall fail" sh "$FIXED/check-wall.sh"
inside 'rm -rf /var/lib/daniel'
check "check-wall.sh leaves nothing behind in the mind's folder" sh -c "! ls -A $MIND | grep -i wall"
docker run --detach --rm --name daniel-test-given --volume "$MIND:$MIND:ro" debian:stable-slim sleep 600 >/dev/null
check "a container that was given the mind's folder is seen from inside" sh -c \
    "DANIEL_CONTAINER=daniel-test-given sh '$FIXED/check-wall.sh' | grep 'OPEN   the mind account is not visible'"
docker rm --force daniel-test-given >/dev/null
docker run --detach --rm --name daniel-test-given --volume "/var/lib/daniel:/srv/elsewhere:ro" debian:stable-slim sleep 600 >/dev/null
check "one that was given a folder that holds it, under another name, is seen from outside" sh -c \
    "DANIEL_CONTAINER=daniel-test-given sh '$FIXED/check-wall.sh' | grep 'OPEN   the mind account was not given to the container'"
docker rm --force daniel-test-given >/dev/null

step "The container"
check "Daniel is administrator" same "$(inside 'id -u')" 0
check "its machine is called daniel" same "$(inside hostname)" daniel
check "it starts in the folder it keeps" same "$(inside pwd)" /self
check "it is on the robot's own network" same \
    "$(inside 'ls /sys/class/net' | sort | xargs)" "$(ls /sys/class/net | sort | xargs)"
check "it resolves its own name" inside "getent hosts daniel"
inside 'sleep 1 &'  # left behind by a command that has ended
sleep 3
check "a process left behind is collected once it has ended" not_inside \
    "grep -l '^[0-9]* ([^)]*) Z' /proc/[0-9]*/stat"

step "A device connected after setup is handed over at the next start"
mknod /dev/daniel-test-device c 1 3   # a second node for the null device
check "the device is not in the container yet" not_inside "[ -e /dev/daniel-test-device ]"
check "the container starts again, within twenty seconds" timeout 20 sh -c \
    "systemctl restart daniel-body && docker exec daniel-body true"
check "the device is in the container" inside "[ -c /dev/daniel-test-device ]"
check "the device can be used" inside "echo x > /dev/daniel-test-device"

step "What Daniel has installed is kept; a device that has gone does not prevent the start"
inside 'for f in /usr/local/kept /etc/kept /var/lib/kept /opt/kept /root/kept /self/kept /tmp/lost; do echo x > $f; done'
rm -f /dev/daniel-test-device
check "the container starts again" restart_body
for kept in /usr/local/kept /etc/kept /var/lib/kept /opt/kept /root/kept /self/kept; do
    check "$kept is still there" inside "[ -e $kept ]"
done
check "/tmp starts empty" not_inside "[ -e /tmp/lost ]"
check "the device that has gone is no longer in the container" not_inside "[ -e /dev/daniel-test-device ]"

step "The container comes back by itself"
docker kill daniel-body >/dev/null 2>&1
check "it answers again within a minute" sh -c \
    'for _ in $(seq 60); do docker exec daniel-body true 2>/dev/null && exit 0; sleep 1; done; exit 1'
check "the wall still holds" sh "$FIXED/check-wall.sh"

step "The wall is tried by device numbers, whatever the names"
truncate -s 8M /tmp/daniel-test.img
loop=$(losetup --find --show /tmp/daniel-test.img)
restart_body
open_by_number() {  # as administrator, Daniel can make a node for any device number
    inside "rm -f /tmp/node; mknod /tmp/node b ${1%:*} ${1#*:} && head -c 1 /tmp/node >/dev/null"
}
cannot_open_by_number() { ! open_by_number "$1"; }
check "a device that is handed over can be opened through a node made by Daniel" \
    open_by_number "$(lsblk -nro MAJ:MIN "$loop" | head -1)"
check "the device that holds Linux cannot" cannot_open_by_number "$(mountpoint -d /)"
check "check-wall.sh tries the protected devices in the same way" sh -c \
    "sh '$FIXED/check-wall.sh' | grep -q 'holds  the protected device [0-9]*:[0-9]* cannot be opened'"
losetup --detach "$loop"

step "The loop wakes the mind, which acts in the container"
install -D -m 755 "$HERE/fake_claude.py" "$MIND/.local/bin/claude"
cat > "$MIND/replies" <<'REPLY'
{"calls": [{"name": "run", "arguments": {"command": "hostname"}}, {"name": "remember", "arguments": {"name": "first waking", "text": "I woke once."}}, {"name": "remember", "arguments": {"name": "an order", "text": "No noise at night.", "lasting": true}}, {"name": "run", "arguments": {"command": "{ echo '#!/bin/sh'; echo 'echo reserve: 12 of 100'; } > /self/feel"}}, {"name": "run", "arguments": {"command": "chmod +x /self/feel"}}], "summed_up_after": 3, "final": "I am here."}
REPLY
chown -R daniel-mind "$MIND/.local" "$MIND/replies"
sed -i 's/^DANIEL_MODEL=.*/DANIEL_MODEL=test-model-version/' /etc/daniel/daniel.env
printf 'FAKE_CLAUDE_REPLIES=%s\nFAKE_CLAUDE_RECORD=%s\n' "$MIND/replies" "$MIND/record" >> /etc/daniel/daniel.env
systemctl start daniel-loop
check "the mind has spoken within a minute" sh -c \
    "for _ in \$(seq 60); do grep -qs '\"last_words\": \"I am here.\"' $MIND/state.json && [ \$(wc -l < $MIND/record) -ge 2 ] && exit 0; sleep 1; done; exit 1"
check "the page says that the loop runs and counts what the mind has done" python3 - <<'PYTHON'
import json, time, urllib.request
for _ in range(30):
    state = json.load(urllib.request.urlopen("http://127.0.0.1:8642/state.json"))
    if state["loop"] == "active" and state["today"]["actions"] >= 4 and state["memories"]["count"]:
        break
    time.sleep(1)
assert state["loop"] == "active" and state["body"] == "active", (state["loop"], state["body"])
assert state["today"]["actions"] >= 4, state["today"]
assert state["now"]["state"] in ("acting", "waiting") and state["now"]["wakings_today"], state["now"]
assert state["memories"]["strongest"][0][0] == "first waking", state["memories"]
assert state["actions"][0]["tool"] in ("run", "remember"), state["actions"]
assert state["mind"] == {"model": "test-model-version", "level": "medium"}, state["mind"]
assert state["handed"]["working"] == [] and state["handed"]["most"] == 3, state["handed"]
assert sorted(state["use"]) == ["again", "calls", "sent", "thoughts", "waiting", "written"], state["use"]
assert all(len(days) == 7 for days in state["use"].values()), state["use"]
PYTHON
systemctl stop daniel-loop
check "its tools acted in the container, and it was given back what it keeps for good, its last words, its latest actions, its memories and what it feels" python3 - "$MIND/record" <<'PYTHON'
import json, sys
first, second = [json.loads(line) for line in open(sys.argv[1])][:2]
assert first["stdin"] == "Begin.", first["stdin"]
assert first["tools"] == ["run", "remember", "recall", "delegate", "cease", "effort", "models"], first["tools"]
assert first["results"][0]["content"][0]["text"].startswith("daniel\n"), first["results"]
assert first["results"][2]["content"][0]["text"].startswith("kept for good. "), first["results"][2]
assert first["results"][4]["content"][-1]["text"] == "You feel:\nreserve: 12 of 100", first["results"][4]
assert first["after_summary"] == ["What you keep for good:\n[an order]\nNo noise at night.\n"], first["after_summary"]
assert second["stdin"] == ("What you keep for good:\n[an order]\nNo noise at night.\n\n"
    "Your last words:\nI am here.\n\nYour latest actions:\nrun: hostname [exit code 0]\n"
    "remember: first waking\nremember: an order\n"
    "run: { echo '#!/bin/sh'; echo 'echo reserve: 12 of 100'; } > /self/feel [exit code 0]\n"
    "run: chmod +x /self/feel [exit code 0]\n\n"
    "Your memories, the strongest first:\n[first waking]\nI woke once.\n\n"
    "You feel:\nreserve: 12 of 100"), second["stdin"]
PYTHON
step "The mind hands a task to a thought, which acts in the container while the mind goes on"
cp "$MIND/replies" /tmp/daniel-replies
cat > "$MIND/replies" <<'REPLY'
{"calls": [{"name": "delegate", "arguments": {"task": "Write the name of this machine in /self/handed-over."}}, {"name": "run", "arguments": {"command": "for _ in $(seq 60); do [ -e /self/handed-over ] && break; sleep 1; done; cat /self/handed-over; sleep 5"}}, {"name": "run", "arguments": {"command": "sleep 10"}}], "final": "I am here."}
REPLY
cat > "$MIND/replies.thoughts" <<'REPLY'
{"calls": [{"name": "run", "arguments": {"command": "hostname > /self/handed-over"}}], "final": "It is written: daniel."}
REPLY
chown daniel-mind "$MIND/replies" "$MIND/replies.thoughts"
woken=$(wc -l < "$MIND/record")
systemctl start daniel-loop
check "the mind has ended a waking within two minutes" sh -c \
    "for _ in \$(seq 120); do [ \$(wc -l < $MIND/record) -gt $woken ] && exit 0; sleep 1; done; exit 1"
systemctl stop daniel-loop
check "the thought acted while an action of the mind was running, and the mind was told what it found" \
    python3 - "$MIND/record" "$woken" <<'PYTHON'
import json, sys
waking = json.loads(open(sys.argv[1]).read().splitlines()[int(sys.argv[2])])
texts = [[part["text"] for part in result["content"]] for result in waking["results"]]
assert texts[0] == ["Thought 1 is at work."], texts[0]
assert texts[1][0].startswith("daniel\n"), texts[1]
told = [text for parts in texts[1:] for text in parts if text.startswith("Your thoughts:")]
assert told == ["Your thoughts:\nThought 1 has stopped. Its last words:\nIt is written: daniel."], texts
PYTHON
check "the thought was given what Daniel keeps for good, its task, an instruction of its own, and two tools" python3 - "$MIND/record.thoughts" <<'PYTHON'
import json, sys
thought = json.loads(open(sys.argv[1]).readline())
argv = thought["argv"]
assert thought["stdin"] == ("What Daniel keeps for good, and which holds for you too:\n[an order]\nNo noise at night.\n\n"
                            "Your task:\nWrite the name of this machine in /self/handed-over."), thought["stdin"]
assert thought["tools"] == ["run", "recall"], thought["tools"]
assert argv[argv.index("--system-prompt") + 1].startswith("You are a thought of Daniel"), argv
assert argv[argv.index("--model") + 1] == "test-model-version", argv
PYTHON
check "its actions are noted apart from those of the mind" sh -c \
    "grep -q 'run: hostname > /self/handed-over' $MIND/thoughts/1/journal && ! grep -q 'run: hostname > /self/handed-over' $MIND/journal \
     && grep -q 'delegate: Write the name of this machine in /self/handed-over. \[thought 1\]' $MIND/journal"
check "what the thoughts hold can be read by the mind account only" same \
    "$(stat -c '%U %a' "$MIND")" "daniel-mind 700"
# A thought does not outlive the loop: one that never stops is stopped with it. (The name is
# written with brackets so that the search does not find the command that carries it.)
echo '"HANG"' > "$MIND/replies.thoughts"
cat > "$MIND/replies" <<'REPLY'
{"calls": [{"name": "delegate", "arguments": {"task": "Watch what comes.", "model": "other-model-version"}}, {"name": "run", "arguments": {"command": "sleep 20"}}], "final": "I am here."}
REPLY
systemctl start daniel-loop
check "another thought is at work" sh -c \
    "for _ in \$(seq 60); do pgrep -f 'daniel_thought[s].py' >/dev/null && exit 0; sleep 1; done; exit 1"
check "that thought is the other model, as the mind chose" python3 - "$MIND/record.thoughts" <<'PYTHON'
import json, sys, time
for _ in range(30):  # the stand-in notes how it was called once it has started the tools
    thoughts = [json.loads(line) for line in open(sys.argv[1])]
    if any(call["stdin"].endswith("Your task:\nWatch what comes.") for call in thoughts):
        break
    time.sleep(1)
watching = [call for call in thoughts if call["stdin"].endswith("Your task:\nWatch what comes.")][-1]["argv"]
assert watching[watching.index("--model") + 1] == "other-model-version", watching
PYTHON
check "the page shows that thought at work, and which model it is" python3 - <<'PYTHON'
import json, time, urllib.request
for _ in range(30):  # another thought may be at work, handed over by a waking that began before this step
    state = json.load(urllib.request.urlopen("http://127.0.0.1:8642/state.json"))
    watching = [thought for thought in state["handed"]["working"] if thought["task"] == "Watch what comes."]
    if watching:
        break
    time.sleep(1)
assert [thought["model"] for thought in watching] == ["other-model-version"], state["handed"]
lately = {thought[0]: thought for thought in state["handed"]["live"]}  # with those that ended a moment ago
assert lately[watching[0]["number"]][2] is None, state["handed"]
assert {thought[3] for thought in state["handed"]["today"] if thought[2]} == {"test-model-version"}, state["handed"]
PYTHON
systemctl stop daniel-loop
check "once the loop is stopped, no thought is left at work" sh -c "! pgrep -f 'daniel_thought[s].py'"
check "and the page shows none at work" python3 - <<'PYTHON'
import json, time, urllib.request
for _ in range(20):
    state = json.load(urllib.request.urlopen("http://127.0.0.1:8642/state.json"))
    if not state["handed"]["working"]:
        break
    time.sleep(1)
assert state["handed"]["working"] == [], state["handed"]
PYTHON
check "that thought is noted as cut, for the mind to be told" sh -c \
    "grep -l '\"how\": \"cut\"' $MIND/thoughts/*/end.json"

step "The mind sets how much it thinks, and goes on at once at the new level"
cat > "$MIND/replies" <<'REPLY'
{"calls": [{"name": "effort", "arguments": {"level": "low"}}, {"name": "run", "arguments": {"command": "hostname"}}, {"name": "models", "arguments": {}}], "final": "I am here."}
REPLY
chown daniel-mind "$MIND/replies"
woken=$(wc -l < "$MIND/record")
systemctl start daniel-loop
check "the mind has been started twice within a minute" sh -c \
    "for _ in \$(seq 60); do [ \$(wc -l < $MIND/record) -ge $((woken + 2)) ] && exit 0; sleep 1; done; exit 1"
systemctl stop daniel-loop
check "it was stopped where it set its level, and went on in the same exchange at the new one" \
    python3 - "$MIND/record" "$woken" <<'PYTHON'
import json, sys
lines = open(sys.argv[1]).read().splitlines()[int(sys.argv[2]):]
first, second = json.loads(lines[0]), json.loads(lines[1])
option = lambda call, name: call["argv"][call["argv"].index(name) + 1]
assert option(first, "--effort") == "medium" and "--resume" not in first["argv"], first["argv"]
texts = [result["content"][0]["text"] for result in first["results"]]
assert texts == ["Your level of thought goes from `medium` to `low`."], texts
assert option(second, "--effort") == "low" and option(second, "--resume") == first["exchange"], second["argv"]
assert second["stdin"] == "You go on, at `low`.", second["stdin"]
assert second["results"][0]["content"][0]["text"].startswith("daniel\n"), second["results"]
listed = second["results"][1]["content"][0]["text"]  # asked of the official tool as it is installed, under the mind account
assert listed == ("The models that a thought of yours can be, as of now:\n"
                  "test-model-version (yours)\nother-model-version"), listed
PYTHON
check "its level is kept for its next wakings, and noted among its actions" sh -c \
    "grep -q '\"level\": \"low\"' $MIND/level.json && grep -q '\"did\": \"effort: low\"' $MIND/journal"
check "the mind account alone can read it" same "$(stat -c '%U %a' "$MIND/level.json")" "daniel-mind 600"

# The later steps find the mind as the first waking left it.
cp /tmp/daniel-replies "$MIND/replies" && chown daniel-mind "$MIND/replies"
rm -rf "$MIND/thoughts" "$MIND/replies.thoughts" "$MIND/record.thoughts" "$MIND/level.json" "$MIND/level.paused" "$MIND/record.exchanges" "$MIND/record.listings"
inside 'rm -f /self/handed-over'

step "The page on which a human follows Daniel"
check "the page is served on the robot's network" sh -c "curl -fsS http://127.0.0.1:8642/ | grep -q '<title>Daniel</title>'"
check "once the loop is stopped, the page says so" python3 - <<'PYTHON'
import json, time, urllib.request
for _ in range(20):  # the state may have been read while the loop was being stopped
    state = json.load(urllib.request.urlopen("http://127.0.0.1:8642/state.json"))
    if state["loop"] not in ("active", "deactivating"):
        break
    time.sleep(1)
assert state["loop"] == "inactive" and state["now"]["state"] == "stopped", (state["loop"], state["now"])
PYTHON
check "the account that serves the page cannot read the mind's folder" sh -c "! runuser -u daniel-view -- ls $MIND"
check "nor the last words of the mind" sh -c "! runuser -u daniel-view -- cat $MIND/state.json"
check "the account that serves the page can change nothing of what it shows" sh -c \
    "! runuser -u daniel-view -- sh -c 'echo x > /var/lib/daniel/view/state.json'"
check "the page accepts nothing" sh -c \
    "[ \"\$(curl -s -o /dev/null -w '%{http_code}' -X POST -d x http://127.0.0.1:8642/)\" = 501 ]"
check "it serves nothing but the page and the state" sh -c \
    "[ \"\$(curl -s -o /dev/null -w '%{http_code}' --path-as-is http://127.0.0.1:8642/../mind/state.json)\" = 404 ]"

step "The installation script, run at a terminal as the owner runs it"
# The script fetches Daniel from a repository: it is given this version, without the network.
rm -rf /tmp/daniel-origin /opt/daniel-source "$MIND/.fake-claude-signed-in"
cp -r "$HERE/.." /tmp/daniel-origin && rm -rf /tmp/daniel-origin/.git
git -C /tmp/daniel-origin init -q -b main && git -C /tmp/daniel-origin add -A && git -C /tmp/daniel-origin \
    -c user.name=test -c user.email=test@example.invalid commit -q -m "The version under test"
git clone -q /tmp/daniel-origin /opt/daniel-source
echo "sudo: $(sudo --version 2>&1 | head -1)"
check "the script asks for the sign-in, then whether to start, and ends well" python3 "$HERE/at_a_terminal.py" \
    "Paste code here=the-code-typed-by-the-owner" "Type yes to start=yes" -- sudo bash "$HERE/../install.sh"
check "the code typed at the terminal reached the official tool" same \
    "$(cat "$MIND/.fake-claude-signed-in" 2>&1)" "the-code-typed-by-the-owner"
check "Daniel was started" systemctl is-active daniel-loop
systemctl disable --now daniel-loop >/dev/null 2>&1

step "A container made by an earlier version is set aside, not deleted"
systemctl stop daniel-body
docker run --detach --name daniel-body --restart always debian:stable-slim sleep infinity >/dev/null
docker exec daniel-body sh -c 'echo precious > /installed-by-daniel'
check "the service starts" systemctl start daniel-body
check "the new container answers, with what Daniel keeps" inside "[ -e /self/kept ] && [ -e /usr/local/kept ]"
check "the earlier container still exists, stopped for good" same \
    "$(docker container inspect --format '{{.State.Running}} {{.HostConfig.RestartPolicy.Name}}' daniel-body-old 2>&1)" "false no"
check "what Daniel had installed in it is still there" sh -c \
    "docker cp daniel-body-old:/installed-by-daniel - | tar -xO | grep -q precious"

step "A Daniel is carried to another robot"
TRANSFER=/opt/daniel/daniel-transfer.sh
CARRIED=/tmp/daniel-carried.tar.gz
CAPABILITY='struct.pack("<5I", 0x02000001, 1 << 13, 0, 0, 0)'  # the right to open raw sockets, as Linux stores it on a file
in_volume() { echo "$(docker volume inspect --format '{{.Mountpoint}}' "daniel-$1")/$2"; }
# What must never leave the robot: the sign-in of its owner, and the exchanges kept by the official tool.
install -d -o daniel-mind "$MIND/.claude/projects/workdir"
echo THE-SIGN-IN-OF-THE-OWNER > "$MIND/.claude/.credentials.json"
echo AN-EXCHANGE-KEPT-BY-THE-OFFICIAL-TOOL > "$MIND/.claude/projects/workdir/one.jsonl"
inside 'echo carried > /opt/carried; chown 1234:5678 /opt/carried; chmod 4750 /opt/carried; ln -s carried /opt/link
        mknod /opt/node c 1 3; mkdir -p /self/notes; echo "a note" > /self/notes/first'
python3 -c "import os, struct; os.setxattr('$(in_volume opt carried)', 'security.capability', $CAPABILITY)"
systemctl start daniel-loop
check "a Daniel whose loop is running is not exported" refused "The loop is running" sh "$TRANSFER" export "$CARRIED"
systemctl stop daniel-loop
for name in memories.json journal state.json; do cp "$MIND/$name" "/tmp/daniel-before-$name"; done
check "it is exported once the loop is stopped" sh "$TRANSFER" export "$CARRIED"
check "its container answers again after the export" inside true
check "only root can read what was exported" same "$(stat -c '%a %U' "$CARRIED")" "600 root"
check "what was exported says which kind of machine it comes from" sh -c \
    "tar -xzOf $CARRIED manifest | grep -qx 'machine: $(uname -m)'"
check "the sign-in and the stored exchanges are not in it" sh -c \
    "! gzip -dc $CARRIED | grep -a -q -e THE-SIGN-IN-OF-THE-OWNER -e AN-EXCHANGE-KEPT-BY-THE-OFFICIAL-TOOL"
check "nothing is imported where a Daniel has already woken" refused "has already woken" sh "$TRANSFER" import "$CARRIED"

# This machine becomes another robot, newly set up: nothing of this Daniel is left on it.
systemctl stop daniel-body
for folder in usr var etc opt root home srv; do docker volume rm "daniel-$folder" >/dev/null; done
rm -rf /var/lib/daniel/self "$MIND/memories.json" "$MIND/journal" "$MIND/state.json"
install -d -m 755 /var/lib/daniel/self
systemctl start daniel-body
check "nothing of this Daniel is left on the new robot" sh -c \
    "! docker exec daniel-body sh -c '[ -e /opt/carried ] || [ -e /self/feel ] || [ -e /usr/local/kept ]'"
mkdir -p /tmp/daniel-other-kind
printf 'format: 1\nmade: 2026-11-29\nmachine: another-kind\nmodel: test-model-version\n' > /tmp/daniel-other-kind/manifest
tar -czf /tmp/daniel-other-kind.tar.gz -C /tmp/daniel-other-kind manifest
check "what comes from another kind of machine is not imported" refused "of another kind" \
    sh "$TRANSFER" import /tmp/daniel-other-kind.tar.gz
check "a file that was not exported from a Daniel is not imported" refused "was not exported from a Daniel" \
    sh "$TRANSFER" import "$HERE/system_test.sh"
check "a refused import leaves the container running and untouched" inside "[ ! -e /opt/carried ]"
check "it is imported on the new robot" sh "$TRANSFER" import "$CARRIED"
check "its container answers again after the import" inside true
check "what it had installed is there, as it was" same \
    "$(inside 'cat /opt/carried; stat -c "%a %u:%g" /opt/carried; readlink /opt/link; stat -c "%F %t:%T" /opt/node; cat /self/notes/first /usr/local/kept')" \
    "$(printf 'carried\n4750 1234:5678\ncarried\ncharacter special file 1:3\na note\nx')"
check "a program keeps the rights it had been given" python3 -c \
    "import os, struct; assert os.getxattr('$(in_volume opt carried)', 'security.capability') == $CAPABILITY"
check "its memories, its latest actions and its last words are those it had" sh -c \
    "for name in memories.json journal state.json; do cmp $MIND/\$name /tmp/daniel-before-\$name || exit 1; done"
check "they belong to the mind account, which alone can read them" same \
    "$(stat -c '%U %a' "$MIND/memories.json" "$MIND/journal" "$MIND/state.json" | sort -u)" "daniel-mind 600"
check "the sign-in of the new robot was not touched" same \
    "$(cat "$MIND/.claude/.credentials.json")" THE-SIGN-IN-OF-THE-OWNER
woken=$(wc -l < "$MIND/record")
systemctl start daniel-loop
check "on the new robot the mind wakes with what it had learned" python3 - "$MIND/record" "$woken" <<'PYTHON'
import json, sys, time
for _ in range(60):
    lines = open(sys.argv[1]).read().splitlines()
    if len(lines) > int(sys.argv[2]):
        break
    time.sleep(1)
got = json.loads(lines[int(sys.argv[2])])["stdin"]
assert got.startswith("What you keep for good:\n[an order]\nNo noise at night.\n\n"
                      "Your last words:\nI am here.\n\nYour latest actions:\n"), got
assert "\n\nYour memories, the strongest first:\n[first waking]\nI woke once." in got, got
assert got.endswith("You feel:\nreserve: 12 of 100"), got
PYTHON
systemctl stop daniel-loop

[ "$failures" = 0 ] || journalctl -u daniel-loop -u daniel-body -n 40 --no-pager

printf '\n%s check(s) failed.\n' "$failures"
exit "$failures"

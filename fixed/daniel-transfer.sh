#!/bin/sh
# Carries a Daniel from one robot to another. Run as root.
#
#   sh daniel-transfer.sh export FILE   on the robot where Daniel has learned
#   sh daniel-transfer.sh import FILE   on another robot of the same kind, newly set up
#
# What is carried is what Daniel has learned: its memories, its latest actions
# and its last words, its folder /self, and what it has installed, that is the
# folders its container keeps from one start to the next (see daniel-body.sh).
#
# What is not carried: the sign-in of the owner, the official tool and the
# exchanges it stores, the notes of the loop and the configuration of the
# robot. The new robot is set up, and signed in to, by its own owner.
#
# The loop must be stopped first: a waking is never cut by a copy. The
# container is stopped for the time of the copy, so that nothing changes while
# it is read or written, and started again afterwards if it was running.
#
# Nothing is imported where a Daniel has already woken, nor on a machine of
# another kind than the one it comes from, since what Daniel has installed was
# made for that kind of machine. Nothing is said to Daniel of the move.
set -eu

ROOT=/var/lib/daniel
MIND_USER=daniel-mind
IMAGE=debian:stable-slim
FORMAT=1
MIND_FILES="memories.json journal state.json"  # its memories, its latest actions, its last words
HERE=$(cd "$(dirname "$0")" && pwd)
KEPT=$(sed -n 's/^KEPT="\(.*\)"$/\1/p' "$HERE/daniel-body.sh" 2>/dev/null || true)  # the folders its container keeps

stage="" part="" body_was=""

fail() { echo "$*" >&2; exit 1; }

finish() {
    [ -z "$stage" ] || rm -rf "$stage"
    [ -z "$part" ] || rm -f "$part"
    [ "$body_was" != active ] || systemctl start daniel-body
}

model() { sed -n 's/^DANIEL_MODEL=//p' /etc/daniel/daniel.env 2>/dev/null | tail -n 1; }

# The carried folders, as the helper container sees them; $1 says whether it may write them.
mounts() {
    printf -- '--volume %s:/carried/self:%s ' "$ROOT/self" "$1"
    for folder in $KEPT; do
        printf -- '--volume daniel-%s:/carried/%s:%s ' "$folder" "$folder" "$1"
    done
}

stop_body() {
    body_was=$(systemctl is-active daniel-body 2>/dev/null || true)
    systemctl stop daniel-body 2>/dev/null || true
    ! docker container inspect daniel-body >/dev/null 2>&1 ||
        fail "Daniel's container is still there after its service was stopped: nothing was copied."
}

export_daniel() {
    [ ! -e "$file" ] || fail "$file exists already: nothing was exported."
    stage=$(mktemp -d)
    mkdir "$stage/mind"
    for name in $MIND_FILES; do
        [ ! -f "$ROOT/mind/$name" ] || cp "$ROOT/mind/$name" "$stage/mind/$name"
    done
    cat > "$stage/manifest" <<MANIFEST
format: $FORMAT
made: $(date -u +%Y-%m-%d)
machine: $(uname -m)
model: $(model)
MANIFEST
    part="$file.part"
    stop_body
    # shellcheck disable=SC2046,SC2086  # one argument per word, no spaces inside
    docker run --rm --network none --volume "$stage:/stage:ro" $(mounts ro) "$IMAGE" \
        tar --create --gzip --numeric-owner \
            --xattrs --xattrs-include=security.capability '--xattrs-include=user.*' \
            --directory /stage manifest mind --directory /carried self $KEPT > "$part"
    mv "$part" "$file"
    part=""
    echo "Daniel was exported to $file ($(du -h "$file" | cut -f1))."
    echo "The sign-in of the owner is not in it. Only root can read it: it holds everything Daniel has learned."
}

import_daniel() {
    [ -f "$file" ] || fail "$file was not found."
    { id "$MIND_USER" >/dev/null 2>&1 && [ -d "$ROOT/mind" ] && [ -d "$ROOT/self" ]; } ||
        fail "Daniel is not set up on this robot: set it up first, then import."
    manifest=$(tar --extract --gzip --to-stdout --occurrence=1 --file "$file" manifest 2>/dev/null || true)
    value() { printf '%s\n' "$manifest" | sed -n "s/^$1: //p"; }
    [ "$(value format)" = "$FORMAT" ] ||
        fail "$file was not exported from a Daniel by this version of daniel-transfer.sh: nothing was imported."
    [ "$(value machine)" = "$(uname -m)" ] ||
        fail "This Daniel comes from a machine of another kind ($(value machine)), and this one is $(uname -m): what it has installed would not run here. Nothing was imported."
    for name in $MIND_FILES; do
        [ ! -e "$ROOT/mind/$name" ] || fail "A Daniel has already woken on this robot: nothing is imported over it."
    done
    [ -z "$(ls -A "$ROOT/self")" ] || fail "A Daniel has already written in its folder on this robot: nothing is imported over it."

    stage=$(mktemp -d)
    mkdir "$stage/mind"
    stop_body
    for folder in $KEPT; do
        ! docker volume inspect "daniel-$folder" >/dev/null 2>&1 || docker volume rm "daniel-$folder" >/dev/null
    done
    # shellcheck disable=SC2046  # one argument per word, no spaces inside
    docker run --rm --interactive --network none --volume "$stage/mind:/carried/mind" $(mounts rw) "$IMAGE" \
        tar --extract --gzip --preserve-permissions --numeric-owner \
            --xattrs --xattrs-include=security.capability '--xattrs-include=user.*' \
            --directory /carried < "$file"
    for name in $MIND_FILES; do
        if [ -f "$stage/mind/$name" ] && [ ! -L "$stage/mind/$name" ]; then
            install -m 600 -o "$MIND_USER" -g "$(id -gn "$MIND_USER")" "$stage/mind/$name" "$ROOT/mind/$name"
        fi
    done
    echo "Daniel was imported, with what it had learned up to $(value made)."
    here=$(model)
    [ "$(value model)" = "$here" ] ||
        echo "It learned with the model '$(value model)', and this robot is set to '${here:-none}': with another model, another mind reads these memories."
    echo "It wakes when the loop is started, with the sign-in of this robot: systemctl enable --now daniel-loop"
}

[ "$(id -u)" = 0 ] || fail "daniel-transfer.sh must be run as root"
[ $# = 2 ] || fail "usage: sh daniel-transfer.sh export FILE | import FILE"
action=$1 file=$2
for tool in docker tar systemctl; do
    command -v "$tool" >/dev/null || fail "missing: $tool"
done
[ -n "$KEPT" ] || fail "the folders that Daniel's container keeps were not found in $HERE/daniel-body.sh"
case "$(systemctl is-active daniel-loop 2>/dev/null || true)" in
    inactive|failed|unknown|"") ;;
    *) fail "The loop is running: stop it first (systemctl stop daniel-loop), so that no waking is cut by the copy." ;;
esac

umask 077
trap finish EXIT
case "$action" in
    export) export_daniel ;;
    import) import_daniel ;;
    *) fail "usage: sh daniel-transfer.sh export FILE | import FILE" ;;
esac

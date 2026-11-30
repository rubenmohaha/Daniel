"""Tests for the page on which a human follows Daniel: what is collected, and what is served."""

import http.client
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "fixed"))

import daniel_memory  # noqa: E402
import daniel_thoughts  # noqa: E402
import daniel_view as view  # noqa: E402

NOON = time.mktime((2026, 11, 28, 12, 0, 0, 0, 0, -1))  # noon on the robot's own clock


def stamp(at):
    """A time as the official tool writes it in the exchanges it stores."""
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(at)) + ".000Z"


def said(at, *parts, usage=None, call=None):
    """What the mind said, as the official tool stores it: one entry for each part of one call to the model."""
    return {"type": "assistant", "timestamp": stamp(at), **({"requestId": call} if call else {}),
            "message": {"content": list(parts), **({"usage": usage} if usage else {})}}


def asked(new, again, written):
    """What one call cost, as the official tool notes it: tokens sent anew, read again, and written."""
    return {"input_tokens": new, "cache_read_input_tokens": again, "cache_creation_input_tokens": 0,
            "output_tokens": written}


def result(at, ident, *texts, failed=False):
    """A result as the official tool stores it: that of an action that failed is one text, marked as an error."""
    part = {"type": "tool_result", "tool_use_id": ident}
    if failed:
        part.update({"content": "\n".join(texts), "is_error": True})
    else:
        part["content"] = [{"type": "text", "text": text} for text in texts]
    return {"type": "user", "timestamp": stamp(at), "message": {"content": [part]}}


def run(ident, command):
    return {"type": "tool_use", "id": ident, "name": "mcp__body__run", "input": {"command": command}}


def lines(path, entries):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a") as f:
        for entry in entries:
            f.write(json.dumps(entry) + "\n")


class Timeline(unittest.TestCase):
    def test_the_mind_acts_from_a_waking_to_its_end_and_waits_in_between(self):
        notes = [{"at": 100, "what": "woken"}, {"at": 160, "what": "stopped"}, {"at": 400, "what": "woken"}]
        self.assertEqual(view.states(notes, [], now=500, running=True),
                         [[100, 160, "acting"], [160, 400, "waiting"], [400, 500, "acting"]])

    def test_a_waking_that_did_not_reach_the_mind_counts_as_unreachable(self):
        notes = [{"at": 100, "what": "woken"}, {"at": 103, "what": "unreachable"},
                 {"at": 163, "what": "woken"}, {"at": 166, "what": "unreachable"}, {"at": 300, "what": "woken"}]
        self.assertEqual(view.states(notes, [], now=350, running=True),
                         [[100, 300, "unreachable"], [300, 350, "acting"]])

    def test_a_waking_that_was_cut_is_followed_by_a_wait(self):
        notes = [{"at": 100, "what": "woken"}, {"at": 200, "what": "cut"}]
        self.assertEqual(view.states(notes, [], now=260, running=True),
                         [[100, 200, "acting"], [200, 260, "waiting"]])

    def test_before_a_new_start_the_loop_is_known_only_up_to_its_last_sign_of_life(self):
        notes = [{"at": 100, "what": "woken"}, {"at": 900, "what": "started"}, {"at": 950, "what": "woken"}]
        self.assertEqual(view.states(notes, [150, 240], now=1000, running=True),
                         [[100, 240, "acting"], [900, 950, "waiting"], [950, 1000, "acting"]])

    def test_a_loop_that_no_longer_runs_is_shown_up_to_its_last_sign_of_life(self):
        notes = [{"at": 100, "what": "woken"}]
        self.assertEqual(view.states(notes, [130], now=1000, running=False), [[100, 130, "acting"]])

    def test_nothing_is_shown_before_the_first_note(self):
        self.assertEqual(view.states([], [50], now=1000, running=True), [])


class WhatTheJournalSays(unittest.TestCase):
    def test_an_action_is_read_with_its_tool_and_whether_it_succeeded(self):
        actions = view.Actions()
        actions.feed({"at": 10, "did": "run: ls /sys/class [exit code 0]"})
        actions.feed({"at": 20, "did": "run: cat /nothing [exit code 1]"})
        actions.feed({"at": 30, "did": "run: sleep 999 [stopped after the time limit of 300 seconds]"})
        actions.feed({"at": 40, "did": "remember: what-i-am"})
        actions.feed({"at": 50, "did": "recall: what am I"})
        self.assertEqual([(a["tool"], a["text"], a["ok"]) for a in actions.all], [
            ("run", "ls /sys/class", True), ("run", "cat /nothing", False), ("run", "sleep 999", False),
            ("remember", "what-i-am", True), ("recall", "what am I", True)])

    def test_the_places_an_action_touches_are_named_as_daniel_writes_them(self):
        self.assertEqual(view.places("cat /sys/class/input/event2/device/name | head; ls /proc; python3 /self/try.py"),
                         ["/sys/class", "/proc", "/self/try.py"])
        self.assertEqual(view.places("echo 3/4 and a//b and http://example.org/x"), [])

    def test_a_program_counts_as_reused_once_it_is_run_after_being_written(self):
        actions = view.Actions()
        actions.feed({"at": 10, "did": "run: echo 'print(3)' | tee /self/try.py [exit code 0]"})
        actions.feed({"at": 20, "did": "run: cat > /opt/tools/say.py <<'EOF' ... [exit code 0]"})
        self.assertEqual(actions.all[-1]["reused"], 0)
        actions.feed({"at": 30, "did": "run: python3 /self/try.py --times 3 [exit code 0]"})
        actions.feed({"at": 40, "did": "run: python3 /opt/tools/say.py hello [exit code 0]"})
        actions.feed({"at": 50, "did": "run: python3 /self/try.py [exit code 0]"})
        self.assertEqual([a["reused"] for a in actions.all], [0, 0, 1, 2, 2])

    def test_an_action_is_new_when_it_touches_a_place_never_touched_before(self):
        actions = view.Actions()
        for at, did in [(10, "run: ls /proc/meminfo"), (20, "run: ls /dev/input"),
                        (30, "run: cat /proc/meminfo /dev/input/event0"), (40, "run: date")]:
            actions.feed({"at": at, "did": did + " [exit code 0]"})
        self.assertEqual([a["new"] for a in actions.all], [True, True, False, None])


class WhatTheExchangesSay(unittest.TestCase):
    def setUp(self):
        self.exchanges = view.Exchanges()

    def feed(self, *entries):
        for entry in entries:
            self.exchanges.feed(entry, "one")

    def test_the_summary_of_its_reasoning_and_its_words_are_its_thoughts(self):
        self.feed(said(100, {"type": "thinking", "thinking": "I'm looking at what is here.", "signature": "x"}),
                  said(101, {"type": "thinking", "thinking": "", "signature": "x"}),
                  said(102, {"type": "text", "text": "I can see my screen."}))
        self.assertEqual([(t["at"], t["text"], t["kind"]) for t in self.exchanges.thoughts],
                         [(100, "I'm looking at what is here.", "reasoning"), (102, "I can see my screen.", "words")])

    def test_the_time_to_decide_runs_from_a_result_to_the_next_action(self):
        self.feed(said(100, run("a", "ls")), result(104, "a", "x\n[exit code 0]"),
                  said(106, {"type": "thinking", "thinking": "Next.", "signature": "x"}),
                  said(111, run("b", "ls /proc")))
        self.assertEqual(self.exchanges.decisions, [(111, 7)])

    def test_the_size_of_the_thread_is_what_each_call_sends_back(self):
        usage = {"input_tokens": 12, "cache_read_input_tokens": 40000, "cache_creation_input_tokens": 900,
                 "output_tokens": 55}
        self.feed(said(100, run("a", "ls"), usage=usage))
        self.assertEqual(self.exchanges.thread, [(100, 40912)])

    def test_what_daniel_felt_is_found_after_an_action_and_at_a_waking(self):
        self.feed({"type": "user", "timestamp": stamp(90),
                   "message": {"content": "Your last words:\nhello\n\nYou feel:\nenergy low: 12 %"}},
                  said(100, run("a", "ls")), result(104, "a", "x\n[exit code 0]", "You feel:\nmotor 3 is hot"))
        self.assertEqual(self.exchanges.feelings, [(90, "energy low: 12 %"), (104, "motor 3 is hot")])

    def test_what_daniel_felt_after_an_action_that_failed_is_found_too(self):
        self.feed(said(100, run("a", "cat /nothing")),
                  result(104, "a", "[exit code 1]", "You feel:\nmotor 3 is hot", "Your thoughts:\nThought 1 has stopped.",
                         failed=True))
        self.assertEqual(self.exchanges.feelings, [(104, "motor 3 is hot")])

    def test_an_action_is_kept_with_when_it_began_when_it_ended_and_whether_it_failed(self):
        self.feed(said(100, run("a", "ls")), result(104, "a", "x\n[exit code 0]"),
                  said(110, run("b", "cat /nothing")), result(113, "b", "[exit code 1]", failed=True),
                  said(120, run("c", "sleep 200")))
        self.assertEqual(self.exchanges.acts, [[100, 104, True, "run"], [110, 113, False, "run"]])

    def test_the_action_under_way_is_the_one_that_has_no_result_yet(self):
        self.feed(said(100, run("a", "ls")), result(104, "a", "x"), said(110, run("b", "sleep 200")))
        self.assertEqual(self.exchanges.doing(since=0), {"at": 110, "tool": "run", "text": "sleep 200"})
        self.assertIsNone(self.exchanges.doing(since=120))  # left by a waking that has ended
        self.feed(result(130, "b", "done"))
        self.assertIsNone(self.exchanges.doing(since=0))

    def test_what_is_not_an_exchange_is_passed_over(self):
        self.feed({"type": "queue-operation"}, {"type": "assistant", "message": {"content": "text"}},
                  {"type": "assistant", "timestamp": "not a time", "message": {"content": [{"type": "text", "text": "x"}]}},
                  [1, 2], "x")
        self.assertEqual(self.exchanges.thoughts, [])


class Collected(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.mind = os.path.join(self.tmp, "mind")
        os.makedirs(self.mind)
        patch = mock.patch.object(view, "active", return_value="active")
        patch.start()
        self.addCleanup(patch.stop)

    def state(self, now=NOON):
        return view.Collector(self.mind).state(now)

    def test_without_any_record_the_state_is_empty_and_says_that_daniel_never_woke(self):
        state = self.state()
        self.assertEqual(state["now"]["state"], "never")
        self.assertEqual(len(state["days"]), 7)
        self.assertEqual(state["thoughts"], [])
        self.assertEqual(state["memories"], {"count": 0, "strongest": []})

    def test_the_state_of_the_moment_and_of_the_day(self):
        lines(os.path.join(self.mind, "wakings"), [
            {"at": NOON - 7200, "what": "started"}, {"at": NOON - 7000, "what": "woken"},
            {"at": NOON - 6400, "what": "stopped"}, {"at": NOON - 600, "what": "woken"}])
        lines(os.path.join(self.mind, "journal"), [
            {"at": NOON - 6900, "did": "run: ls /sys/class [exit code 0]"},
            {"at": NOON - 500, "did": "run: cat /nothing [exit code 1]"},
            {"at": NOON - 40, "did": "run: cat > /self/try.py <<'EOF' ... [exit code 0]"}])
        lines(os.path.join(self.mind, ".claude", "projects", "workdir", "one.jsonl"), [
            said(NOON - 500, {"type": "thinking", "thinking": "I'm reading a file.", "signature": "x"}),
            said(NOON - 499, run("a", "cat /nothing"), usage={"input_tokens": 9000}),
            result(NOON - 497, "a", "[exit code 1]", "You feel:\nsomething is wrong"),
            said(NOON - 490, run("b", "sleep 600"))])
        daniel_memory.remember(self.mind, "what-i-am", "A robot.", now=NOON - 9000)
        daniel_memory.remember(self.mind, "my-programs", "try.py", now=NOON - 100)
        state = self.state()
        now = state["now"]
        self.assertEqual((now["state"], now["since"], now["wakings_today"]), ("acting", NOON - 600, 2))
        self.assertEqual(now["last_action_at"], NOON - 40)
        self.assertEqual(state["doing"], {"at": NOON - 490, "tool": "run", "text": "sleep 600"})
        self.assertEqual(state["thoughts"][-1]["text"], "I'm reading a file.")
        today = state["days"][-1]
        self.assertEqual(today["segments"], [[NOON - 7200, NOON - 7000, "waiting"], [NOON - 7000, NOON - 6400, "acting"],
                                             [NOON - 6400, NOON - 600, "waiting"], [NOON - 600, NOON, "acting"]])
        self.assertEqual(today["acting"], 1200)
        self.assertEqual((state["today"]["actions"], state["today"]["failed"]), (3, 1))
        self.assertEqual(state["today"]["rate_now"], 0.2)  # one action in the last five minutes
        self.assertEqual(state["today"]["failures"], [[NOON - 500, "cat /nothing"]])
        self.assertEqual(state["today"]["feelings"], [[NOON - 497, "something is wrong"]])
        self.assertEqual(state["today"]["decision_median"], 7)
        self.assertEqual(state["today"]["thread_now"], 9000)
        self.assertEqual([name for name, _ in state["memories"]["strongest"]], ["my-programs", "what-i-am"])
        self.assertEqual(state["memories"]["count"], 2)
        self.assertEqual([action["text"] for action in state["actions"]],
                         ["cat > /self/try.py <<'EOF' ...", "cat /nothing", "ls /sys/class"])
        self.assertEqual(state["capacity"]["success"][-1], 67)
        self.assertEqual(state["loop"], "active")

    def test_the_latest_minutes_are_given_action_by_action_with_the_one_under_way(self):
        lines(os.path.join(self.mind, "wakings"), [{"at": NOON - 3000, "what": "woken"}])
        lines(os.path.join(self.mind, ".claude", "projects", "workdir", "one.jsonl"), [
            said(NOON - 2000, run("a", "ls")), result(NOON - 1990, "a", "x"),  # too long ago to be drawn
            said(NOON - 400, run("b", "sleep 150")), result(NOON - 250, "b", "x"),
            said(NOON - 90, run("c", "cat /nothing")), result(NOON - 88, "c", "[exit code 1]", failed=True),
            said(NOON - 30, run("d", "sleep 600"))])
        self.assertEqual(self.state()["live"], {"span": 300, "acts": [
            [NOON - 400, NOON - 250, True, "run"], [NOON - 90, NOON - 88, False, "run"], [NOON - 30, None, True, "run"]]})

    def test_an_action_left_without_a_result_by_a_waking_that_has_ended_is_not_under_way(self):
        lines(os.path.join(self.mind, "wakings"), [{"at": NOON - 300, "what": "woken"}, {"at": NOON - 100, "what": "stopped"}])
        lines(os.path.join(self.mind, ".claude", "projects", "workdir", "one.jsonl"), [said(NOON - 200, run("a", "sleep 600"))])
        self.assertEqual(self.state()["live"]["acts"], [])

    def test_the_model_of_the_mind_is_the_one_the_loop_noted_last(self):
        self.assertEqual(self.state()["mind"], {"model": None, "level": "medium"})
        lines(os.path.join(self.mind, "wakings"), [
            {"at": NOON - 900, "what": "started", "model": "first-model"}, {"at": NOON - 800, "what": "woken", "model": "first-model"},
            {"at": NOON - 700, "what": "stopped"}, {"at": NOON - 600, "what": "started", "model": "second-model"},
            {"at": NOON - 500, "what": "unreachable", "why": "usage limit reached"}])
        self.assertEqual(self.state()["mind"]["model"], "second-model")

    def test_the_level_of_thought_is_the_one_the_mind_has_set(self):
        daniel_memory.keep(self.mind, "level.json", json.dumps({"level": "high"}))
        self.assertEqual(self.state()["mind"]["level"], "high")

    def test_a_daniel_that_acted_before_the_loop_took_notes_is_not_said_never_to_have_woken(self):
        lines(os.path.join(self.mind, "journal"), [{"at": NOON - 700, "did": "run: ls [exit code 0]"}])
        now = self.state()["now"]
        self.assertEqual((now["state"], now["since"]), ("stopped", NOON - 700))

    def test_before_the_first_note_of_the_loop_the_wakings_are_those_of_the_stored_exchanges(self):
        folder = os.path.join(self.mind, ".claude", "projects", "workdir")
        lines(os.path.join(folder, "one.jsonl"), [said(NOON - 3000, run("a", "ls")), result(NOON - 2400, "a", "x")])
        lines(os.path.join(folder, "two.jsonl"), [said(NOON - 900, run("b", "ls")), result(NOON - 250, "b", "x")])
        self.assertEqual(self.state()["days"][-1]["segments"],
                         [[NOON - 3000, NOON - 2400, "acting"], [NOON - 900, NOON - 250, "acting"]])
        lines(os.path.join(self.mind, "wakings"), [{"at": NOON - 300, "what": "started"}, {"at": NOON - 200, "what": "woken"}])
        state = self.state()
        self.assertEqual(state["days"][-1]["segments"], [
            [NOON - 3000, NOON - 2400, "acting"], [NOON - 900, NOON - 300, "acting"],
            [NOON - 300, NOON - 200, "waiting"], [NOON - 200, NOON, "acting"]])
        self.assertEqual(state["now"]["wakings_today"], 3)

    def test_the_exchanges_of_a_thought_handed_a_task_are_not_read_as_those_of_the_mind(self):
        lines(os.path.join(self.mind, "wakings"), [{"at": NOON - 600, "what": "woken"}])
        mine = said(NOON - 500, {"type": "text", "text": "I hand this over."})
        other = said(NOON - 400, {"type": "text", "text": "I am a thought at work."}, usage={"input_tokens": 9000})
        mine["cwd"], other["cwd"] = os.path.join(self.mind, "workdir"), os.path.join(self.mind, "thoughts", "workdir")
        lines(os.path.join(self.mind, ".claude", "projects", "workdir", "one.jsonl"), [mine])
        lines(os.path.join(self.mind, ".claude", "projects", "thoughts-workdir", "two.jsonl"), [other])
        self.assertEqual([thought["text"] for thought in self.state()["thoughts"]], ["I hand this over."])

    def test_the_exchanges_of_a_thought_woken_where_the_mind_is_are_known_by_their_id(self):
        lines(os.path.join(self.mind, "wakings"), [{"at": NOON - 600, "what": "woken"}])
        mine = said(NOON - 500, {"type": "text", "text": "I hand this over."}, usage=asked(1000, 29000, 10))
        other = said(NOON - 400, {"type": "text", "text": "I am a thought at work."}, usage=asked(1000, 9000, 10))
        mine.update({"cwd": "/self", "sessionId": "0b3f0f4e-2f0c-4f43-9e55-5d3c1a2b7c9d"})
        other.update({"cwd": "/self", "sessionId": daniel_thoughts.session(7)})
        lines(os.path.join(self.mind, ".claude", "projects", "-self", "one.jsonl"), [mine])
        lines(os.path.join(self.mind, ".claude", "projects", "-self", "two.jsonl"), [other])
        state = self.state()
        self.assertEqual([thought["text"] for thought in state["thoughts"]], ["I hand this over."])
        self.assertEqual((state["use"]["calls"][-1], state["use"]["thoughts"][-1]), (2, 25))

    def test_what_is_added_later_is_read_once(self):
        journal = os.path.join(self.mind, "journal")
        lines(journal, [{"at": NOON - 50, "did": "run: ls [exit code 0]"}])
        collector = view.Collector(self.mind)
        self.assertEqual(collector.state(NOON)["today"]["actions"], 1)
        lines(journal, [{"at": NOON - 20, "did": "run: ls [exit code 0]"}])
        self.assertEqual(collector.state(NOON)["today"]["actions"], 2)
        self.assertEqual(collector.state(NOON)["today"]["actions"], 2)

    def test_a_journal_cut_down_to_its_latest_half_is_not_counted_twice(self):
        journal = os.path.join(self.mind, "journal")
        lines(journal, [{"at": NOON - 50 + n, "did": "run: ls [exit code 0]"} for n in range(4)])
        collector = view.Collector(self.mind)
        self.assertEqual(collector.state(NOON)["today"]["actions"], 4)
        with open(journal) as f:
            kept = f.readlines()[2:]
        daniel_memory.keep(self.mind, "journal", "".join(kept))  # as the loop cuts it down
        lines(journal, [{"at": NOON - 10, "did": "run: ls [exit code 0]"}])
        self.assertEqual(collector.state(NOON)["today"]["actions"], 5)

    def test_lines_that_cannot_be_read_are_passed_over(self):
        with open(os.path.join(self.mind, "journal"), "w") as f:
            f.write('not json\n{"at": "soon", "did": 3}\n' + json.dumps({"at": NOON - 5, "did": "run: ls [exit code 0]"}) + "\n")
        with open(os.path.join(self.mind, "wakings"), "w") as f:
            f.write("{}\n[]\n" + json.dumps({"at": NOON - 9, "what": "woken"}) + "\n")
        with open(os.path.join(self.mind, "memories.json"), "w") as f:
            f.write("{ cut")
        state = self.state()
        self.assertEqual(state["today"]["actions"], 1)
        self.assertEqual(state["now"]["state"], "acting")
        self.assertEqual(state["memories"]["count"], 0)

    def test_the_state_is_written_where_the_page_reads_it_and_can_be_read_by_all(self):
        folder = os.path.join(self.tmp, "view")
        view.write(folder, {"at": 1})
        path = os.path.join(folder, "state.json")
        with open(path) as f:
            self.assertEqual(json.load(f), {"at": 1})
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o644)


class AskedOfTheModel(unittest.TestCase):
    """What the page is given of what the mind and its thoughts ask of the model."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.mind = os.path.join(self.tmp, "mind")
        os.makedirs(self.mind)
        self.exchange = os.path.join(self.mind, ".claude", "projects", "workdir", "one.jsonl")
        patch = mock.patch.object(view, "active", return_value="active")
        patch.start()
        self.addCleanup(patch.stop)

    def use(self, now=NOON):
        return view.Collector(self.mind).state(now)["use"]

    def test_without_any_call_nothing_is_counted(self):
        self.assertEqual(self.use(), {name: [None] * 7 for name in ("calls", "sent", "again", "written", "waiting", "thoughts")})

    def test_the_calls_and_the_tokens_are_counted_day_by_day(self):
        lines(self.exchange, [
            said(NOON - 86400, run("a", "ls"), usage=asked(1000, 9000, 50)),
            said(NOON - 300, run("b", "ls"), usage=asked(2000, 30000, 100)),
            said(NOON - 200, {"type": "text", "text": "Done."}, usage=asked(500, 32000, 20))])
        use = self.use()
        self.assertEqual([use[name][-2:] for name in ("calls", "sent", "again", "written")],
                         [[1, 2], [10000, 64500], [9000, 62000], [50, 120]])
        self.assertEqual(use["calls"][:5], [None] * 5)

    def test_a_call_stored_in_several_parts_is_counted_once_with_all_that_it_wrote(self):
        lines(self.exchange, [
            said(NOON - 300, {"type": "thinking", "thinking": "I look.", "signature": "x"}, usage=asked(2000, 30000, 4), call="one"),
            said(NOON - 299, {"type": "text", "text": "I look."}, usage=asked(2000, 30000, 4), call="one"),
            said(NOON - 298, run("a", "ls"), usage=asked(2000, 30000, 90), call="one"),
            said(NOON - 200, run("b", "ls"), usage=asked(100, 32000, 10), call="two")])
        use = self.use()
        self.assertEqual([use[name][-1] for name in ("calls", "sent", "written")], [2, 64100, 100])

    def test_what_is_sent_in_order_to_wait_is_what_the_calls_that_begin_by_sleeping_sent(self):
        lines(self.exchange, [
            said(NOON - 300, {"type": "text", "text": "I wait."}, usage=asked(1000, 29000, 5), call="one"),
            said(NOON - 299, run("a", "sleep 29; ls /tmp"), usage=asked(1000, 29000, 10), call="one"),
            said(NOON - 200, run("b", "ls /tmp; sleep 1"), usage=asked(1000, 9000, 10), call="two")])
        self.assertEqual(self.use()["waiting"][-1], 75)

    def test_what_its_thoughts_ask_is_counted_with_the_rest_and_as_their_share(self):
        mine = said(NOON - 500, run("a", "ls"), usage=asked(1000, 29000, 10))
        other = said(NOON - 400, run("b", "ls"), usage=asked(1000, 9000, 10))
        mine["cwd"], other["cwd"] = os.path.join(self.mind, "workdir"), os.path.join(self.mind, "thoughts", "workdir")
        lines(self.exchange, [mine])
        lines(os.path.join(self.mind, ".claude", "projects", "thoughts-workdir", "two.jsonl"), [other])
        use = self.use()
        self.assertEqual([use[name][-1] for name in ("calls", "sent", "thoughts")], [2, 40000, 25])

    def test_what_is_added_later_is_counted_once(self):
        lines(self.exchange, [said(NOON - 300, run("a", "ls"), usage=asked(1000, 9000, 10), call="one")])
        collector = view.Collector(self.mind)
        self.assertEqual(collector.state(NOON)["use"]["calls"][-1], 1)
        lines(self.exchange, [said(NOON - 299, run("b", "ls"), usage=asked(1000, 9000, 30), call="one"),
                              said(NOON - 100, run("c", "ls"), usage=asked(1000, 10000, 10), call="two")])
        use = collector.state(NOON)["use"]
        self.assertEqual([use[name][-1] for name in ("calls", "sent", "written")], [2, 21000, 40])


class HandedOver(unittest.TestCase):
    """What the page is given of the thoughts that the mind handed tasks to."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.mind = os.path.join(self.tmp, "mind")
        os.makedirs(self.mind)
        patch = mock.patch.object(view, "active", return_value="active")
        patch.start()
        self.addCleanup(patch.stop)
        lines(os.path.join(self.mind, "wakings"), [{"at": NOON - 9000, "what": "started", "model": "mind-model"},
                                                   {"at": NOON - 8000, "what": "woken", "model": "mind-model"}])

    def thought(self, number, started, task="Count what is here.", level="low", model=None, ended=None, how="stopped",
                living=True, did=()):
        """A thought as daniel_thoughts.py keeps it. Its program lives if `living`: it is then this very program."""
        folder = os.path.join(self.mind, "thoughts", str(number))
        os.makedirs(folder)
        daniel_memory.keep(folder, "task.json", json.dumps({"task": task, "started": started, "level": level, "model": model}))
        gone = subprocess.Popen([sys.executable, "-c", "pass"])
        gone.wait()
        daniel_memory.keep(folder, "pid", str(os.getpid() if living else gone.pid))
        if ended is not None:
            daniel_memory.keep(folder, "end.json", json.dumps({"ended": ended, "how": how, "words": "Done."}))
        lines(os.path.join(folder, "journal"), [{"at": at, "did": "run: ls [exit code 0]"} for at in did])

    def state(self, now=NOON, **env):
        with mock.patch.dict(os.environ, env):
            return view.Collector(self.mind).state(now)

    def test_without_any_thought_none_is_at_work(self):
        handed = self.state()["handed"]
        self.assertEqual((handed["working"], handed["today"], handed["live"], handed["most"]), ([], [], [], 3))

    def test_the_thoughts_at_work_are_given_with_their_model_and_their_level(self):
        self.thought(1, NOON - 4000, ended=NOON - 3900)
        self.thought(2, NOON - 300, task="Read every file\nunder /proc.", level="high", model="other-model")
        self.thought(3, NOON - 40, level="low")
        self.assertEqual(self.state()["handed"]["working"], [
            {"number": 2, "since": NOON - 300, "model": "other-model", "level": "high", "task": "Read every file under /proc."},
            {"number": 3, "since": NOON - 40, "model": "mind-model", "level": "low", "task": "Count what is here."}])

    def test_the_task_of_a_thought_is_shown_shortened(self):
        self.thought(1, NOON - 40, task="word " * 100)
        self.assertEqual(len(self.state()["handed"]["working"][0]["task"]), view.ACTION_SHOWN)

    def test_a_thought_whose_program_is_gone_is_not_at_work_even_before_its_end_is_noted(self):
        self.thought(1, NOON - 300, living=False)
        handed = self.state()["handed"]
        self.assertEqual(handed["working"], [])
        self.assertEqual(handed["today"], [[1, NOON - 300, NOON - 300, "mind-model", "low", "cut"]])

    def test_the_most_that_may_work_at_a_time_is_the_one_of_the_configuration(self):
        self.assertEqual(self.state(DANIEL_THOUGHTS="5")["handed"]["most"], 5)
        self.assertEqual(self.state(DANIEL_THOUGHTS="many")["handed"]["most"], 3)

    def test_the_thoughts_of_the_day_are_given_with_when_they_worked_and_how_they_ended(self):
        self.thought(1, NOON - 90000, ended=NOON - 89000)  # the day before
        self.thought(2, NOON - 4000, model="other-model", ended=NOON - 3900, how="limit")
        self.thought(3, NOON - 300, level="high")
        self.assertEqual(self.state()["handed"]["today"], [
            [2, NOON - 4000, NOON - 3900, "other-model", "low", "limit"], [3, NOON - 300, None, "mind-model", "high", None]])

    def test_a_thought_handed_over_under_another_model_of_the_mind_is_shown_as_that_one(self):
        lines(os.path.join(self.mind, "wakings"), [{"at": NOON - 2000, "what": "started", "model": "newer-model"}])
        self.thought(1, NOON - 4000, ended=NOON - 3900)
        self.thought(2, NOON - 1000, ended=NOON - 900)
        self.assertEqual([thought[3] for thought in self.state()["handed"]["today"]], ["mind-model", "newer-model"])

    def test_the_latest_minutes_of_the_thoughts_are_given_with_each_of_their_actions(self):
        self.thought(1, NOON - 4000, ended=NOON - 3900, did=[NOON - 3950])  # too long ago to be drawn
        self.thought(2, NOON - 900, ended=NOON - 200, how="ceased", did=[NOON - 800, NOON - 250, NOON - 220])
        self.thought(3, NOON - 100, did=[NOON - 60, NOON - 20])
        self.assertEqual(self.state()["handed"]["live"], [
            [2, NOON - 900, NOON - 200, [NOON - 250, NOON - 220]], [3, NOON - 100, None, [NOON - 60, NOON - 20]]])

    def test_the_actions_of_a_thought_are_read_as_they_come(self):
        self.thought(1, NOON - 100, did=[NOON - 60])
        collector = view.Collector(self.mind)
        self.assertEqual(collector.state(NOON)["handed"]["live"][0][3], [NOON - 60])
        lines(os.path.join(self.mind, "thoughts", "1", "journal"), [{"at": NOON - 5, "did": "run: ls [exit code 0]"}])
        self.assertEqual(collector.state(NOON)["handed"]["live"][0][3], [NOON - 60, NOON - 5])

    def test_a_folder_of_thoughts_that_cannot_be_read_stops_nothing(self):
        os.makedirs(os.path.join(self.mind, "thoughts", "1"))
        with open(os.path.join(self.mind, "thoughts", "1", "task.json"), "w") as f:
            f.write("{ cut")
        os.makedirs(os.path.join(self.mind, "thoughts", "workdir"))
        self.assertEqual(self.state()["handed"]["working"], [])


class Served(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        with open(os.path.join(self.tmp, "page.html"), "w") as f:
            f.write("<!doctype html><title>Daniel</title>")
        self.server = view.server("127.0.0.1", 0, os.path.join(self.tmp, "page.html"), self.tmp)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def ask(self, path, method="GET"):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=5)
        connection.request(method, path)
        answer = connection.getresponse()
        return answer.status, answer.getheader("Content-Type"), answer.read()

    def test_the_page_is_served(self):
        status, kind, body = self.ask("/")
        self.assertEqual((status, kind), (200, "text/html; charset=utf-8"))
        self.assertIn(b"<title>Daniel</title>", body)

    def test_the_state_is_served_as_the_collector_wrote_it(self):
        view.write(self.tmp, {"at": 5})
        status, kind, body = self.ask("/state.json")
        self.assertEqual((status, kind, json.loads(body)), (200, "application/json", {"at": 5}))

    def test_a_state_not_yet_written_is_announced_as_such(self):
        self.assertEqual(self.ask("/state.json")[0], 503)

    def test_nothing_else_is_served(self):
        with open(os.path.join(self.tmp, "secret"), "w") as f:
            f.write("x")
        for path in ("/secret", "/../secret", "/state.json/../secret", "/page.html", "/?file=secret"):
            self.assertEqual(self.ask(path)[0], 404, path)

    def test_nothing_can_be_sent_to_it(self):
        for method in ("POST", "PUT", "DELETE"):
            self.assertIn(self.ask("/", method)[0], (405, 501), method)


class ThePage(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(HERE, "..", "fixed", "daniel-view.html"), encoding="utf-8") as f:
            self.page = f.read()

    def test_the_page_fetches_nothing_from_outside_the_robot(self):
        self.assertNotRegex(self.page, r"""(?:src|href|url\()\s*=?\s*["'(]?\s*(?:https?:)?//""")

    def test_what_daniel_wrote_is_never_inserted_as_markup(self):
        for word in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
            self.assertNotIn(word, self.page)


if __name__ == "__main__":
    unittest.main()

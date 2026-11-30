#!/usr/bin/env python3
"""Tests of the level of thought that the mind sets itself. No call to Anthropic; no Docker.

Run: python3 -m unittest discover -s tests -v
"""

import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
FIXED = os.path.join(HERE, "..", "fixed")
sys.path.insert(0, FIXED)
import daniel_body  # noqa: E402
import daniel_level  # noqa: E402
import daniel_loop  # noqa: E402
import daniel_thoughts  # noqa: E402

FAKE_DOCKER = os.path.join(HERE, "fake_docker.py")
FAKE_CLAUDE = os.path.join(HERE, "fake_claude.py")
ONE_OF = "`low`, `medium`, `high`, `xhigh`, `max`"


class Level(unittest.TestCase):
    """The body's tools are called as the official tool calls them; the loop wakes a stand-in for the mind."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.home = os.path.join(self.tmp, "self")
        self.mind = os.path.join(self.tmp, "mind")
        self.where = os.path.join(self.tmp, "where")  # stands for the folder that setup makes on the robot
        os.makedirs(self.home)
        os.makedirs(self.where)
        settings = {
            "DANIEL_MODEL": "test-model-version", "DANIEL_STATE_DIR": self.mind, "DANIEL_WORKDIR": self.where,
            "DANIEL_CLAUDE": FAKE_CLAUDE, "DANIEL_DOCKER": FAKE_DOCKER, "FAKE_DOCKER_SELF": self.home,
            "FAKE_CLAUDE_REPLIES": os.path.join(self.tmp, "replies"),
            "FAKE_CLAUDE_RECORD": os.path.join(self.tmp, "record"),
        }
        patch = mock.patch.dict(os.environ, settings)
        patch.start()
        self.addCleanup(patch.stop)
        for name in ("DANIEL_THOUGHT", "DANIEL_THOUGHTS", "DANIEL_THOUGHT_MINUTES", "CLAUDE_CODE_EFFORT_LEVEL",
                     "FAKE_CLAUDE_REFUSES", "FAKE_CLAUDE_REFUSES_LEVEL"):
            os.environ.pop(name, None)
        self.addCleanup(self.stop_what_is_left)
        self.calls = 0

    def stop_what_is_left(self):
        for number in daniel_thoughts.numbers(self.mind):
            daniel_thoughts.stop(self.mind, number, signal.SIGKILL)

    def call(self, tool, **arguments):
        """One call of a tool by the mind. Return (the texts it receives, whether it was refused)."""
        self.calls += 1
        result = daniel_body.handle({"id": self.calls, "method": "tools/call",
                                     "params": {"name": tool, "arguments": arguments}})["result"]
        return [block["text"] for block in result["content"]], result["isError"]

    def mind_answers(self, *replies):
        """What the stand-in for the model answers at each waking of the mind, in order."""
        with open(os.environ["FAKE_CLAUDE_REPLIES"], "w") as f:
            for reply in replies:
                f.write(json.dumps(reply) + "\n")

    def wakings(self):
        """Each start of the official tool for the mind, in order."""
        with open(os.environ["FAKE_CLAUDE_RECORD"]) as f:
            return [json.loads(line) for line in f]

    def option(self, waking, name):
        return waking["argv"][waking["argv"].index(name) + 1]

    def journal(self):
        with open(os.path.join(self.mind, "journal")) as f:
            return [json.loads(line)["did"] for line in f]

    def wake(self, state=None):
        state = {} if state is None else state
        daniel_loop.one_waking(daniel_loop.Config(os.environ), "INSTRUCTION", state)
        return state

    # What the mind is offered

    def test_the_mind_has_a_tool_to_set_how_much_it_thinks(self):
        tools = daniel_body.handle({"id": 1, "method": "tools/list"})["result"]["tools"]
        self.assertEqual([tool["name"] for tool in tools][:6], ["run", "remember", "recall", "delegate", "cease", "effort"])
        effort = tools[5]
        self.assertIn("`low`, `medium`, `high`, `xhigh` or `max`", effort["description"])
        self.assertEqual(effort["inputSchema"]["properties"]["level"]["enum"], ["low", "medium", "high", "xhigh", "max"])
        self.assertEqual(effort["inputSchema"]["required"], ["level"])

    def test_what_the_mind_is_offered_does_not_change_with_its_level(self):
        before = daniel_body.handle({"id": 1, "method": "tools/list"})["result"]["tools"]
        self.call("effort", level="max")
        self.assertEqual(daniel_body.handle({"id": 2, "method": "tools/list"})["result"]["tools"], before)

    def test_a_thought_is_not_given_that_tool(self):
        with mock.patch.dict(os.environ, {"DANIEL_THOUGHT": "1"}):
            tools = daniel_body.handle({"id": 1, "method": "tools/list"})["result"]["tools"]
            self.assertEqual([tool["name"] for tool in tools], ["run", "recall"])
            self.assertEqual(self.call("effort", level="low"), (["invalid call to effort"], True))
        self.assertEqual(daniel_level.now(self.mind), "medium")

    # Setting it

    def test_the_mind_begins_at_medium(self):
        self.assertEqual(daniel_level.now(self.mind), "medium")

    def test_the_level_it_sets_is_kept_and_noted_in_its_journal(self):
        self.assertEqual(self.call("effort", level="low"), (["Your level of thought goes from `medium` to `low`."], False))
        self.assertEqual(daniel_level.now(self.mind), "low")
        self.assertEqual(self.call("effort", level="xhigh"), (["Your level of thought goes from `low` to `xhigh`."], False))
        self.assertEqual(daniel_level.now(self.mind), "xhigh")
        self.assertEqual(self.journal(), ["effort: low", "effort: xhigh"])

    def test_a_level_that_does_not_exist_is_refused(self):
        self.assertEqual(self.call("effort", level="huge"),
                         ([f"[not set: your level of thought is one of {ONE_OF}]"], True))
        self.assertEqual(daniel_level.now(self.mind), "medium")
        self.assertEqual(self.journal(), ["effort: huge [not set]"])
        for arguments in ({}, {"level": " "}, {"level": 3}):
            self.assertEqual(self.call("effort", **arguments), (["invalid call to effort"], True))

    def test_setting_the_level_it_already_has_changes_nothing(self):
        self.assertEqual(self.call("effort", level="medium"), (["You think at `medium` already."], False))
        self.call("effort", level="high")
        self.assertEqual(self.call("effort", level="high"), (["You think at `high` already."], False))

    def test_a_level_that_cannot_be_read_counts_as_the_first_one(self):
        os.makedirs(self.mind)
        for content in ("not json", '{"level": "huge"}', "[]"):
            with open(os.path.join(self.mind, "level.json"), "w") as f:
                f.write(content)
            self.assertEqual(daniel_level.now(self.mind), "medium")
            self.assertIsNone(daniel_level.told(self.mind))

    # What the official tool is asked

    def test_the_official_tool_is_told_the_level_of_the_mind(self):
        self.mind_answers("hello", "again")
        self.wake()
        self.assertEqual(self.option(self.wakings()[0], "--effort"), "medium")
        self.call("effort", level="high")
        self.wake()
        self.assertEqual(self.option(self.wakings()[1], "--effort"), "high")

    def test_the_tool_for_it_needs_no_approval(self):
        self.mind_answers("hello")
        self.wake()
        self.assertEqual(self.option(self.wakings()[0], "--allowedTools"),
                         "mcp__body__run,mcp__body__remember,mcp__body__recall,mcp__body__delegate,mcp__body__cease,"
                         "mcp__body__effort,mcp__body__models")

    def test_a_level_left_in_the_settings_of_the_loop_does_not_override_that_of_the_mind(self):
        self.mind_answers("hello")
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_EFFORT_LEVEL": "max"}):
            self.wake()
        self.assertIsNone(self.wakings()[0]["settings"]["CLAUDE_CODE_EFFORT_LEVEL"])

    def test_the_loop_has_the_mind_stopped_there_only_when_its_level_has_changed(self):
        def asked(running):
            done = subprocess.run([sys.executable, os.path.join(FIXED, "daniel_level.py"), self.mind, running],
                                  input=json.dumps({"tool_name": "mcp__body__effort"}), capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)
            return json.loads(done.stdout) if done.stdout.strip() else None
        self.assertIsNone(asked("medium"))
        self.assertFalse(daniel_level.paused(self.mind))
        self.call("effort", level="low")
        self.assertEqual(asked("medium"), {"continue": False, "stopReason": "the loop sets your level of thought"})
        self.assertTrue(daniel_level.paused(self.mind))
        self.assertFalse(daniel_level.paused(self.mind))  # asked once
        self.assertIsNone(asked("low"))

    # Within a waking

    def test_the_mind_goes_on_at_once_at_the_level_it_has_just_set(self):
        self.mind_answers({"calls": [{"name": "run", "arguments": {"command": "echo before"}},
                                     {"name": "effort", "arguments": {"level": "low"}},
                                     {"name": "run", "arguments": {"command": "echo after"}}],
                           "final": "I answered sooner."}, "second waking")
        state = self.wake()
        first, second = self.wakings()
        self.assertEqual(self.option(first, "--effort"), "medium")
        self.assertNotIn("--resume", first["argv"])
        self.assertEqual([result["content"][0]["text"] for result in first["results"]],
                         ["before\n\n[exit code 0]", "Your level of thought goes from `medium` to `low`."])
        self.assertEqual(self.option(second, "--effort"), "low")
        self.assertEqual(self.option(second, "--resume"), first["exchange"])  # the same exchange: nothing of it is lost
        self.assertEqual(second["stdin"], "You go on, at `low`.")
        self.assertEqual([result["content"][0]["text"] for result in second["results"]], ["after\n\n[exit code 0]"])
        for name in ("--model", "--system-prompt", "--mcp-config", "--allowedTools", "--tools", "--autocompact"):
            self.assertEqual(self.option(second, name), self.option(first, name))
        self.assertEqual(state["last_words"], "I answered sooner.")
        with open(os.path.join(self.mind, "wakings")) as f:
            self.assertEqual([json.loads(line)["what"] for line in f], ["woken", "stopped"])  # one waking
        self.wake(state)
        self.assertEqual(state["last_words"], "second waking")
        self.assertEqual(self.option(self.wakings()[2], "--effort"), "low")

    def test_the_mind_can_change_its_level_more_than_once_in_a_waking(self):
        self.mind_answers({"calls": [{"name": "effort", "arguments": {"level": "low"}},
                                     {"name": "effort", "arguments": {"level": "low"}},
                                     {"name": "effort", "arguments": {"level": "max"}},
                                     {"name": "run", "arguments": {"command": "echo there"}}], "final": "done"})
        state = self.wake()
        self.assertEqual([(self.option(waking, "--effort"), waking["stdin"], len(waking["results"]))
                          for waking in self.wakings()],
                         [("medium", "Begin.", 1), ("low", "You go on, at `low`.", 2), ("max", "You go on, at `max`.", 1)])
        self.assertEqual(state["last_words"], "done")

    def test_the_time_limit_of_a_waking_covers_all_of_it(self):
        self.mind_answers({"calls": [{"name": "effort", "arguments": {"level": "low"}}], "final": "HANG"})
        start = time.time()
        with mock.patch.object(daniel_loop, "SESSION_TIME_LIMIT", 3):
            state = self.wake()
        self.assertLess(time.time() - start, 8)
        self.assertTrue(state["last_words"].startswith("[none: your last waking was cut"), state["last_words"])

    def test_a_level_at_which_the_mind_cannot_be_reached_is_given_up(self):
        self.mind_answers({"calls": [{"name": "effort", "arguments": {"level": "max"}}], "final": "never said"},
                          "second waking", "third waking")
        state = {}
        with mock.patch.dict(os.environ, {"FAKE_CLAUDE_REFUSES_LEVEL": "max"}):
            with self.assertRaises(RuntimeError):
                self.wake(state)
            self.assertEqual(daniel_level.now(self.mind), "medium")
            self.wake(state)
        self.assertEqual(state["last_words"], "second waking")
        again = self.wakings()[-1]
        self.assertEqual(self.option(again, "--effort"), "medium")
        self.assertNotIn("--resume", again["argv"])
        self.assertIn("Your level of thought: `medium`. You could not be reached at `max`: the loop went back.",
                      again["stdin"])
        self.wake(state)  # told once
        self.assertTrue(self.wakings()[-1]["stdin"].endswith("Your level of thought: `medium`"), self.wakings()[-1]["stdin"])

    # From one waking to the next

    def test_a_mind_that_never_set_its_level_is_told_nothing_of_it_when_it_wakes(self):
        self.mind_answers("hello")
        self.wake()
        self.assertEqual(self.wakings()[0]["stdin"], "Begin.")

    def test_the_level_stays_from_one_waking_to_the_next_and_the_mind_is_told(self):
        self.call("effort", level="high")
        self.mind_answers("hello")
        with open(os.path.join(self.home, "feel"), "w") as f:
            f.write("#!/bin/sh\necho warm\n")
        os.chmod(os.path.join(self.home, "feel"), 0o755)
        self.wake()
        waking = self.wakings()[0]
        self.assertEqual(self.option(waking, "--effort"), "high")
        self.assertTrue(waking["stdin"].endswith("Your level of thought: `high`\n\nYou feel:\nwarm"), waking["stdin"])

    # Its thoughts

    def thoughts_answer(self, *replies):
        with open(os.environ["FAKE_CLAUDE_REPLIES"] + ".thoughts", "w") as f:
            for reply in replies:
                f.write(json.dumps(reply) + "\n")

    def thought_calls(self):
        with open(os.environ["FAKE_CLAUDE_RECORD"] + ".thoughts") as f:
            return sorted((json.loads(line) for line in f), key=lambda call: call["stdin"])

    def until_ended(self, *numbers):
        end = time.time() + 20
        while not all(os.path.exists(daniel_thoughts.place(self.mind, number, "end.json")) for number in numbers):
            self.assertLess(time.time(), end, "not ended in time")
            time.sleep(0.05)

    def test_a_thought_thinks_as_the_mind_does_unless_it_is_given_a_level_of_its_own(self):
        self.thoughts_answer({"calls": [], "final": "one"}, {"calls": [], "final": "two"})
        self.call("effort", level="low")
        self.assertEqual(self.call("delegate", task="a first task"), (["Thought 1 is at work."], False))
        self.assertEqual(self.call("delegate", task="a second task", effort="xhigh"), (["Thought 2 is at work."], False))
        self.until_ended(1, 2)
        first, second = self.thought_calls()
        self.assertEqual((first["stdin"], self.option(first, "--effort")), ("a first task", "low"))
        self.assertEqual((second["stdin"], self.option(second, "--effort")), ("a second task", "xhigh"))
        self.assertNotIn("--settings", first["argv"])  # the loop stops only the mind when its level changes
        self.assertEqual(self.journal()[-1], "delegate: a second task [thought 2]")

    def test_the_level_of_a_thought_is_that_of_the_mind_when_the_task_was_handed_over(self):
        self.thoughts_answer({"calls": [{"name": "run", "arguments": {"command": "sleep 1"}}], "final": "one"})
        self.call("delegate", task="a task")
        self.call("effort", level="max")
        self.until_ended(1)
        self.assertEqual(self.option(self.thought_calls()[0], "--effort"), "medium")

    def test_a_thought_is_not_handed_a_level_that_does_not_exist(self):
        for level in ("huge", "", 3):
            self.assertEqual(self.call("delegate", task="a task", effort=level),
                             ([f"[not handed over: its level of thought is one of {ONE_OF}]"], True))
        self.assertEqual(daniel_thoughts.numbers(self.mind), [])
        self.assertEqual(self.journal()[0], "delegate: a task [not handed over]")

    def test_the_mind_is_told_how_to_give_a_thought_its_level(self):
        tools = daniel_body.handle({"id": 1, "method": "tools/list"})["result"]["tools"]
        delegate = tools[3]
        self.assertIn("With `effort` you set how much it thinks; without it, it thinks as you do.", delegate["description"])
        self.assertEqual(delegate["inputSchema"]["properties"]["effort"]["enum"], ["low", "medium", "high", "xhigh", "max"])
        self.assertEqual(delegate["inputSchema"]["required"], ["task"])


if __name__ == "__main__":
    unittest.main()

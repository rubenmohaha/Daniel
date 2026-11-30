#!/usr/bin/env python3
"""Tests of the thoughts that the mind hands tasks to. No call to Anthropic; no Docker.

Run: python3 -m unittest discover -s tests -v
"""

import json
import os
import signal
import sys
import tempfile
import time
import unittest
import uuid
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "fixed"))
import daniel_body  # noqa: E402
import daniel_loop  # noqa: E402
import daniel_memory  # noqa: E402
import daniel_thoughts  # noqa: E402

FAKE_DOCKER = os.path.join(HERE, "fake_docker.py")
FAKE_CLAUDE = os.path.join(HERE, "fake_claude.py")


def text_of(content):
    return "\n".join(block["text"] for block in content if block["type"] == "text")


class Thoughts(unittest.TestCase):
    """The body's tools are called as the official tool calls them; a thought is a program of its own."""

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
        for name in ("DANIEL_THOUGHT", "DANIEL_THOUGHTS", "DANIEL_THOUGHT_MINUTES", "FAKE_CLAUDE_MODELS",
                     "FAKE_CLAUDE_REFUSES_MODEL"):
            os.environ.pop(name, None)
        self.addCleanup(self.stop_what_is_left)
        self.calls = 0

    def stop_what_is_left(self):
        for number in daniel_thoughts.numbers(self.mind):
            daniel_thoughts.stop(self.mind, number, signal.SIGKILL)

    def thoughts_answer(self, *replies):
        """What the stand-in for the model answers to each thought, in the order of their numbers."""
        with open(os.environ["FAKE_CLAUDE_REPLIES"] + ".thoughts", "w") as f:
            for reply in replies:
                f.write(json.dumps(reply) + "\n")

    def thought_calls(self):
        with open(os.environ["FAKE_CLAUDE_RECORD"] + ".thoughts") as f:
            return [json.loads(line) for line in f]

    def call(self, tool, **arguments):
        """One call of a tool by the mind. Return the texts it receives, one for each part."""
        self.calls += 1
        result = daniel_body.handle({"id": self.calls, "method": "tools/call",
                                     "params": {"name": tool, "arguments": arguments}})["result"]
        return [block["text"] for block in result["content"]]

    def until(self, reached, limit=20):
        end = time.time() + limit
        while not reached():
            self.assertLess(time.time(), end, "not reached in time")
            time.sleep(0.05)

    def ended(self, number):
        return lambda: os.path.exists(daniel_thoughts.place(self.mind, number, "end.json"))

    def test_the_mind_has_two_more_tools_to_hand_a_task_over_and_to_take_it_back(self):
        tools = daniel_body.handle({"id": 1, "method": "tools/list"})["result"]["tools"]
        self.assertEqual([tool["name"] for tool in tools][:5], ["run", "remember", "recall", "delegate", "cease"])
        said = {tool["name"]: tool["description"] for tool in tools}
        self.assertIn("At most 3 at a time; each is stopped after 60 minutes.", said["delegate"])

    def test_how_many_thoughts_and_how_long_are_settings_that_the_mind_is_told(self):
        with mock.patch.dict(os.environ, {"DANIEL_THOUGHTS": "5", "DANIEL_THOUGHT_MINUTES": "20"}):
            tools = daniel_body.handle({"id": 1, "method": "tools/list"})["result"]["tools"]
        self.assertIn("At most 5 at a time; each is stopped after 20 minutes.", tools[3]["description"])

    def test_a_thought_carries_out_its_task_while_the_mind_goes_on(self):
        self.thoughts_answer({"calls": [{"name": "run", "arguments": {"command": "sleep 1; echo yes > /self/found"}}],
                              "final": "I looked: /self/found holds yes."})
        start = time.time()
        self.assertEqual(self.call("delegate", task="Look whether it is there."), ["Thought 1 is at work."])
        self.assertEqual(self.call("run", command="echo meanwhile"), ["meanwhile\n\n[exit code 0]"])
        self.assertLess(time.time() - start, 1, "the mind waited for its thought")
        self.until(self.ended(1))
        with open(os.path.join(self.home, "found")) as f:
            self.assertEqual(f.read(), "yes\n")
        self.assertEqual(self.call("run", command="echo next"), [
            "next\n\n[exit code 0]",
            "Your thoughts:\nThought 1 has stopped. Its last words:\nI looked: /self/found holds yes."])
        self.assertEqual(self.call("run", command="echo after"), ["after\n\n[exit code 0]"])  # told once

    def test_a_thought_is_the_same_model_given_its_task_and_an_instruction_of_its_own(self):
        self.thoughts_answer({"calls": [], "final": "done"})
        self.call("delegate", task="Count the files of /self.")
        self.until(self.ended(1))
        thought = self.thought_calls()[0]
        argv = thought["argv"]
        self.assertEqual(thought["stdin"], "Count the files of /self.")
        self.assertEqual(argv[argv.index("--model") + 1], "test-model-version")
        self.assertEqual(argv[argv.index("--tools") + 1], "")
        self.assertEqual(argv[argv.index("--allowedTools") + 1], "mcp__body__run,mcp__body__recall")
        self.assertEqual(thought["tools"], ["run", "recall"])
        instruction = argv[argv.index("--system-prompt") + 1]
        self.assertTrue(instruction.startswith("You are a thought of Daniel"), instruction[:80])
        self.assertIn("You are stopped after 60 minutes", instruction)

    def test_a_thought_is_woken_where_the_mind_is_and_its_exchange_bears_its_number(self):
        self.thoughts_answer({"calls": [], "final": "done"}, {"calls": [], "final": "done"})
        self.call("delegate", task="Count the files of /self.")
        self.until(self.ended(1))
        self.call("delegate", task="Count them again.")
        self.until(self.ended(2))
        first, second = self.thought_calls()
        self.assertEqual(os.path.realpath(first["cwd"]), os.path.realpath(self.where))
        sessions = [call["argv"][call["argv"].index("--session-id") + 1] for call in (first, second)]
        self.assertEqual([str(uuid.UUID(session)) for session in sessions], sessions)  # ids that the official tool takes
        self.assertEqual([session[-12:] for session in sessions], ["da71e1000001", "da71e1000002"])
        self.assertNotEqual(sessions[0][:23], sessions[1][:23])
        self.assertTrue(all(daniel_thoughts.is_session(session) for session in sessions))

    def test_the_exchange_of_the_mind_is_not_taken_for_that_of_a_thought(self):
        for ident in (str(uuid.uuid4()), "", None, 12, "da71e1000001", str(uuid.uuid4())[:24] + "da71e10000zz"):
            self.assertFalse(daniel_thoughts.is_session(ident), ident)

    def test_a_thought_acts_and_looks_in_the_memories_but_keeps_nothing_and_hands_nothing_over(self):
        daniel_memory.remember(self.mind, "left wheel", "slower than the right one", now=time.time() - 3600)
        before = daniel_memory.load(self.mind)
        with mock.patch.dict(os.environ, {"DANIEL_THOUGHT": "4"}):
            tools = daniel_body.handle({"id": 1, "method": "tools/list"})["result"]["tools"]
            self.assertEqual([tool["name"] for tool in tools], ["run", "recall"])
            self.assertEqual(self.call("run", command="echo wheel"), ["wheel\n\n[exit code 0]"])
            self.assertEqual(self.call("recall", about="wheel"), ["[left wheel]\nslower than the right one"])
            for name, arguments in [("remember", {"name": "x", "text": "y"}), ("delegate", {"task": "more"}),
                                    ("cease", {"thought": 1})]:
                self.assertEqual(self.call(name, **arguments), [f"invalid call to {name}"])
        self.assertEqual(daniel_memory.load(self.mind), before)  # neither kept nor made stronger
        self.assertIsNone(daniel_memory.latest(self.mind, 4000))  # its actions are not those of the mind
        self.assertEqual(daniel_memory.latest(daniel_thoughts.place(self.mind, 4), 4000),
                         "run: echo wheel [exit code 0]\nrecall: wheel")
        self.assertEqual(daniel_thoughts.numbers(self.mind), [])

    def test_what_the_mind_hands_over_and_takes_back_is_noted_among_its_actions(self):
        self.thoughts_answer("HANG")
        self.call("delegate", task="Map the folders.\nThen say which is the largest.")
        self.call("cease", thought=1)
        self.assertEqual(daniel_memory.latest(self.mind, 4000),
                         "delegate: Map the folders. ... [thought 1]\ncease: thought 1")

    def test_no_more_thoughts_than_allowed_work_at_the_same_time(self):
        self.thoughts_answer("HANG", "HANG", "HANG")
        with mock.patch.dict(os.environ, {"DANIEL_THOUGHTS": "2"}):
            self.assertEqual(self.call("delegate", task="one"), ["Thought 1 is at work."])
            self.assertEqual(self.call("delegate", task="two"), ["Thought 2 is at work."])
            self.assertEqual(self.call("delegate", task="three"),
                             ["[not handed over: no more than 2 of your thoughts work at a time]"])
            self.assertEqual(self.call("cease", thought=1), ["Thought 1 is stopped."])
            self.assertEqual(self.call("delegate", task="three"), ["Thought 3 is at work."])

    def test_a_thought_that_the_mind_ceases_stops_and_is_not_told_again(self):
        self.thoughts_answer("HANG")
        self.call("delegate", task="one")
        self.until(lambda: os.path.exists(os.environ["FAKE_CLAUDE_RECORD"] + ".thoughts"))
        self.assertEqual(self.call("cease", thought=1), ["Thought 1 is stopped."])
        self.assertFalse(daniel_thoughts.at_work(self.mind, 1))
        self.assertEqual(daniel_thoughts.read(self.mind, 1, "end.json")["how"], "ceased")
        self.assertEqual(self.call("run", command="echo next"), ["next\n\n[exit code 0]"])
        self.assertEqual(self.call("cease", thought=1), ["[thought 1 is not at work]"])
        self.assertEqual(self.call("cease", thought=7), ["[thought 7 is not at work]"])

    def test_invalid_calls_are_refused_without_starting_anything(self):
        for name, arguments in [("delegate", {}), ("delegate", {"task": " "}), ("cease", {}),
                                ("cease", {"thought": "1"}), ("cease", {"thought": True})]:
            self.assertEqual(self.call(name, **arguments), [f"invalid call to {name}"])
        self.assertEqual(daniel_thoughts.numbers(self.mind), [])

    def test_a_thought_is_stopped_at_its_time_limit_and_the_mind_is_told(self):
        self.thoughts_answer("HANG")
        with mock.patch.dict(os.environ, {"DANIEL_THOUGHT_MINUTES": "0.02"}):
            self.call("delegate", task="one")
            self.until(self.ended(1))
        self.assertEqual(self.call("recall", about="nothing"), [
            "[nothing comes back]", "Your thoughts:\nThought 1 was stopped after 0.02 minutes, before it had finished."])

    def test_a_thought_that_cannot_reach_the_model_is_told_to_the_mind(self):
        self.thoughts_answer("FAIL")
        self.call("delegate", task="one")
        self.until(self.ended(1))
        self.assertEqual(self.call("run", command="true")[-1], "Your thoughts:\nThought 1 could not be carried out: "
                         "its model could not be reached: usage limit reached")

    def test_a_thought_whose_program_has_vanished_is_told_as_cut(self):
        self.thoughts_answer("HANG")
        self.call("delegate", task="one")
        daniel_thoughts.stop(self.mind, 1, signal.SIGKILL)
        self.until(lambda: not daniel_thoughts.at_work(self.mind, 1))
        self.assertEqual(self.call("run", command="true")[-1],
                         "Your thoughts:\nThought 1 was cut before it had finished.")

    def test_a_thought_stopped_with_the_loop_is_told_as_cut(self):
        self.thoughts_answer("HANG")
        self.call("delegate", task="one")
        self.until(lambda: os.path.exists(os.environ["FAKE_CLAUDE_RECORD"] + ".thoughts"))
        daniel_thoughts.stop(self.mind, 1, signal.SIGTERM)  # as Linux stops every program of the loop with it
        self.until(self.ended(1))
        self.assertEqual(daniel_thoughts.read(self.mind, 1, "end.json")["how"], "cut")

    def test_very_long_last_words_are_cut_and_the_mind_is_told(self):
        self.thoughts_answer("W" * (daniel_thoughts.WORDS_LIMIT + 500))
        self.call("delegate", task="one")
        self.until(self.ended(1))
        told = self.call("run", command="true")[-1]
        self.assertEqual(told.count("W"), daniel_thoughts.WORDS_LIMIT)
        self.assertIn(f"only the first {daniel_thoughts.WORDS_LIMIT} characters", told)

    def test_only_the_latest_thoughts_are_kept_once_the_mind_has_been_told(self):
        self.thoughts_answer("done")
        with mock.patch.object(daniel_thoughts, "KEPT", 2):
            for number in range(1, 5):
                self.call("delegate", task="one")
                self.until(self.ended(number))
                self.call("run", command="true")  # the mind is told
        self.assertEqual(daniel_thoughts.numbers(self.mind), [2, 3, 4])  # the two kept, and the one just told

    def config(self):
        return daniel_loop.Config(os.environ)

    def received(self):
        with open(os.environ["FAKE_CLAUDE_RECORD"]) as f:
            return [json.loads(line)["stdin"] for line in f]

    def mind_answers(self, *replies):
        with open(os.environ["FAKE_CLAUDE_REPLIES"], "w") as f:
            for reply in replies:
                f.write(json.dumps(reply) + "\n")

    def test_when_it_wakes_the_mind_is_told_of_its_thoughts_before_what_it_feels(self):
        with open(os.path.join(self.home, "feel"), "w") as f:
            f.write("#!/bin/sh\necho 'reserve: 12 of 100'\n")
        os.chmod(os.path.join(self.home, "feel"), 0o755)
        self.thoughts_answer("HANG", "The largest is /usr.")
        daniel_thoughts.hand_over(self.mind, "Watch the door.\nSay who comes.", 3)
        daniel_thoughts.hand_over(self.mind, "Map the folders.", 3)
        self.until(self.ended(2))
        self.mind_answers("ok", "ok")
        daniel_loop.one_waking(self.config(), "I", {})
        daniel_loop.one_waking(self.config(), "I", {"last_words": "ok"})
        self.assertEqual(self.received(), [
            "Your thoughts:\nThought 2 has stopped. Its last words:\nThe largest is /usr.\n\n"
            "Thought 1 is at work, 0 min so far: Watch the door. Say who comes.\n\n"
            "You feel:\nreserve: 12 of 100",
            "Your last words:\nok\n\n"
            "Your thoughts:\nThought 1 is at work, 0 min so far: Watch the door. Say who comes.\n\n"
            "You feel:\nreserve: 12 of 100"])

    def test_what_a_thought_found_is_kept_until_the_mind_has_received_it(self):
        self.thoughts_answer("The largest is /usr.")
        daniel_thoughts.hand_over(self.mind, "Map the folders.", 3)
        self.until(self.ended(1))
        self.mind_answers("FAIL", "ok")
        with self.assertRaises(RuntimeError):
            daniel_loop.one_waking(self.config(), "I", {})
        daniel_loop.one_waking(self.config(), "I", {})
        self.assertEqual(self.received()[1], "Your thoughts:\nThought 1 has stopped. Its last words:\nThe largest is /usr.")

    def test_the_tools_of_the_mind_are_given_what_starts_a_thought(self):
        self.mind_answers("ok")
        with mock.patch.dict(os.environ, {"DANIEL_THOUGHTS": "5", "DANIEL_THOUGHT_MINUTES": "20"}):
            daniel_loop.one_waking(self.config(), "I", {})
        with open(os.environ["FAKE_CLAUDE_RECORD"]) as f:
            argv = json.loads(f.readline())["argv"]
        self.assertEqual(argv[argv.index("--allowedTools") + 1], daniel_loop.BODY_TOOLS)
        given = json.loads(argv[argv.index("--mcp-config") + 1])["mcpServers"]["body"]["env"]
        self.assertEqual({name: given[name] for name in ("DANIEL_MODEL", "DANIEL_CLAUDE", "DANIEL_THOUGHTS",
                                                           "DANIEL_THOUGHT_MINUTES")},
                         {"DANIEL_MODEL": "test-model-version", "DANIEL_CLAUDE": FAKE_CLAUDE,
                          "DANIEL_THOUGHTS": "5", "DANIEL_THOUGHT_MINUTES": "20"})
        self.assertNotIn("DANIEL_MODELS", given)  # the list is the official tool's, not a setting
        self.assertNotIn("DANIEL_THOUGHT", given)

    # The model of a thought: the mind's own, or another among those that the official tool offers at that moment

    def models_offered(self, *models):
        os.environ["FAKE_CLAUDE_MODELS"] = models[0] if models == ("FAIL",) else json.dumps(list(models))
        self.addCleanup(os.environ.pop, "FAKE_CLAUDE_MODELS", None)

    def listings(self):
        with open(os.environ["FAKE_CLAUDE_RECORD"] + ".listings") as f:
            return [json.loads(line) for line in f]

    def tool(self, name):
        tools = daniel_body.handle({"id": 1, "method": "tools/list"})["result"]["tools"]
        return next(tool for tool in tools if tool["name"] == name)

    def test_the_mind_is_told_how_to_choose_the_model_of_a_thought(self):
        delegate = self.tool("delegate")
        self.assertIn("With `model` you choose its model, among those that `models` lists; without it, it is yours.",
                      delegate["description"])
        self.assertEqual(delegate["inputSchema"]["properties"]["model"], {"type": "string"})
        self.assertEqual(delegate["inputSchema"]["required"], ["task"])
        self.assertEqual(self.tool("models")["inputSchema"], {"type": "object", "properties": {}})

    def test_the_mind_sees_every_model_that_the_official_tool_offers_at_that_moment(self):
        self.models_offered({"value": "default", "resolvedModel": "large-model", "displayName": "Default (recommended)"},
                            {"value": "large", "resolvedModel": "large-model", "description": "For complex work"},
                            {"value": "test-model-version", "resolvedModel": "test-model-version"},
                            {"value": "small-model"})
        self.assertEqual(self.call("models"), ["The models that a thought of yours can be, as of now:\n"
                                               "large-model\ntest-model-version (yours)\nsmall-model"])
        with open(os.path.join(self.mind, "journal")) as f:
            self.assertEqual(json.loads(f.readline())["did"], "models")

    def test_the_list_is_asked_without_waking_a_mind_or_storing_an_exchange(self):
        self.call("models")
        self.assertFalse(os.path.exists(os.environ["FAKE_CLAUDE_RECORD"]))  # no waking, of the mind or of a thought
        argv = self.listings()[0]["argv"]
        self.assertNotIn("--model", argv)
        self.assertIn("--no-session-persistence", argv)
        self.assertEqual(argv[argv.index("--tools") + 1], "")
        self.assertIn("--strict-mcp-config", argv)

    def test_a_model_that_appears_later_is_listed_and_can_be_given_to_a_thought(self):
        self.thoughts_answer({"calls": [], "final": "one"})
        self.models_offered({"value": "test-model-version"})
        self.assertNotIn("new-model", self.call("models")[0])
        self.models_offered({"value": "test-model-version"}, {"value": "new-model"})
        self.assertTrue(self.call("models")[0].endswith("test-model-version (yours)\nnew-model"))
        self.assertEqual(self.call("delegate", task="a task", model="new-model"), ["Thought 1 is at work."])
        self.until(self.ended(1))
        argv = self.thought_calls()[0]["argv"]
        self.assertEqual(argv[argv.index("--model") + 1], "new-model")
        instruction = argv[argv.index("--system-prompt") + 1]
        self.assertTrue(instruction.startswith("You are a thought of Daniel"), instruction[:80])

    def test_handing_a_task_over_does_not_wait_for_the_list(self):
        self.thoughts_answer({"calls": [], "final": "one"})
        self.models_offered("FAIL")
        self.assertEqual(self.call("delegate", task="a task", model="any-model"), ["Thought 1 is at work."])
        self.until(self.ended(1))
        self.assertFalse(os.path.exists(os.environ["FAKE_CLAUDE_RECORD"] + ".listings"))

    def test_a_list_that_cannot_be_had_is_reported_to_the_mind(self):
        self.models_offered("FAIL")
        result = daniel_body.handle({"id": 1, "method": "tools/call", "params": {"name": "models", "arguments": {}}})["result"]
        self.assertTrue(result["isError"])
        self.assertTrue(result["content"][0]["text"].startswith("[the models could not be listed: "), result["content"])
        self.assertIn("not at hand", result["content"][0]["text"])
        self.models_offered({"no": "name"})
        self.assertEqual(self.call("models"), ["[the models could not be listed: the answer names none]"])

    def test_a_thought_whose_model_cannot_be_reached_is_reported_with_the_reason(self):
        self.thoughts_answer({"calls": [], "final": "never said"})
        with mock.patch.dict(os.environ, {"FAKE_CLAUDE_REFUSES_MODEL": "gone-model"}):
            self.assertEqual(self.call("delegate", task="a task", model="gone-model"), ["Thought 1 is at work."])
            self.until(self.ended(1))
        self.assertEqual(self.call("run", command="true")[-1], "Your thoughts:\nThought 1 could not be carried out: "
                         "its model could not be reached: There's an issue with the selected model (gone-model).")

    def test_a_thought_without_a_model_of_its_own_is_the_model_of_the_mind(self):
        self.thoughts_answer({"calls": [], "final": "one"})
        self.call("delegate", task="a task")
        self.until(self.ended(1))
        argv = self.thought_calls()[0]["argv"]
        self.assertEqual(argv[argv.index("--model") + 1], "test-model-version")

    def test_a_model_is_given_by_its_name(self):
        for model in ("", " ", 3, ["small-model"]):
            self.assertEqual(self.call("delegate", task="a task", model=model),
                             ["[not handed over: `model` is the name of a model, as `models` lists them]"])
        self.assertEqual(daniel_thoughts.numbers(self.mind), [])
        with open(os.path.join(self.mind, "journal")) as f:
            self.assertEqual(json.loads(f.readline())["did"], "delegate: a task [not handed over]")

    def test_a_thought_cannot_list_the_models(self):
        with mock.patch.dict(os.environ, {"DANIEL_THOUGHT": "2"}):
            self.assertEqual(self.call("models"), ["invalid call to models"])

    def test_the_instruction_of_the_mind_names_the_two_tools(self):
        with open(os.path.join(HERE, "..", "fixed", "starting-instruction.md")) as f:
            instruction = f.read()
        self.assertIn("`delegate`", instruction)
        self.assertIn("`cease`", instruction)


if __name__ == "__main__":
    unittest.main()

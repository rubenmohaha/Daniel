"""Tests of Daniel's memories: what comes back to the mind, and how strongly."""
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "fixed"))
import daniel_memory as memories  # noqa: E402

HOUR, DAY = 3600, 86400
NOW = 1_800_000_000.0


def uses(mind, name):
    memory = memories.load(mind)[name]
    return len(memory["uses"]) + memory.get("earlier", 0)


class Strength(unittest.TestCase):
    """A memory grows stronger each time it is used, and fades with time."""

    def test_what_was_used_lately_comes_back_before_what_was_used_long_ago(self):
        mind = tempfile.mkdtemp()
        memories.remember(mind, "old", "learnt long ago", now=NOW - 30 * DAY)
        memories.remember(mind, "recent", "learnt today", now=NOW - HOUR)
        text = memories.waking(mind, 10000, now=NOW)
        self.assertLess(text.index("[recent]"), text.index("[old]"))

    def test_what_is_used_often_comes_back_before_what_was_used_once(self):
        mind = tempfile.mkdtemp()
        memories.remember(mind, "often", "what I do every day", now=NOW - 20 * DAY)
        for day in range(19, 2, -1):
            memories.recall(mind, "every day", now=NOW - day * DAY)
        memories.remember(mind, "once", "what I did a single time", now=NOW - 2 * DAY)
        text = memories.waking(mind, 10000, now=NOW)  # "once" was used last, and yet:
        self.assertLess(text.index("[often]"), text.index("[once]"))

    def test_what_was_just_used_comes_back_before_an_old_habit(self):
        mind = tempfile.mkdtemp()
        memories.remember(mind, "habit", "what I did every day last month", now=NOW - 40 * DAY)
        for day in range(39, 30, -1):
            memories.recall(mind, "last month", now=NOW - day * DAY)
        memories.remember(mind, "fresh", "what I have just found", now=NOW - 60)
        text = memories.waking(mind, 10000, now=NOW)
        self.assertLess(text.index("[fresh]"), text.index("[habit]"))

    def test_uses_older_than_those_kept_still_count(self):
        mind = tempfile.mkdtemp()
        for n in range(memories.USES_KEPT + 50, 0, -1):
            memories.remember(mind, "worn", "used a great many times", now=NOW - n * HOUR)
        for n in range(memories.USES_KEPT, 0, -1):
            memories.remember(mind, "less worn", "used many times", now=NOW - n * HOUR)
        store = memories.load(mind)
        self.assertEqual(len(store["worn"]["uses"]), memories.USES_KEPT)
        self.assertEqual(store["worn"]["earlier"], 50)
        self.assertGreater(memories.strength(store["worn"], NOW),
                           memories.strength(store["less worn"], NOW))


class Remembering(unittest.TestCase):
    def test_a_memory_is_found_again_by_its_words(self):
        mind = tempfile.mkdtemp()
        said, refused = memories.remember(mind, "left side", "My left side is slower.", now=NOW)
        self.assertFalse(refused)
        memories.remember(mind, "noise", "A hum comes back every evening.", now=NOW)
        found = memories.recall(mind, "slower side", now=NOW)
        self.assertIn("[left side]\nMy left side is slower.", found)
        self.assertNotIn("hum", found)

    def test_the_same_name_replaces_the_memory(self):
        mind = tempfile.mkdtemp()
        memories.remember(mind, "left  side", "My left side is slower.", now=NOW)
        said, refused = memories.remember(mind, "left side", "My left side is as fast as the right.", now=NOW)
        self.assertFalse(refused)
        self.assertIn("in place", said)
        self.assertEqual(list(memories.load(mind)), ["left side"])
        self.assertNotIn("slower", memories.waking(mind, 10000, now=NOW))

    def test_a_memory_too_long_is_refused_and_the_limit_is_told(self):
        mind = tempfile.mkdtemp()
        said, refused = memories.remember(mind, "everything", "x" * (memories.TEXT_LIMIT + 1), now=NOW)
        self.assertTrue(refused)
        self.assertIn(f"at most {memories.TEXT_LIMIT} characters", said)
        self.assertEqual(memories.load(mind), {})

    def test_a_name_too_long_is_refused_and_the_limit_is_told(self):
        mind = tempfile.mkdtemp()
        said, refused = memories.remember(mind, "n" * (memories.NAME_LIMIT + 1), "text", now=NOW)
        self.assertTrue(refused)
        self.assertIn(f"at most {memories.NAME_LIMIT} characters", said)

    def test_nothing_comes_back_when_no_memory_holds_the_words(self):
        mind = tempfile.mkdtemp()
        memories.remember(mind, "left side", "My left side is slower.", now=NOW)
        self.assertEqual(memories.recall(mind, "weather", now=NOW), "[nothing comes back]")

    def test_one_recall_gives_a_few_memories_whole_and_names_the_others(self):
        mind = tempfile.mkdtemp()
        for n in range(memories.FOUND + 2):
            memories.remember(mind, f"wheel {n}", f"About the wheel number {n}.", now=NOW - n * HOUR)
        found = memories.recall(mind, "wheel", now=NOW)
        self.assertEqual(found.count("About the wheel"), memories.FOUND)
        self.assertIn(f"By name only: wheel {memories.FOUND}; wheel {memories.FOUND + 1}", found)

    def test_recalling_a_memory_makes_it_stronger(self):
        mind = tempfile.mkdtemp()
        memories.remember(mind, "sought", "what I keep looking for", now=NOW - 10 * DAY)
        memories.remember(mind, "left alone", "what I never look for", now=NOW - 9 * DAY)
        memories.recall(mind, "looking", now=NOW - HOUR)
        text = memories.waking(mind, 10000, now=NOW)
        self.assertLess(text.index("[sought]"), text.index("[left alone]"))


class Waking(unittest.TestCase):
    def test_nothing_is_given_without_memories(self):
        self.assertIsNone(memories.waking(tempfile.mkdtemp(), 10000, now=NOW))

    def test_the_strongest_come_back_whole_the_next_by_name_and_the_rest_are_counted(self):
        mind = tempfile.mkdtemp()
        for n in range(200):
            memories.remember(mind, f"memory number {n:03}", "t" * 100, now=NOW - n * DAY)
        text = memories.waking(mind, 400, now=NOW)
        self.assertEqual(text.count("t" * 100), 3)  # each takes its name, its text and a blank line
        self.assertTrue(text.startswith("[memory number 000]\n"))
        self.assertIn("\n\nFainter, by name only: memory number 003; memory number 004;", text)
        named = text.split("by name only: ")[1].split("\n")[0].split("; ")
        self.assertGreater(len(named), 50)
        self.assertLessEqual(len("; ".join(named)), memories.NAMES_LIMIT)
        self.assertTrue(text.endswith(f"\n\nAnd {200 - 3 - len(named)} fainter still."))


class Stirred(unittest.TestCase):
    """What Daniel does brings back the memories that speak of it: they grow stronger."""

    def test_acting_on_what_a_memory_names_makes_it_stronger(self):
        mind = tempfile.mkdtemp()
        memories.remember(mind, "eye", "What /dev/video0 gives is a picture of the front.", now=NOW - 10 * DAY)
        memories.remember(mind, "newer", "Something learnt later and never used.", now=NOW - 9 * DAY)
        for day in range(8, 1, -1):
            memories.stirred(mind, "ffmpeg -y -i /dev/video0 -frames 1 /tmp/now.png", now=NOW - day * DAY)
        text = memories.waking(mind, 10000, now=NOW)
        self.assertLess(text.index("[eye]"), text.index("[newer]"))

    def test_a_file_is_recognised_by_its_name_alone(self):
        mind = tempfile.mkdtemp()
        memories.remember(mind, "voice", "To be heard: python3 /self/say.py 'the words'.", now=NOW - DAY)
        memories.stirred(mind, "cd /self && python3 say.py hello", now=NOW)
        self.assertEqual(uses(mind, "voice"), 2)

    def test_a_word_that_many_memories_hold_stirs_none(self):
        mind = tempfile.mkdtemp()
        for n in range(memories.RARE + 1):
            memories.remember(mind, f"program {n}", f"python3 runs the program number{n}.", now=NOW - DAY)
        memories.stirred(mind, "python3 --version", now=NOW)
        self.assertEqual([uses(mind, f"program {n}") for n in range(memories.RARE + 1)],
                         [1] * (memories.RARE + 1))

    def test_an_action_stirs_a_memory_once_a_day_at_most(self):
        mind = tempfile.mkdtemp()
        memories.remember(mind, "eye", "What /dev/video0 gives is a picture.", now=NOW - DAY)
        for hour in range(24):
            memories.stirred(mind, "cat /dev/video0", now=NOW + hour * HOUR)
        self.assertEqual(uses(mind, "eye"), 2)
        memories.stirred(mind, "cat /dev/video0", now=NOW + DAY)
        self.assertEqual(uses(mind, "eye"), 3)

    def test_a_memory_kept_or_recalled_within_the_day_is_not_stirred(self):
        mind = tempfile.mkdtemp()
        memories.remember(mind, "eye", "What /dev/video0 gives is a picture.", now=NOW - 3 * DAY)
        memories.recall(mind, "picture", now=NOW - HOUR)
        memories.stirred(mind, "cat /dev/video0", now=NOW)
        self.assertEqual(uses(mind, "eye"), 2)

    def test_what_is_looked_for_comes_back_before_what_many_actions_only_touch(self):
        mind = tempfile.mkdtemp()
        memories.remember(mind, "touched", "The program /opt/tool/voiced.py holds the voice.", now=NOW - 2 * DAY)
        memories.remember(mind, "sought", "The human wants short answers.", now=NOW - 2 * DAY)
        for minute in range(0, 600, 2):  # ten hours of work on that program
            memories.stirred(mind, "python3 /opt/tool/voiced.py --check", now=NOW - DAY + minute * 60)
        for hour in (2, 1):
            memories.recall(mind, "answers", now=NOW - hour * HOUR)
        text = memories.waking(mind, 10000, now=NOW)
        self.assertLess(text.index("[sought]"), text.index("[touched]"))


class KeptForGood(unittest.TestCase):
    """What Daniel keeps for good does not fade: it is given apart, whole, whatever its age."""

    def test_it_is_given_whole_however_old_and_however_many_memories_came_after(self):
        mind = tempfile.mkdtemp()
        told, refused = memories.remember(mind, "night", "No noise from 22:00 to 10:00.", now=NOW - 300 * DAY,
                                          lasting=True)
        self.assertFalse(refused)
        for n in range(200):
            memories.remember(mind, f"finding {n:03}", "t" * 100, now=NOW - n * HOUR)
        self.assertEqual(memories.lasting(mind), "[night]\nNo noise from 22:00 to 10:00.")

    def test_it_is_not_given_a_second_time_among_the_memories_of_a_waking(self):
        mind = tempfile.mkdtemp()
        memories.remember(mind, "night", "No noise from 22:00 to 10:00.", now=NOW - HOUR, lasting=True)
        memories.remember(mind, "left side", "My left side is slower.", now=NOW - DAY)
        self.assertEqual(memories.waking(mind, 10000, now=NOW), "[left side]\nMy left side is slower.")

    def test_nothing_is_given_when_nothing_is_kept_for_good(self):
        mind = tempfile.mkdtemp()
        self.assertIsNone(memories.lasting(mind))
        memories.remember(mind, "left side", "My left side is slower.", now=NOW)
        self.assertIsNone(memories.lasting(mind))
        memories.remember(mind, "night", "No noise at night.", now=NOW, lasting=True)
        memories.remember(mind, "night", "No noise at night.", now=NOW, lasting=False)
        self.assertIsNone(memories.lasting(mind))
        self.assertIsNone(memories.waking(tempfile.mkdtemp(), 10000, now=NOW))

    def test_the_mind_is_told_that_it_is_kept_for_good_and_how_much_room_is_taken(self):
        mind = tempfile.mkdtemp()
        told, refused = memories.remember(mind, "night", "No noise at night.", now=NOW, lasting=True)
        taken = len("[night]\nNo noise at night.") + 2
        self.assertEqual((told, refused), (
            f"kept for good. What you keep for good takes {taken} of {memories.LASTING_ROOM} characters.", False))
        told, _ = memories.remember(mind, "night", "No noise from 22:00 on.", now=NOW, lasting=True)
        self.assertTrue(told.startswith("kept for good, in place of what this name held. "))

    def test_kept_again_under_the_same_name_it_stays_for_good_unless_told_otherwise(self):
        mind = tempfile.mkdtemp()
        memories.remember(mind, "night", "No noise at night.", now=NOW - DAY, lasting=True)
        told, _ = memories.remember(mind, "night", "No noise from 22:00 to 10:00.", now=NOW - HOUR)
        self.assertTrue(told.startswith("kept for good, in place of what this name held. "))
        self.assertEqual(memories.lasting(mind), "[night]\nNo noise from 22:00 to 10:00.")
        told, refused = memories.remember(mind, "night", "Noise is allowed again at night.", now=NOW, lasting=False)
        self.assertEqual((told, refused), (
            "kept, in place of what this name held. It is no longer kept for good: it fades like the others.", False))
        self.assertIsNone(memories.lasting(mind))
        self.assertEqual(memories.waking(mind, 10000, now=NOW), "[night]\nNoise is allowed again at night.")

    def test_a_memory_already_kept_can_be_made_to_last(self):
        mind = tempfile.mkdtemp()
        memories.remember(mind, "night", "No noise at night.", now=NOW - DAY)
        memories.remember(mind, "night", "No noise at night.", now=NOW, lasting=True)
        self.assertEqual(memories.lasting(mind), "[night]\nNo noise at night.")

    def test_they_are_given_in_the_order_in_which_they_were_made_to_last(self):
        mind = tempfile.mkdtemp()
        memories.remember(mind, "second thing", "b", now=NOW - 2 * DAY)
        memories.remember(mind, "first order", "a", now=NOW - DAY, lasting=True)
        memories.remember(mind, "second thing", "b", now=NOW - HOUR, lasting=True)
        memories.remember(mind, "first order", "a, in other words", now=NOW)
        self.assertEqual(memories.lasting(mind), "[first order]\na, in other words\n\n[second thing]\nb")

    def test_all_that_is_kept_for_good_fits_in_its_room_and_the_limit_is_told(self):
        mind = tempfile.mkdtemp()
        size = len("[order 0]\n") + 1000 + 2
        most = memories.LASTING_ROOM // size
        for n in range(most):
            self.assertFalse(memories.remember(mind, f"order {n}", "o" * 1000, now=NOW, lasting=True)[1])
        told, refused = memories.remember(mind, f"order {most}", "o" * 1000, now=NOW, lasting=True)
        self.assertEqual((told, refused), (
            f"[not kept: all that you keep for good must fit in {memories.LASTING_ROOM} characters; "
            f"with this one it would take {(most + 1) * size}]", True))
        self.assertNotIn(f"order {most}", memories.load(mind))
        self.assertFalse(memories.remember(mind, f"order {most}", "o" * 1000, now=NOW)[1])  # it can still be kept

    def test_what_is_kept_for_good_cannot_grow_beyond_the_room_either(self):
        mind = tempfile.mkdtemp()
        memories.remember(mind, "long", "o" * 1900, now=NOW, lasting=True)
        memories.remember(mind, "other", "p" * 1900, now=NOW, lasting=True)
        memories.remember(mind, "short", "q" * 50, now=NOW, lasting=True)
        told, refused = memories.remember(mind, "short", "q" * 500, now=NOW)
        self.assertTrue(refused)
        self.assertIn("all that you keep for good must fit", told)
        self.assertEqual(memories.load(mind)["short"]["text"], "q" * 50)

    def test_it_is_found_by_its_words_like_any_memory(self):
        mind = tempfile.mkdtemp()
        memories.remember(mind, "night", "No noise from 22:00 to 10:00.", now=NOW - DAY, lasting=True)
        self.assertEqual(memories.recall(mind, "noise", now=NOW), "[night]\nNo noise from 22:00 to 10:00.")

    def test_the_program_prints_what_is_kept_for_good_under_its_heading_and_nothing_without_any(self):
        mind = tempfile.mkdtemp()
        program = [sys.executable, os.path.join(HERE, "..", "fixed", "daniel_memory.py")]
        self.assertEqual(subprocess.run(program + [mind], capture_output=True, text=True).stdout, "")
        memories.remember(mind, "night", "No noise at night.", lasting=True)
        self.assertEqual(subprocess.run(program + [mind], capture_output=True, text=True).stdout,
                         "What you keep for good:\n[night]\nNo noise at night.\n")
        self.assertEqual(subprocess.run(program + [mind, "thought"], capture_output=True, text=True).stdout,
                         "What Daniel keeps for good, and which holds for you too:\n[night]\nNo noise at night.\n")

    def test_the_program_prints_nothing_and_does_not_fail_when_the_memories_cannot_be_read(self):
        mind = tempfile.mkdtemp()
        with open(os.path.join(mind, "memories.json"), "w") as f:
            f.write("{ this is not what the loop wrote")
        done = subprocess.run([sys.executable, os.path.join(HERE, "..", "fixed", "daniel_memory.py"), mind],
                              capture_output=True, text=True)
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))

    def test_the_settings_name_that_program_for_the_moment_after_a_summary(self):
        mind = tempfile.mkdtemp()
        memories.remember(mind, "night", "No noise at night.", lasting=True)
        for thought, heading in ((False, "What you keep for good:"), (True, "What Daniel keeps for good, and")):
            (entry,) = memories.given_again(mind, thought)["SessionStart"]
            self.assertEqual(entry["matcher"], "compact")
            (hook,) = entry["hooks"]
            self.assertEqual(hook["type"], "command")
            printed = subprocess.run(hook["command"], shell=True, capture_output=True, text=True).stdout
            self.assertTrue(printed.startswith(heading), printed)


class Journal(unittest.TestCase):
    """What Daniel does is noted, so that its latest actions come back when it wakes."""

    def test_the_latest_actions_are_given_the_most_recent_last(self):
        mind = tempfile.mkdtemp()
        memories.note(mind, "run: ls /dev", "[exit code 0]", now=NOW)
        memories.note(mind, "remember: left side", now=NOW + 1)
        self.assertEqual(memories.latest(mind, 1000), "run: ls /dev [exit code 0]\nremember: left side")

    def test_nothing_is_given_before_the_first_action(self):
        self.assertIsNone(memories.latest(tempfile.mkdtemp(), 1000))

    def test_only_the_latest_actions_that_fit_are_given_and_the_mind_is_told(self):
        mind = tempfile.mkdtemp()
        for n in range(100):
            memories.note(mind, f"run: step {n:02}", "[exit code 0]", now=NOW + n)
        self.assertEqual(memories.latest(mind, 100), "[... earlier actions are omitted ...]\n"
                         + "\n".join(f"run: step {n} [exit code 0]" for n in (97, 98, 99)))

    def test_an_action_is_noted_on_one_line_and_shortened_but_its_outcome_is_kept(self):
        mind = tempfile.mkdtemp()
        memories.note(mind, "run: cat > /self/x <<END\n" + "y" * 1000 + "\nEND", "[exit code 0]", now=NOW)
        memories.note(mind, "run: echo " + "z" * 1000, "[exit code 1]", now=NOW)
        first, second = memories.latest(mind, 5000).split("\n")
        self.assertEqual(first, "run: cat > /self/x <<END ... [exit code 0]")
        self.assertEqual(second, "run: echo " + "z" * (memories.ACTION_LIMIT - 10) + " ... [exit code 1]")

    def test_the_journal_does_not_grow_without_bound(self):
        mind = tempfile.mkdtemp()
        room, memories.JOURNAL_ROOM = memories.JOURNAL_ROOM, 5000
        self.addCleanup(setattr, memories, "JOURNAL_ROOM", room)
        for n in range(600):
            memories.note(mind, f"run: step {n}", "[exit code 0]", now=NOW + n)
        self.assertLess(os.path.getsize(os.path.join(mind, "journal")), 2 * 5000 + 200)
        self.assertTrue(memories.latest(mind, 1000).endswith("run: step 599 [exit code 0]"))


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/python3
"""Check changing the wake, end and cancel words.

Run: /usr/bin/python3 tests/test_words.py
"""
import json
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Words(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.script = os.path.join(self.tmp.name, "claude-words.py")
        self.words_file = os.path.join(self.tmp.name, "claude-voice-words.json")
        english = os.path.join(ROOT, "lang", "en.json")
        shutil.copy(os.path.join(ROOT, "scripts", "claude-words.py"), self.script)
        shutil.copy(english, os.path.join(self.tmp.name, "claude-lang.json"))
        with open(english, encoding="utf-8") as f:
            self.before = json.load(f)["words"]
        with open(self.words_file, "w", encoding="utf-8") as f:
            json.dump(self.before, f)

    def tearDown(self):
        self.tmp.cleanup()

    def change(self, *args):
        """Run the script. Returns its exit code and the words after it."""
        result = subprocess.run(["/usr/bin/python3", self.script, *args], capture_output=True, text=True)
        with open(self.words_file, encoding="utf-8") as f:
            return result.returncode, json.load(f)

    def test_changes_only_what_was_asked(self):
        code, words = self.change("--wake", " hey  computer, 컴퓨터、コンピュータ,")
        self.assertEqual(code, 0)
        self.assertEqual(words, dict(self.before, wake=["hey computer", "컴퓨터", "コンピュータ"]))

    def answer_windows(self, command):
        """Runs the script with a stand-in for the windows, which edits the file with sed and keeps each answer."""
        with open(self.script, encoding="utf-8") as f:
            script = f.read()
        window = os.path.join(self.tmp.name, "window")
        with open(window, "w") as f:
            f.write("#!/bin/sh\nsed -i '' '%s' '%s'\necho \"$4\"\n" % (command, self.words_file))
        os.chmod(window, 0o700)
        with open(self.script, "w", encoding="utf-8") as f:
            f.write(script.replace("/usr/bin/osascript", window))
        return self.change()

    def test_keeps_changes_made_while_the_windows_are_open(self):
        code, words = self.answer_windows('s/"learn": true/"learn": false/')
        self.assertEqual(code, 0)
        self.assertEqual(words, dict(self.before, learn=False))

    def test_refuses_a_conflict_with_a_change_made_meanwhile(self):
        code, words = self.answer_windows('s/"send_now": \\[/"send_now": ["hey claude", /')
        self.assertNotEqual(code, 0)
        self.assertEqual(words["send_now"][0], "hey claude")

    def test_refuses_words_that_cannot_work(self):
        for args in (
            ["--wake", "ok"],  # too short
            ["--end", "네"],
            ["--wake", "Over, and out", "--end", "over"],  # the same word twice
            ["--cancel", "hey claude"],
        ):
            with self.subTest(args):
                code, words = self.change(*args)
                self.assertNotEqual(code, 0)
                self.assertEqual(words, self.before)


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/python3
"""Check changing the wake, end and cancel words. Run: /usr/bin/python3 tests/test_words.py"""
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
        shutil.copy(os.path.join(ROOT, "scripts", "claude-words.py"), self.tmp.name)
        shutil.copy(os.path.join(ROOT, "lang", "en.json"), os.path.join(self.tmp.name, "claude-lang.json"))
        with open(os.path.join(ROOT, "lang", "en.json"), encoding="utf-8") as f:
            self.before = json.load(f)["words"]
        with open(os.path.join(self.tmp.name, "claude-voice-words.json"), "w", encoding="utf-8") as f:
            json.dump(self.before, f)

    def tearDown(self):
        self.tmp.cleanup()

    def change(self, *args):
        r = subprocess.run(["/usr/bin/python3", os.path.join(self.tmp.name, "claude-words.py"), *args], capture_output=True, text=True)
        with open(os.path.join(self.tmp.name, "claude-voice-words.json"), encoding="utf-8") as f:
            return r.returncode, json.load(f)

    def test_changes_only_what_was_asked(self):
        code, words = self.change("--wake", " hey  computer, 컴퓨터、コンピュータ,")
        self.assertEqual(code, 0)
        self.assertEqual(words, dict(self.before, wake=["hey computer", "컴퓨터", "コンピュータ"]))

    def test_refuses_words_that_cannot_work(self):
        for args in (["--wake", "ok"], ["--end", "네"], ["--wake", "Over, and out", "--end", "over"], ["--cancel", "hey claude"]):
            with self.subTest(args):
                code, words = self.change(*args)
                self.assertNotEqual(code, 0)
                self.assertEqual(words, self.before)


if __name__ == "__main__":
    unittest.main()

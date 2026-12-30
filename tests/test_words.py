#!/usr/bin/python3
"""Check changing the words and settings.

Run: /usr/bin/python3 tests/test_words.py
"""
import json
import os
import runpy
import shutil
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

KEEP = True
CLOSE = None
DONE = ""

# Stands in for osascript. Its arguments are -l, language, -e, script, question, text shown and so on
WINDOW = """#!/usr/bin/python3
import json, sys
answers_file, shown_file, words_file, meanwhile = %r, %r, %r, %r
question, shown = sys.argv[5:7]
with open(shown_file, "a", encoding="utf-8") as f:
    f.write(json.dumps([question, shown]) + "\\n")
with open(answers_file, encoding="utf-8") as f:
    answer, *rest = json.load(f)
with open(answers_file, "w", encoding="utf-8") as f:
    json.dump(rest, f)
with open(shown_file, encoding="utf-8") as f:
    is_first_editor = len(f.readlines()) == 2  # the first window is the list
if is_first_editor:
    with open(words_file, encoding="utf-8") as f:
        words = json.load(f)
    with open(words_file, "w", encoding="utf-8") as f:
        json.dump(dict(words, **meanwhile), f)
if answer is None:
    sys.exit(1)
print(shown if answer is True else answer)
"""


class Words(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.script = os.path.join(self.tmp.name, "claude-words.py")
        self.words_file = os.path.join(self.tmp.name, "claude-voice-words.json")
        self.answers_file = os.path.join(self.tmp.name, "answers.json")
        self.shown_file = os.path.join(self.tmp.name, "shown.jsonl")
        english = os.path.join(ROOT, "lang", "en.json")
        shutil.copy(os.path.join(ROOT, "scripts", "claude-words.py"), self.script)
        shutil.copy(english, os.path.join(self.tmp.name, "claude-lang.json"))
        with open(english, encoding="utf-8") as f:
            language = json.load(f)
        self.before = language["words"]
        self.text = language["dialog"]
        with open(self.words_file, "w", encoding="utf-8") as f:
            json.dump(self.before, f)

    def tearDown(self):
        self.tmp.cleanup()

    def change(self, *args):
        """Run the script. Returns its exit code and the words after it."""
        result = subprocess.run(["/usr/bin/python3", self.script, *args], capture_output=True, text=True)
        self.error = result.stderr
        with open(self.words_file, encoding="utf-8") as f:
            return result.returncode, json.load(f)

    def test_changes_only_what_was_asked(self):
        code, words = self.change("--wake", " hey  computer, 컴퓨터、コンピュータ,")
        self.assertEqual(code, 0)
        self.assertEqual(words, dict(self.before, wake=["hey computer", "컴퓨터", "コンピュータ"]))

    def answer_windows(self, *answers, meanwhile=None):
        """Run the script with a stand-in for the windows. Every answer is for one window:
        text, KEEP to save what is shown, or CLOSE. meanwhile: changes to the file while the second window is open.
        """
        window = os.path.join(self.tmp.name, "window")
        with open(self.shown_file, "w"):
            pass  # forget the windows of an earlier run
        with open(self.answers_file, "w", encoding="utf-8") as f:
            json.dump(answers, f)
        with open(window, "w", encoding="utf-8") as f:
            f.write(WINDOW % (self.answers_file, self.shown_file, self.words_file, meanwhile or {}))
        os.chmod(window, 0o700)
        with open(self.script, encoding="utf-8") as f:
            script = f.read()
        with open(self.script, "w", encoding="utf-8") as f:
            f.write(script.replace("/usr/bin/osascript", window))
        result = self.change()
        with open(self.answers_file, encoding="utf-8") as f:
            self.assertEqual(json.load(f), [], "not every window was shown")
        with open(self.shown_file, encoding="utf-8") as f:
            self.shown = [json.loads(line) for line in f]
        self.assertEqual(len(self.shown), len(answers), "a window was shown that nobody expected")
        return result

    def test_keeps_changes_made_while_the_windows_are_open(self):
        for answers in (
            [self.text["choose_commands"], KEEP, KEEP, KEEP],
            [self.text["choose_vocabulary"], KEEP],
        ):
            with self.subTest(answers):
                with open(self.words_file, "w", encoding="utf-8") as f:
                    json.dump(self.before, f)
                code, words = self.answer_windows(*answers, DONE, meanwhile={"learn": False})
                self.assertEqual(code, 0)
                self.assertEqual(words, dict(self.before, learn=False))

    def test_refuses_a_conflict_with_a_change_made_meanwhile(self):
        answers = [self.text["choose_commands"], KEEP, KEEP, KEEP]
        code, words = self.answer_windows(*answers, meanwhile={"send_now": ["hey claude"]})
        self.assertNotEqual(code, 0)
        self.assertEqual(words, dict(self.before, send_now=["hey claude"]))
        self.assertIn(self.text["duplicate"].format("hey claude").lower(), self.error.lower())

    def test_changes_one_thing_after_another(self):
        code, words = self.answer_windows(
            self.text["choose_vocabulary"],
            "Terraform\n\n  Visual   Studio Code\nHello, World\n쿠버네티스\nTerraform\n",
            self.text["choose_corrections"],
            "cube control = kubectl\n\n キューブ＝a = b, c ",
            DONE,
        )
        self.assertEqual(code, 0)
        vocabulary = ["Terraform", "Visual Studio Code", "Hello, World", "쿠버네티스"]
        corrections = {"cube control": "kubectl", "キューブ": "a = b, c"}
        self.assertEqual(words, dict(self.before, vocabulary=vocabulary, corrections=corrections))

    def test_closing_a_window_changes_nothing(self):
        for choice in ("choose_commands", "choose_vocabulary", "choose_corrections"):
            with self.subTest(choice):
                _, words = self.answer_windows(self.text[choice], CLOSE)
                self.assertEqual(words, self.before)

    def test_empty_lists(self):
        code, words = self.answer_windows(
            self.text["choose_vocabulary"], "Redis", self.text["choose_vocabulary"], " \n", DONE
        )
        self.assertEqual((code, words), (0, self.before))  # back to the default
        code, words = self.answer_windows(
            self.text["choose_corrections"], "", self.text["choose_corrections"], KEEP, DONE
        )
        self.assertEqual((code, words), (0, dict(self.before, corrections={})))
        self.assertEqual(self.shown[-2][1], "")

    def test_saving_unchanged_lists_keeps_them(self):
        own = dict(self.before, vocabulary=["Hello, World"], corrections={"a b": "x = y", "c": "d, e"})
        with open(self.words_file, "w", encoding="utf-8") as f:
            json.dump(own, f)
        code, words = self.answer_windows(
            self.text["choose_vocabulary"], KEEP, self.text["choose_corrections"], KEEP, DONE
        )
        self.assertEqual((code, words), (0, own))

    def test_asks_again_if_a_correction_cannot_work(self):
        for line in ("cube control", "cube control =", "= kubectl", " ＝ "):
            with self.subTest(line):
                answer = "get hub = GitHub\n" + line
                _, words = self.answer_windows(self.text["choose_corrections"], answer, CLOSE)
                self.assertEqual(words, self.before)
                question, shown = self.shown[-1]
                self.assertTrue(question.startswith(self.text["not_a_correction"].format(line.strip())))
                self.assertEqual(shown, answer)  # nothing has to be typed again

        # The voice app ignores capitals, so it could only use one of these
        answer = "get hub = GitHub\nGet Hub = GitLab"
        self.answer_windows(self.text["choose_corrections"], answer, CLOSE)
        self.assertTrue(self.shown[-1][0].startswith(self.text["duplicate"].format("Get Hub")))

    def test_switches(self):
        """A setting that is missing is on. The list shows the new state after a change."""
        del self.before["chime"]
        with open(self.words_file, "w", encoding="utf-8") as f:
            json.dump(self.before, f)
        chime_on, chime_off = (self.text["chime"].format(self.text[state]) for state in ("on", "off"))
        music_on = self.text["lower_music"].format(self.text["on"])

        code, words = self.answer_windows(chime_on, music_on, DONE)
        self.assertEqual((code, words), (0, dict(self.before, chime=False, lower_music=False)))
        code, words = self.answer_windows(chime_off, DONE)
        self.assertEqual((code, words), (0, dict(self.before, chime=True, lower_music=False)))

    def test_language(self):
        """The installer and the voice app are stand-ins: only the choice and what is run are checked."""
        source = os.path.join(self.tmp.name, "claude-phonebox-voice")
        shutil.copytree(os.path.join(ROOT, "lang"), os.path.join(source, "lang"))
        installer = os.path.join(source, "install-claude-phonebox-voice")
        app = os.path.join(self.tmp.name, "ClaudeListen.app", "Contents", "MacOS", "ClaudeListen")
        os.makedirs(os.path.dirname(app))
        with open(app, "w") as f:
            f.write("#!/bin/sh\n[ $2 = fr-FR ] && echo no || echo yes\n")
        os.chmod(app, 0o700)
        installed = os.path.join(self.tmp.name, "claude-lang.json")
        language = self.text["language"].format("English")

        with open(installer, "w") as f:
            f.write("import sys\nsys.exit('it failed')\n")
        self.answer_windows(language, DONE, DONE)  # nothing chosen
        self.answer_windows(language, "Français", CLOSE)  # not recognized yet
        self.assertIn("Français", self.shown[-1][0])
        code, _ = self.answer_windows(language, "日本語", KEEP, DONE)
        self.assertEqual(code, 0)
        self.assertEqual(self.shown[-2][0], "it failed")

        with open(installer, "w") as f:
            f.write("import shutil, sys\n")
            f.write("shutil.copy(%r + sys.argv[-1] + '.json', %r)\n" % (os.path.join(source, "lang", ""), installed))
        code, _ = self.answer_windows(language, "English", language, "日本語", DONE)
        self.assertEqual(code, 0)
        with open(os.path.join(ROOT, "lang", "ja.json"), encoding="utf-8") as f:
            self.assertEqual(self.shown[-1][0], json.load(f)["dialog"]["choose"])  # the list is now in Japanese

    def test_window_scripts_compile(self):
        """The other tests do not run them, because that would open real windows."""
        windows = runpy.run_path(self.script)
        for name in ("CHOOSE", "ASK", "TELL", "ASK_LIST"):
            language = "JavaScript" if name == "ASK_LIST" else "AppleScript"
            with self.subTest(name):
                compiled = os.path.join(self.tmp.name, name + ".scpt")
                command = ["/usr/bin/osacompile", "-l", language, "-o", compiled, "-e", windows[name]]
                self.assertEqual(subprocess.run(command).returncode, 0)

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

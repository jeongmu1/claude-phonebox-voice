#!/usr/bin/python3
"""Check claude-send.sh with stand-ins for ps and Terminal. Nothing is typed anywhere.

Run: /usr/bin/python3 tests/test_send.py
"""
import os
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PS = """#!/bin/sh
case "$2" in
  comm=) echo claude ;;
  stat=) cat "$HERE/stat" ;;
  tty=) echo ttys001 ;;
esac
"""

# With text it types, without it reads the screen. Typing replaces the screen by the next one
OSASCRIPT = """#!/bin/sh
cat > /dev/null
if [ $# -eq 3 ]; then
  echo "$3" >> "$HERE/typed"
  [ -f "$HERE/next" ] && mv "$HERE/next" "$HERE/screen" && exit 0
  [ -f "$HERE/after" ] && mv "$HERE/after" "$HERE/screen"
  exit 0
fi
cat "$HERE/screen"
"""

TEXT = ".claude-voice-text.123.first"
TYPING = ".claude-voice-typing.123.first"
EMPTY_BOX = "\u276f \n"
QUESTION = "Run this command?\n\u276f 1. Yes\n  2. No, and tell Claude what to do\n"


class Send(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        self.write("ps", PS)
        self.write("osascript", OSASCRIPT)
        with open(os.path.join(ROOT, "scripts", "claude-send.sh"), encoding="utf-8") as f:
            script = f.read()
        self.write("claude-send.sh", script.replace("/usr/bin/osascript", self.path("osascript")))
        self.write("stat", "S+")
        self.write("screen", EMPTY_BOX)

    def path(self, name):
        return os.path.join(self.folder, name)

    def write(self, name, text):
        with open(self.path(name), "w", encoding="utf-8") as f:
            f.write(text)
        os.chmod(self.path(name), 0o700)

    def send(self, text):
        """Returns the exit code, the lines typed, and whether the text is gone, which means success."""
        if os.path.exists(self.path(TYPING)):
            os.remove(self.path(TYPING))
        self.write(TEXT, text)
        path = self.folder + ":" + os.environ["PATH"]
        result = subprocess.run(
            ["/bin/sh", self.path("claude-send.sh"), "123"],
            env=dict(os.environ, PATH=path, HERE=self.folder),
        )
        typed = []
        if os.path.exists(self.path("typed")):
            with open(self.path("typed"), encoding="utf-8") as f:
                typed = f.read().splitlines()
        return result.returncode, typed, not any(
            os.path.exists(self.path(name)) for name in (TEXT, TYPING)
        )

    def test_types_the_text(self):
        self.assertEqual(self.send("run the tests"), (0, ["run the tests"], True))

    def test_presses_return_again_for_a_paste(self):
        # Typing the text shows it as a paste, and the first extra Return sends it
        self.write("next", "\u276f [Pasted text #1]")
        self.write("after", EMPTY_BOX)
        self.assertEqual(self.send("long text"), (0, ["long text", ""], True))

    def test_message_that_starts_with_a_number(self):
        line = "\u2500" * 4
        self.write("next", line + "\n\u276f 1. fix the login bug\n" + line)
        self.write("after", EMPTY_BOX)
        text = "1. fix the login bug"
        self.assertEqual(self.send(text), (0, [text, ""], True))

    def test_adds_to_unsent_text_that_starts_with_a_number(self):
        line = "\u2500" * 4
        self.write("screen", line + "\n\u276f 1. fix the login bug\n" + line)
        self.write("next", line + "\n\u276f 1. fix the login bug and add tests\n" + line)
        self.write("after", EMPTY_BOX)
        self.assertEqual(self.send("and add tests"), (0, ["and add tests", ""], True))

    def test_never_picks_the_last_answer(self):
        self.write(
            "screen",
            "  1. Yes\n     Runs it once\n  2. No\n" + "\u2500" * 4 + "\n\u276f 3. Chat about this\n",
        )
        self.assertEqual(self.send("No"), (8, [], False))

    def test_does_not_mistake_an_answer_for_the_message(self):
        for question in (QUESTION, "Run this command?\n  1. Yes\n\u276f 2. No\n"):
            text = "1. Yes" if question == QUESTION else "2. No"
            with self.subTest(text):
                self.write("typed", "")
                self.write("screen", EMPTY_BOX)
                self.write("next", question)
                self.assertEqual(self.send(text), (0, [text], True))

    def test_reports_a_paste_that_stays(self):
        self.write("next", "\u276f [Pasted text #1]")
        self.assertEqual(self.send("long text"), (9, ["long text", "", "", ""], False))
        # Not empty tells the app not to offer sending it again
        self.assertGreater(os.path.getsize(self.path(TYPING)), 0)

    def test_claims_the_file_before_typing(self):
        # If the app gives up while the text is typed, it must not offer to send it again
        sees = OSASCRIPT.replace('  echo "$3"', '  ls -A "$HERE" > "$HERE/files"\n  echo "$3"')
        self.write("osascript", sees)
        self.assertEqual(self.send("run the tests"), (0, ["run the tests"], True))
        with open(self.path("files"), encoding="utf-8") as f:
            files = f.read().split()
        self.assertIn(TYPING, files)
        self.assertNotIn(TEXT, files)

    def test_says_when_terminal_did_not_take_the_text(self):
        self.write("osascript", OSASCRIPT.replace('  echo "$3" >> "$HERE/typed"', "  exit 1"))
        self.assertEqual(self.send("run the tests"), (7, [], False))
        self.assertEqual(os.path.getsize(self.path(TYPING)), 0)

    def test_leaves_the_next_message_alone(self):
        # The app gave up while the text was typed, and the next message is already being typed
        later = ".claude-voice-typing.123.second"
        replace = '  echo "$3" >> "$HERE/typed"\n  rm "$HERE/{}"; echo next > "$HERE/{}"'.format(TYPING, later)
        self.write("osascript", OSASCRIPT.replace('  echo "$3" >> "$HERE/typed"', replace))
        self.assertEqual(self.send("run the tests"), (0, ["run the tests"], True))
        self.assertTrue(os.path.exists(self.path(later)))

    def test_does_not_take_a_newer_attempt(self):
        # Right before the rename, the app gives up and writes the same text again for another run of the script
        later = ".claude-voice-text.123.second"
        self.write("mv", '#!/bin/sh\n/bin/mv "$HERE/{}" "$HERE/{}"\nexec /bin/mv "$@"\n'.format(TEXT, later))
        self.assertEqual(self.send("run the tests"), (5, [], True))
        self.assertTrue(os.path.exists(self.path(later)))

    def test_ignores_a_message_for_another_session(self):
        self.write(".claude-voice-text.1234.other", "not for this session")
        self.assertEqual(self.send("run the tests"), (0, ["run the tests"], True))
        self.assertTrue(os.path.exists(self.path(".claude-voice-text.1234.other")))

    def test_ignores_hints_below_the_input_box(self):
        self.write("screen", "\u2500\u2500\u2500\u2500\n\u276f \n\u2500\u2500\u2500\u2500\n  auto mode on")
        self.assertEqual(self.send("turn auto mode on"), (0, ["turn auto mode on"], True))

    def test_removes_control_characters(self):
        self.assertEqual(self.send("a\x1b\r\nb\x03"), (0, ["ab"], True))

    def test_never_answers_a_question(self):
        self.write("screen", QUESTION)
        self.assertEqual(self.send("No"), (8, [], False))
        # The app keeps a text that was not typed
        self.assertGreater(os.path.getsize(self.path(TEXT)), 0)

    def test_stops_when_a_question_appears(self):
        self.write("next", QUESTION)
        self.assertEqual(self.send("No"), (0, ["No"], True))

    def test_never_types_into_the_shell(self):
        self.write("stat", "T")
        self.assertEqual(self.send("run the tests"), (6, [], False))


if __name__ == "__main__":
    unittest.main()

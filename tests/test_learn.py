#!/usr/bin/python3
"""Check which words are learned from made-up session logs.

Run: /usr/bin/python3 tests/test_learn.py
"""
import importlib.util
import json
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "claude-learn.py")

# The file name has a dash, so a normal import does not work
spec = importlib.util.spec_from_file_location("learn", SCRIPT)
learn = importlib.util.module_from_spec(spec)
spec.loader.exec_module(learn)


class Learn(unittest.TestCase):
    def choose(self, user, claude, words=None, times=3, answers=3, language="en"):
        """The words learned when the user said `user` a number of times and Claude answered `claude`."""
        question = {"type": "user", "message": {"content": user}}
        answer = {"type": "assistant", "message": {"content": [{"type": "text", "text": claude}]}}
        entries = [question] * times + [answer] * answers
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "log.jsonl")
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(json.dumps(entry) for entry in entries))
            return learn.choose([path], words or {}, language)

    def test_learns_unusual_words_with_claudes_spelling(self):
        chosen = self.choose("restart zorbix in the window", "Zorbix is running in the window")
        self.assertEqual(chosen, ["Zorbix"])

    def test_finds_words_without_korean_particles_and_verbs(self):
        # Without the dictionary, which differs between Macs
        self.assertEqual(learn.words_in("커밋에서 빌드를 확인하고 배포까지 했다"), {"커밋", "빌드", "배포"})

    def test_skips_everyday_words_of_other_languages(self):
        for language, text in (
            ("es", "cambia la configuración de la sesión con zorbix"),
            ("de", "ändere die Einstellungen der Sitzung mit zorbix"),
            ("fr", "change la configuration de la session avec zorbix"),
            ("pt", "mude a configuração da sessão com zorbix"),
            ("ja", "zorbix の window を開いて"),
            ("zh", "打开 zorbix 的 window"),
        ):
            with self.subTest(language):
                self.assertEqual(self.choose(text, text, language=language), ["zorbix"])

    def test_needs_repeats_from_both(self):
        self.assertEqual(self.choose("zorbix", "Zorbix", times=2), [])
        self.assertEqual(self.choose("zorbix", "Zorbix", answers=2), [])
        self.assertEqual(self.choose("zorbicks", "Zorbix"), [])  # misheard, Claude never wrote it

    def test_never_learns_private_or_blocked_text(self):
        for text in (
            "my password is zorbix",
            "토큰은 zorbix",
            "mail zorbix@example.com",
            "see https://zorbix.example",
            "/Users/zorbix/file",
            "zorbix42",
            "```zorbix```",
        ):
            with self.subTest(text):
                self.assertEqual(self.choose(text, text), [])
        self.assertEqual(self.choose("zorbix", "Zorbix", {"never_learn": ["zorbix"]}), [])
        self.assertEqual(self.choose("zorbix", "Zorbix", {"wake": ["Zorbix"]}), [])

    def test_toggle(self):
        with tempfile.TemporaryDirectory() as home:
            shutil.copy(SCRIPT, home)
            words = os.path.join(home, "claude-voice-words.json")
            learned = os.path.join(home, "claude-voice-learned.json")

            def toggle():
                return subprocess.run(
                    ["/usr/bin/python3", os.path.join(home, "claude-learn.py"), "--toggle"],
                    env=dict(os.environ, HOME=home),
                    capture_output=True,
                ).returncode

            def saved_words():
                with open(words, encoding="utf-8") as f:
                    return json.load(f)

            with open(words, "w", encoding="utf-8") as f:
                json.dump({"wake": ["클로드"], "learn": True}, f)
            open(learned, "w").close()

            self.assertEqual(toggle(), 0)
            self.assertEqual(saved_words(), {"wake": ["클로드"], "learn": False})
            self.assertFalse(os.path.exists(learned))

            self.assertEqual(toggle(), 0)
            self.assertTrue(saved_words()["learn"])
            self.assertTrue(os.path.exists(learned))

            # A file the user is editing is not overwritten
            with open(words, "w") as f:
                f.write("{ broken")
            self.assertNotEqual(toggle(), 0)
            with open(words) as f:
                self.assertEqual(f.read(), "{ broken")


if __name__ == "__main__":
    unittest.main()

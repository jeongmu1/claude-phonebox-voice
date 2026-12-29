#!/usr/bin/python3
"""Check the language files and speech parsing. Needs no microphone or PhoneBox. Run: /usr/bin/python3 tests/test_languages.py"""
import glob
import json
import os
import re
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASES = {}  # code -> [what is said, what it means]
for name in sorted(os.listdir(os.path.join(ROOT, "tests", "speech"))):
    with open(os.path.join(ROOT, "tests", "speech", name), encoding="utf-8") as f:
        CASES[name[:-5]] = json.load(f)


def load(code):
    with open(os.path.join(ROOT, "lang", code + ".json"), encoding="utf-8") as f:
        return json.load(f)


def shape(v):
    return {k: "dict" if k == "corrections" else shape(x) for k, x in v.items()} if isinstance(v, dict) else type(v).__name__


class Languages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.app = os.path.join(cls.tmp.name, "listen")
        subprocess.run(["/usr/bin/swiftc", *glob.glob(os.path.join(ROOT, "app", "*.swift")), "-o", cls.app], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def parse(self, code, words, said):
        path = os.path.join(self.tmp.name, "words.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(words, f)
        return subprocess.run([self.app, "--parse", os.path.join(ROOT, "lang", code + ".json"), path, said],
                              capture_output=True, text=True, check=True).stdout.strip()

    def test_same_keys(self):
        want = shape(load("en"))
        for name in os.listdir(os.path.join(ROOT, "lang")):
            with self.subTest(name):
                self.assertEqual(shape(load(name[:-5])), want)

    def test_every_language_has_speech_samples(self):
        self.assertEqual({n[:-5] for n in os.listdir(os.path.join(ROOT, "lang"))}, set(CASES))

    def test_page_text(self):
        used = set()
        for name in os.listdir(os.path.join(ROOT, "pages")):
            with open(os.path.join(ROOT, "pages", name), encoding="utf-8") as f:
                used |= set(re.findall(r"\{\{(\w+)\}\}", f.read()))
        for name in os.listdir(os.path.join(ROOT, "lang")):
            page = load(name[:-5])["page"]
            self.assertEqual(set(page) | {"voice", "wake", "end", "cancel"}, used)  # these are set by the installer
            for k, v in page.items():
                self.assertNotRegex(v, r"['\\<&\n]", (name, k))

    def test_speech(self):
        for code, cases in CASES.items():
            for said, want in cases:
                with self.subTest(said):
                    self.assertEqual(self.parse(code, load(code)["words"], said), want)

    def test_recognizer_results(self):
        for said, want in [
            ("hey claude run|hey claude run the tests#|hey claude run the tests|over and out", "send|run the tests"),  # repeats a finished part
            ("hey claude run the tests#|over and out#|over and out", "send|run the tests"),
            ("hey claude add one hundred twenty three thousand four hundred fifty six|hey claude add 123456 over and out", "send|add 123456"),
            ("hey claude run the tests and the linter|fix it|fix it over and out", "send|run the tests and the linter fix it"),  # starts over after a pause
        ]:
            with self.subTest(said):
                self.assertEqual(self.parse("en", load("en")["words"], said), want)

    def test_corrections(self):
        words = dict(load("en")["words"], corrections={"cube control": "kubectl", "a": "b$1"})
        self.assertEqual(self.parse("en", words, "hey claude run Cube Control again over and out"), "send|run kubectl again")
        self.assertEqual(self.parse("en", words, "hey claude a over and out"), "send|b$1")
        self.assertEqual(self.parse("es", dict(load("es")["words"], corrections={"comit": "commit"}), "oye Claude revisa el comité cambio y fuera"), "send|revisa el comité")
        self.assertEqual(self.parse("ko", load("ko")["words"], "클로드 폰 박스 고쳐 줘 오버"), "send|폰박스 고쳐 줘")

    def test_read_aloud_does_not_wake(self):
        for code in CASES:
            lang = load(code)
            text = " / ".join(sum((lang["words"][k] for k in ("wake", "send_now", "cancel")), []))
            for word, to in lang["speak_replace"]:
                text = re.sub(word, to, text, flags=re.I)
            self.assertEqual(self.parse(code, lang["words"], text), "none", text)


unittest.main()

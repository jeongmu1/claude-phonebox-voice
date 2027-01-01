#!/usr/bin/python3
"""Check the language files and speech parsing. Needs no microphone or PhoneBox.

Run: /usr/bin/python3 tests/test_languages.py
"""
import glob
import json
import os
import re
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def codes_in(folder):
    """Language codes of the files in a folder: en.json is "en"."""
    return sorted(name[: -len(".json")] for name in os.listdir(folder))


def read_json(*path):
    with open(os.path.join(ROOT, *path), encoding="utf-8") as f:
        return json.load(f)


def load(code):
    return read_json("lang", code + ".json")


LANGUAGES = codes_in(os.path.join(ROOT, "lang"))

# Language code -> list of [what is said, what it means]
SPEECH = {
    code: read_json("tests", "speech", code + ".json")
    for code in codes_in(os.path.join(ROOT, "tests", "speech"))
}


def shape(value):
    """The keys and types of a language file, without its text."""
    if not isinstance(value, dict):
        return type(value).__name__
    # Every language has its own corrections, so their keys may differ
    return {key: "dict" if key == "corrections" else shape(item) for key, item in value.items()}


class Languages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.app = os.path.join(cls.tmp.name, "listen")
        sources = glob.glob(os.path.join(ROOT, "app", "*.swift"))
        subprocess.run(["/usr/bin/swiftc", *sources, "-o", cls.app], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def parse(self, code, words, said, *titles):
        """What the voice app understands: "send|the message", "none" and so on. titles: the open sessions"""
        path = os.path.join(self.tmp.name, "words.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(words, f)
        return subprocess.run(
            [self.app, "--parse", os.path.join(ROOT, "lang", code + ".json"), path, said, *titles],
            capture_output=True,
            text=True,
            check=True,
            timeout=20,
        ).stdout.strip()

    def test_same_keys(self):
        want = shape(load("en"))
        for code in LANGUAGES:
            with self.subTest(code):
                self.assertEqual(shape(load(code)), want)

    def test_every_language_has_speech_samples(self):
        self.assertEqual(LANGUAGES, sorted(SPEECH))

    def test_page_text(self):
        used = set()
        for name in os.listdir(os.path.join(ROOT, "pages")):
            with open(os.path.join(ROOT, "pages", name), encoding="utf-8") as f:
                used |= set(re.findall(r"\{\{(\w+)\}\}", f.read()))
        set_by_installer = {"bar", "voice", "wake", "end", "cancel"}
        for code in LANGUAGES:
            page = load(code)["page"]
            self.assertEqual(set(page) | set_by_installer, used)
            for key, text in page.items():
                self.assertNotRegex(text, r"['\\<&\n]", (code, key))

    def test_speech(self):
        for code, cases in SPEECH.items():
            for said, want in cases:
                with self.subTest(said):
                    self.assertEqual(self.parse(code, load(code)["words"], said), want)

    def test_words_for_a_waiting_session(self):
        """Every language has a sample that the app takes as the waiting session, not as a name."""
        for code, cases in SPEECH.items():
            lang = load(code)
            said_names = {want[len("switch|") :] for _, want in cases if want.startswith("switch|")}
            self.assertTrue(said_names & set(lang["waiting"]), code)
            self.assertFalse(set(lang["next"]) & set(lang["waiting"]), code)

    def test_recognizer_results(self):
        """The recognizer revises its result while the user speaks. # marks a finished part."""
        english = load("en")["words"]

        def check(results, want):
            with self.subTest(results):
                self.assertEqual(self.parse("en", english, "|".join(results)), want)

        # It repeats a finished part
        check(
            ["hey claude run", "hey claude run the tests#", "hey claude run the tests", "over and out"],
            "send|run the tests",
        )
        check(
            ["hey claude run the tests#", "over and out#", "over and out"],
            "send|run the tests",
        )
        # It rewrites numbers
        check(
            [
                "hey claude add one hundred twenty three thousand four hundred fifty six",
                "hey claude add 123456 over and out",
            ],
            "send|add 123456",
        )
        # It starts over after a pause
        check(
            ["hey claude run the tests and the linter", "fix it", "fix it over and out"],
            "send|run the tests and the linter fix it",
        )
        # It adds letters to the last word of a finished part
        check(["hey claude run the test#", "hey claude run the tests over and out"], "send|run the tests")
        check(
            ["hey claude fix it#", "run the test#", "run the tests", "run the tests now over and out"],
            "send|fix it run the tests now",
        )
        korean = ["클로드 테스트 결과#", "클로드 테스트 결과를 보여 줘 오버"]
        self.assertEqual(self.parse("ko", load("ko")["words"], "|".join(korean)), "send|테스트 결과를 보여 줘")
        # A new word begins like the finished part
        check(["hey claude#", "add#", "address the bug over and out"], "send|add address the bug")

    def test_repeated_wake_word(self):
        """Said again after a pause, it is not a part of the message. ## marks the pause."""
        for code, said, want in (
            ("ko", "클로드##|클로드 테스트 돌려 줘", "capture|테스트 돌려 줘"),
            ("ko", "클로드##|클로드 테스트 돌려 줘 전송", "send|테스트 돌려 줘"),
            ("ko", "클로드.##|클로드야, 테스트 돌려 줘 전송", "send|테스트 돌려 줘"),
            ("ko", "클로드##|클로드##|클로드 테스트 돌려 줘 전송", "send|테스트 돌려 줘"),
            ("ko", "클로드##|클로드 그만", "stop"),
            ("en", "hey claude##|Hey, Claude. run the tests over and out", "send|run the tests"),
            ("ja", "クロード##|クロード、テストして 以上", "send|テストして"),
            # A part of the message
            ("ja", "クロード##|クロード コードを更新して以上", "send|Claude Codeを更新して"),
            ("ko", "클로드 클로드 설정 보여 줘 전송", "send|클로드 설정 보여 줘"),
            ("ko", "클로드##|클로드 코드 업데이트해 줘 전송", "send|클로드 코드 업데이트해 줘"),
            ("ko", "클로드##|클로드가 만든 파일 보여 줘 전송", "send|클로드가 만든 파일 보여 줘"),
            ("ko", "클로드##|클라우드 설정 보여 줘 전송", "send|클라우드 설정 보여 줘"),
            ("ko", "클로드 이건##|클로드 설정이야 전송", "send|이건 클로드 설정이야"),
            ("ja", "Claude##|claude.mdを見せて 以上", "send|claude.mdを見せて"),
        ):
            with self.subTest(said):
                self.assertEqual(self.parse(code, load(code)["words"], said), want)

    def test_wake_word_in_other_guesses(self):
        """~ separates the guesses of one result, best first."""
        words = load("ko")["words"]
        for said, want in (
            # The last result before a pause loses the wake word
            ("클로드|플로~클로드#|테스트 돌려 줘 전송", "send|테스트 돌려 줘"),
            ("클로드 안녕|글로드 안녕 전송~클로드 안녕 전송", "send|안녕"),
            # Ordinary speech
            ("플로 차트~플로우 차트 전송", "none"),
            ("어제 플로 봤어~어제 클로드 봤어 전송", "none"),
            # Later parts of a message keep the best guess
            ("클로드 이건#|플로 차트 전송~클로드 차트 전송", "send|이건 플로 차트"),
            # A finished part is repeated with the guess that was passed over
            ("글로드 안녕~클로드 안녕#|글로드 안녕~클로드 안녕|전송", "send|안녕"),
            ("글로드 안녕~클로드 안녕#|글로드 안녕 전송~클로드 안녕 전송", "send|안녕"),
            ("플로~클로드#|플로차트 그려 줘 전송", "send|플로차트 그려 줘"),
            # The same without a pause mark: the much shorter result starts a new part
            (
                "클로드 테스트 결과를 확인하고 오류 목록을 정리해 줘|플로 차트 전송~클로드 차트 전송",
                "send|테스트 결과를 확인하고 오류 목록을 정리해 줘 플로 차트",
            ),
            # Extra spaces do not make the new part look longer
            ("클로드 테스트 결과를 확인해 줘|플로  차트  전송~클로드 차트 전송", "send|테스트 결과를 확인해 줘 플로 차트"),
        ):
            with self.subTest(said):
                self.assertEqual(self.parse("ko", words, said), want)

    def test_titles_of_open_sessions(self):
        for code, said, title in (
            ("es", "Oye Claude ve a la sesión API para leer logs cambio y fuera", "API para leer logs"),
            ("ja", "クロード エラーの場合のセッションに切り替えて以上", "エラーの場合"),
        ):
            words = load(code)["words"]
            with self.subTest(said):
                self.assertEqual(self.parse(code, words, said, "other", title), "switch|" + title)
                self.assertTrue(self.parse(code, words, said, "other").startswith("send|"))

    def test_only_the_name_of_an_open_session(self):
        words = load("ko")["words"]
        for said, want in (
            ("클로드 백엔드 결제 세션 전송", "switch|백엔드 결제 버그"),
            ("클로드 로그인 세션 전송", "send|로그인 세션"),
            ("클로드 새 세션 전송", "send|새 세션"),
            ("클로드 새로운 세션 전송", "send|새로운 세션"),
            ("클로드 화면 정리 #12 세션으로 전송", "switch|화면 정리 #12"),
            ("클로드 백엔드 결제 세션 만료 시간 알려 줘 전송", "send|백엔드 결제 세션 만료 시간 알려 줘"),
        ):
            with self.subTest(said):
                self.assertEqual(self.parse("ko", words, said, "새로운 기능", "백엔드 결제 버그"), want)

    def test_a_pause_before_the_end_word(self):
        japanese = load("ja")["words"]
        self.assertEqual(self.parse("ja", japanese, "クロード ポートは8080#|以上"), "send|ポートは8080")
        said = "クロード ログを確認して#|テストを実行して以上"
        self.assertEqual(self.parse("ja", japanese, said), "send|ログを確認して テストを実行して")

    def test_own_words(self):
        english = dict(load("en")["words"], send_after_pause=["send"], cancel=["never send"])
        self.assertEqual(self.parse("en", english, "hey claude delete the logs never send"), "cancel")

        japanese = dict(load("ja")["words"], send_after_pause=["送信"])
        self.assertEqual(self.parse("ja", japanese, "クロード、ポートを8080送信"), "send|ポートを8080")

        # A words file of an earlier version has a shorter list
        old = dict(load("ko")["words"], stop_reading=["그만", "쉿"])
        for word in ("쉿", "멈춰"):
            self.assertEqual(self.parse("ko", old, "클로드 " + word), "stop")

        blank = dict(load("en")["words"], wake=[" "])
        self.assertEqual(self.parse("en", blank, "run the tests over and out"), "none")

    def test_corrections(self):
        english = dict(load("en")["words"], corrections={"cube control": "kubectl", "a": "b$1"})
        said = "hey claude run Cube Control again over and out"
        self.assertEqual(self.parse("en", english, said), "send|run kubectl again")
        self.assertEqual(self.parse("en", english, "hey claude a over and out"), "send|b$1")

        # Only whole words are corrected
        spanish = dict(load("es")["words"], corrections={"comit": "commit"})
        said = "oye Claude revisa el comité cambio y fuera"
        self.assertEqual(self.parse("es", spanish, said), "send|revisa el comité")

        korean = load("ko")["words"]
        self.assertEqual(self.parse("ko", korean, "클로드 폰 박스 고쳐 줘 오버"), "send|폰박스 고쳐 줘")

    def test_read_aloud_does_not_wake(self):
        for code in SPEECH:
            lang = load(code)
            commands = lang["words"]["wake"] + lang["words"]["send_now"] + lang["words"]["cancel"]
            # The app accepts a comma where a phrase has a space, as in "Hey, Claude"
            with_commas = [command.replace(" ", ", ") for command in commands]
            text = " / ".join(commands + with_commas)
            for pattern, replacement in lang["speak_replace"]:
                text = re.sub(pattern, replacement, text, flags=re.I)
            self.assertEqual(self.parse(code, lang["words"], text), "none", text)
            for command in commands:
                self.assertNotIn(command.lower(), text.lower())


if __name__ == "__main__":
    unittest.main()

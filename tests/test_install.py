#!/usr/bin/python3
"""Install, update, switch language and uninstall against a fake PhoneBox in a temporary home folder.

Run: /usr/bin/python3 tests/test_install.py
"""
import copy
import http.server
import json
import os
import pty
import select
import shutil
import signal
import subprocess
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EMPTY = {"pages": [{"id": "home", "widgets": []}], "shortcuts": [{"id": "mute", "label": "Mute"}], "other": 1}


class FakePhoneBox(http.server.BaseHTTPRequestHandler):
    settings = None
    settings_version = 1  # goes up with every save, like in the real PhoneBox
    phonebox_version = "0.13.7"

    def do_GET(self):
        if self.path == "/api/info":
            answer = {"version": FakePhoneBox.phonebox_version}
        else:
            answer = FakePhoneBox.settings
        self.send_response(200)
        self.send_header("X-Config-Version", str(FakePhoneBox.settings_version))
        self.end_headers()
        self.wfile.write(json.dumps(answer).encode())

    def do_PUT(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        up_to_date = self.headers["X-Config-Version"] == str(FakePhoneBox.settings_version)
        if up_to_date:
            FakePhoneBox.settings = body
            FakePhoneBox.settings_version += 1
        self.send_response(200 if up_to_date else 409)
        self.end_headers()

    def log_message(self, *args):
        pass


# Stands in for the Swift compiler: builds the app the first time and then copies it
BUILD_ONCE = """#!/bin/sh
for output; do :; done  # the last argument
built="$(dirname "$0")/built"
[ -f "$built" ] || /usr/bin/swiftc "$@" -o "$built" || exit 1
cp "$built" "$output"
"""


class Install(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tools = tempfile.TemporaryDirectory()
        cls.swiftc = os.path.join(cls.tools.name, "swiftc")
        with open(cls.swiftc, "w") as f:
            f.write(BUILD_ONCE)
        os.chmod(cls.swiftc, 0o755)

    @classmethod
    def tearDownClass(cls):
        cls.tools.cleanup()

    def setUp(self):
        FakePhoneBox.settings = copy.deepcopy(EMPTY)
        FakePhoneBox.phonebox_version = "0.13.7"
        self.server = http.server.HTTPServer(("127.0.0.1", 0), FakePhoneBox)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.home = tempfile.TemporaryDirectory()
        self.base = os.path.join(self.home.name, "Library/Application Support/PhoneBox")
        self.scripts = os.path.join(self.base, "scripts")
        self.words_file = os.path.join(self.scripts, "claude-voice-words.json")
        os.makedirs(self.base)
        with open(os.path.join(self.base, "running-port"), "w") as f:
            f.write(str(self.server.server_port))

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.home.cleanup()

    def use_compiler(self, commands):
        """Replace the compiler with a shell script for this test. $output is the program to build."""
        self.swiftc = os.path.join(self.home.name, "swiftc")
        with open(self.swiftc, "w") as f:
            f.write("#!/bin/sh\nfor output; do :; done\n" + commands)
        os.chmod(self.swiftc, 0o755)

    def run_installer(self, *args):
        return subprocess.run(
            ["/usr/bin/python3", os.path.join(ROOT, "install-claude-phonebox-voice"), *args],
            capture_output=True,
            text=True,
            env=dict(os.environ, HOME=self.home.name, SWIFTC=self.swiftc),
        )

    def install(self, *args):
        result = self.run_installer(*args)
        self.assertEqual(result.returncode, 0, result.stderr)

    def answer_installer(self, typed, *args, meanwhile=lambda: None):
        """Run it in a terminal of its own, with the standard input used up as in "curl ... | bash".

        Types only after the question is on the screen: Control-C while Python starts would get lost.
        meanwhile is called just before that, while the question is open.
        """
        environment = dict(os.environ, HOME=self.home.name, SWIFTC=self.swiftc)
        installer = os.path.join(ROOT, "install-claude-phonebox-voice")
        pid, terminal = pty.fork()
        if pid == 0:
            try:
                signal.signal(signal.SIGINT, signal.SIG_DFL)  # ignored when the tests run in the background
                os.dup2(os.open(os.devnull, os.O_RDONLY), 0)
                os.execve("/usr/bin/python3", ["/usr/bin/python3", installer, *args], environment)
            finally:
                os._exit(127)
        shown = b""
        while True:
            if not select.select([terminal], [], [], 120)[0]:
                os.kill(pid, signal.SIGKILL)
                os.waitpid(pid, 0)
                os.close(terminal)
                self.fail("The installer hangs after: " + shown.decode(errors="replace"))
            try:
                part = os.read(terminal, 4096)
            except OSError:
                break
            if not part:
                break
            shown += part
            if typed and "日本語".encode() in shown:
                meanwhile()
                os.write(terminal, typed.encode())
                typed = ""
        os.close(terminal)
        _, status = os.waitpid(pid, 0)
        return status, shown.decode()

    def installed_language(self):
        with open(os.path.join(self.scripts, "claude-lang.json"), encoding="utf-8") as f:
            return json.load(f)["lang"]

    def page(self, page_id):
        return next(page for page in FakePhoneBox.settings["pages"] if page["id"] == page_id)

    def test_refuses_untested_phonebox(self):
        for version in ("0.12.9", "0.14.0", "0.130.0"):
            FakePhoneBox.phonebox_version = version
            result = self.run_installer("--lang", "en")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(version, result.stderr)
            self.assertEqual(FakePhoneBox.settings, EMPTY)
            self.assertFalse(os.path.exists(self.scripts))
        self.install("--lang", "en", "--any-version")
        self.install("--uninstall")  # always possible
        self.assertEqual(FakePhoneBox.settings, EMPTY)

    def test_asks_for_the_language_the_first_time(self):
        codes = sorted(name[:-5] for name in os.listdir(os.path.join(ROOT, "lang")))
        status, shown = self.answer_installer("99\n{}\n".format(codes.index("ja") + 1))
        self.assertEqual(status, 0, shown)
        self.assertIn("Choose your language:", shown)
        self.assertIn(". 日本語", shown)
        self.assertIn("Enter a number from 1 to {}.".format(len(codes)), shown)
        self.assertIn("インストールしました", shown)  # in the chosen language from here on
        self.assertEqual(self.installed_language(), "ja")

        for options in ((), ("--lang", "ja"), ("--uninstall",)):  # never asked again
            status, shown = self.answer_installer("", *options)
            self.assertEqual(status, 0, shown)
            self.assertNotIn(". 日本語", shown)

    def test_return_picks_the_suggested_language(self):
        self.install()  # without a terminal there is no question
        suggested = self.installed_language()
        self.install("--uninstall")
        status, shown = self.answer_installer("\n")
        self.assertEqual(status, 0, shown)
        self.assertIn(". 日本語", shown)
        self.assertEqual(self.installed_language(), suggested)

    def test_settings_changed_during_the_question_are_kept(self):
        def add_shortcut():
            FakePhoneBox.settings["shortcuts"].append({"id": "new", "label": "New"})
            FakePhoneBox.settings_version += 1

        status, shown = self.answer_installer("\n", meanwhile=add_shortcut)
        self.assertEqual(status, 0, shown)
        self.assertIn("new", [item["id"] for item in FakePhoneBox.settings["shortcuts"]])
        self.assertEqual(self.page("voice")["id"], "voice")

    def test_control_c_at_the_question_changes_nothing(self):
        status, shown = self.answer_installer("\x03")
        self.assertNotEqual(status, 0)
        self.assertNotIn("Traceback", shown)
        self.assertEqual(FakePhoneBox.settings, EMPTY)
        self.assertFalse(os.path.exists(self.scripts))

    def test_builds_for_the_processor_of_this_mac(self):
        """Also when the installer itself runs as an Intel program on Apple silicon."""
        silicon = subprocess.run(["/usr/sbin/sysctl", "-n", "hw.optional.arm64"], capture_output=True, text=True)
        is_silicon = silicon.stdout.strip() == "1"
        can_run_intel = subprocess.run(["/usr/bin/arch", "-x86_64", "/usr/bin/true"], capture_output=True)
        installer = [os.path.join(ROOT, "install-claude-phonebox-voice"), "--lang", "en"]
        as_intel = ["/usr/bin/arch", "-x86_64"] if can_run_intel.returncode == 0 else []
        with tempfile.TemporaryDirectory() as tools:
            shutil.copy(self.swiftc, tools)  # without the app that another test has built
            environment = dict(os.environ, HOME=self.home.name, SWIFTC=os.path.join(tools, "swiftc"))
            command = [*as_intel, "/usr/bin/python3", *installer]
            result = subprocess.run(command, capture_output=True, text=True, env=environment)
        self.assertEqual(result.returncode, 0, result.stderr)
        app = os.path.join(self.scripts, "ClaudeListen.app/Contents/MacOS/ClaudeListen")
        built_for = subprocess.run(["/usr/bin/lipo", "-archs", app], capture_output=True, text=True).stdout
        self.assertEqual(built_for.strip(), "arm64" if is_silicon else "x86_64")

    def test_says_when_it_builds(self):
        building = "Building the voice app"
        self.assertIn(building, self.run_installer("--lang", "en").stdout)
        self.assertNotIn(building, self.run_installer().stdout)

    def test_failed_build_changes_nothing(self):
        self.install("--lang", "en")
        app = os.path.join(self.scripts, "ClaudeListen.app/Contents/MacOS/ClaudeListen")
        with open(app, "rb") as f:
            installed = f.read()
        settings = copy.deepcopy(FakePhoneBox.settings)
        with open(os.path.join(self.scripts, ".claude-listen-build"), "w") as f:
            f.write("an older version")
        # The compiler fails, or codesign fails because the program is a folder
        for commands, error in (
            ("echo broken code >&2; exit 1", "broken code"),
            ('mkdir "$output"', "Is a directory"),
        ):
            with self.subTest(commands):
                self.use_compiler(commands)
                result = self.run_installer("--lang", "ko")
                self.assertEqual(result.returncode, 1)
                self.assertIn(error, result.stderr)
                self.assertIn("Xcode Command Line Tools", result.stderr)
                self.assertNotIn("Traceback", result.stderr)
                with open(app, "rb") as f:
                    self.assertEqual(f.read(), installed)
                self.assertEqual(self.installed_language(), "en")
                self.assertEqual(FakePhoneBox.settings, settings)

    def test_next_steps_only_the_first_time(self):
        first = self.run_installer("--lang", "en").stdout
        self.assertIn("1. Start Claude Code", first)
        self.assertIn("2. Open the 'Claude Voice' page", first)
        self.assertNotIn("rebuilt", first)
        update = self.run_installer().stdout
        self.assertNotIn("1. Start Claude Code", update)
        self.assertIn("Installed. Open the 'Claude Voice' page", update)

    def test_warns_when_the_mac_cannot_recognize_the_language(self):
        # Stands in for the voice app, which would answer for this Mac
        self.use_compiler(
            """cat > "$output" << 'END'
#!/bin/sh
[ "$*" = "--can-recognize ja-JP" ] && echo no || echo yes
END
chmod +x "$output"
"""
        )
        for code, name in (("ja", "音声入力"), ("en", "Dictation")):
            result = self.run_installer("--lang", code)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(name in result.stdout, code == "ja", result.stdout)

    def test_changes_the_language_from_the_copy(self):
        """As the gear window does it. The app must stay the same, or macOS asks for the permissions again."""
        self.install("--lang", "en")
        app = os.path.join(self.scripts, "ClaudeListen.app")
        texts = os.path.join(app, "Contents", "Resources", "zh-Hans.lproj", "InfoPlist.strings")
        self.assertTrue(os.path.exists(texts))
        before = os.stat(app).st_ino
        copy = os.path.join(self.scripts, "claude-phonebox-voice", "install-claude-phonebox-voice")
        for option in ("--lang=ja", "--uninstall"):
            result = subprocess.run(
                ["/usr/bin/python3", copy, option],
                capture_output=True,
                text=True,
                env=dict(os.environ, HOME=self.home.name, SWIFTC="/usr/bin/false"),
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            if option == "--lang=ja":
                self.assertEqual(self.installed_language(), "ja")
                self.assertEqual(self.page("voice")["title"], "Claude 音声")
                self.assertEqual(os.stat(app).st_ino, before)
        self.assertEqual(os.listdir(self.scripts), [])

    def test_whole_life(self):
        self.install("--lang", "en")
        self.assertEqual(self.page("voice")["title"], "Claude Voice")
        self.assertNotIn("{{", json.dumps(FakePhoneBox.settings))
        first = copy.deepcopy(FakePhoneBox.settings)
        self.install()  # an update without changes
        self.assertEqual(FakePhoneBox.settings, first)

        # The user's layout, names and words survive an update and a language change
        self.page("voice")["widgets"][0]["w"] = 6
        self.page("claude")["title"] = "My page"
        self.page("voice")["title"] = "Claude Sprache"  # a default name of an earlier version
        with open(self.words_file, "w") as f:
            json.dump({"wake": ["computer"]}, f)
        self.install("--lang", "ja")
        self.assertEqual(self.page("voice")["title"], "Claude 音声")
        self.assertEqual(self.page("voice")["widgets"][0]["w"], 6)
        self.assertEqual(self.page("claude")["title"], "My page")
        self.install("--lang", "en")
        with open(self.words_file) as f:
            words = json.load(f)
        self.assertEqual(words["wake"], ["computer"])
        self.assertIn("corrections", words)  # settings missing from an older file are filled in

        for name in (".claude-voice-text", ".claude-voice-text.12.first", ".claude-voice-typing.12.first"):
            open(os.path.join(self.scripts, name), "w").close()  # left behind by the voice app
        self.install("--uninstall")
        self.assertEqual(FakePhoneBox.settings, EMPTY)
        self.assertEqual(os.listdir(self.scripts), [])

    def test_hides_our_shortcuts_from_the_grid(self):
        grid = {"id": "grid", "type": "shortcuts", "options": {"columns": 4}}
        chosen = {"id": "chosen", "type": "shortcuts", "options": {"ids": ["claude-listen", "mute"]}}
        all_chosen = {"id": "all", "type": "shortcuts", "options": {"ids": ["mute"]}}
        stack = {"id": "stack", "type": "stack", "options": {"widgets": [copy.deepcopy(grid)]}}
        FakePhoneBox.settings["pages"].append({"id": "deck", "widgets": [grid, chosen, all_chosen, stack]})
        before = copy.deepcopy(FakePhoneBox.settings)

        def shown():
            widgets = self.page("deck")["widgets"]
            self.assertEqual(widgets[1:3], [chosen, all_chosen])  # the user's own choices
            self.assertEqual(widgets[3]["options"]["widgets"][0], widgets[0])
            self.assertEqual(widgets[0]["options"]["columns"], 4)
            return widgets[0]["options"]["ids"]

        for _ in ("install", "update"):
            self.install("--lang", "en")
            self.assertEqual(shown(), ["mute"])
            # Hidden only: the pages still need them
            self.assertIn("claude-listen", [item["id"] for item in FakePhoneBox.settings["shortcuts"]])

        # A shortcut added later is shown after an update, and does not keep the grid from being restored
        for new in ("lock", "sleep"):
            for settings in (FakePhoneBox.settings, before):
                settings["shortcuts"].append({"id": new, "label": new})
            if new == "lock":
                self.install()
                self.assertEqual(shown(), ["mute", "lock"])
        self.install("--uninstall")
        self.assertEqual(FakePhoneBox.settings, before)

    def test_keeps_a_grid_the_user_changed_later(self):
        FakePhoneBox.settings["pages"].append({"id": "deck", "widgets": [{"id": "grid", "type": "shortcuts"}]})
        self.install("--lang", "en")
        self.page("deck")["widgets"][0]["options"] = {"ids": ["claude-listen"]}
        for command in ([], ["--uninstall"]):
            self.install(*command)
            self.assertEqual(self.page("deck")["widgets"][0]["options"], {"ids": ["claude-listen"]})

    def test_grid_is_restored_after_a_failed_update(self):
        FakePhoneBox.settings["pages"].append({"id": "deck", "widgets": [{"id": "grid", "type": "shortcuts"}]})
        self.install("--lang", "en")
        FakePhoneBox.settings["shortcuts"].append({"id": "lock", "label": "lock"})
        refuse = lambda handler: (handler.send_response(409), handler.end_headers())
        with mock.patch.object(FakePhoneBox, "do_PUT", refuse):
            self.assertNotEqual(self.run_installer().returncode, 0)
        self.install("--uninstall")
        self.assertFalse(self.page("deck")["widgets"][0].get("options"))

    def test_grid_without_other_shortcuts(self):
        """An empty choice would show all of them, so there is nothing to choose."""
        FakePhoneBox.settings["shortcuts"] = []
        FakePhoneBox.settings["pages"].append({"id": "deck", "widgets": [{"id": "grid", "type": "shortcuts"}]})
        self.install("--lang", "en")
        self.assertNotIn("options", self.page("deck")["widgets"][0])

    def test_update_removes_parts_of_earlier_versions(self):
        self.install("--lang", "en")
        old_script = os.path.join(self.scripts, "claude-front.sh")
        for command in ([], ["--uninstall"]):
            with self.subTest(command=command):
                FakePhoneBox.settings["shortcuts"].append({"id": "claude-front", "label": "To front"})
                open(old_script, "w").close()
                self.install(*command)
                self.assertNotIn("claude-front", [item["id"] for item in FakePhoneBox.settings["shortcuts"]])
                self.assertIn("mute", [item["id"] for item in FakePhoneBox.settings["shortcuts"]])
                self.assertFalse(os.path.exists(old_script))

    def test_broken_words_file_stops_before_any_change(self):
        self.install("--lang", "en")
        before = copy.deepcopy(FakePhoneBox.settings)
        with open(self.words_file + ".ja", "w") as f:
            f.write("{ broken")
        for _ in range(2):
            result = self.run_installer("--lang", "ja")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(self.words_file + ".ja", result.stderr)
        self.assertEqual(FakePhoneBox.settings, before)
        with open(self.words_file) as f:
            self.assertEqual(json.load(f)["wake"][0], "hey Claude")
        with open(self.words_file + ".ja") as f:
            self.assertEqual(f.read(), "{ broken")

    def test_broken_language_file_loses_no_words(self):
        self.install("--lang", "ja")
        self.install("--lang", "en")
        for name, wake in (("", "computer"), (".ja", "コンピューター")):
            with open(self.words_file + name, "w") as f:
                json.dump({"wake": [wake]}, f)
        with open(os.path.join(self.scripts, "claude-lang.json"), "w") as f:
            f.write("{ broken")
        self.install("--lang", "ja")
        for name, wake in (("", "コンピューター"), (".unknown", "computer")):
            with open(self.words_file + name) as f:
                self.assertEqual(json.load(f)["wake"], [wake])

        # When it happens again, the first backup stays
        with open(self.words_file + ".en", "w") as f:
            json.dump({"wake": ["jarvis"]}, f)
        with open(os.path.join(self.scripts, "claude-lang.json"), "w") as f:
            f.write("{ broken")
        self.install("--lang", "en")
        for name, wake in (("", "jarvis"), (".unknown", "computer"), (".unknown.2", "コンピューター")):
            with open(self.words_file + name) as f:
                self.assertEqual(json.load(f)["wake"], [wake])

        self.install("--uninstall")
        self.assertEqual([name for name in os.listdir(self.scripts) if "words" in name], [])

    def test_broken_language_file_without_words_of_the_new_language(self):
        self.install("--lang", "en")
        with open(self.words_file, "w") as f:
            json.dump({"wake": ["computer"]}, f)
        with open(os.path.join(self.scripts, "claude-lang.json"), "w") as f:
            f.write("{ broken")
        self.install("--lang", "ja")
        for name in ("", ".unknown"):  # still in use, and safe from later language changes
            with open(self.words_file + name) as f:
                self.assertEqual(json.load(f)["wake"], ["computer"])

    def test_page_without_the_chat_widget_is_still_ours(self):
        self.install("--lang", "en")
        voice = self.page("voice")
        voice["widgets"] = [widget for widget in voice["widgets"] if widget["id"] != "chat"]
        self.install()
        self.install("--uninstall")
        self.assertEqual(FakePhoneBox.settings, EMPTY)

    def test_stops_the_running_sync_script(self):
        self.install("--lang", "en")
        script = os.path.join(self.scripts, "claude-chat-sync.py")
        for option in ("--lang=en", "--uninstall"):
            with open(script, "w") as f:
                f.write("import time\ntime.sleep(60)\n")
            process = subprocess.Popen(["/usr/bin/python3", script])
            viewer = subprocess.Popen(["/usr/bin/tail", "-f", script], stdout=subprocess.DEVNULL)
            self.addCleanup(viewer.wait)
            self.addCleanup(viewer.kill)
            time.sleep(1)  # until it has started
            self.install(option)
            self.assertNotEqual(process.wait(timeout=5), 0)
            self.assertIsNone(viewer.poll())

    def test_keeps_unrelated_page_with_same_id(self):
        FakePhoneBox.settings["pages"].append({"id": "voice", "title": "Mine", "widgets": []})
        before = copy.deepcopy(FakePhoneBox.settings)
        self.assertNotEqual(self.run_installer("--lang", "en").returncode, 0)
        result = subprocess.run(
            [os.path.join(ROOT, "uninstall-claude-phonebox-voice")],
            cwd="/",
            env=dict(os.environ, HOME=self.home.name, SWIFTC=self.swiftc),
        )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(FakePhoneBox.settings, before)


if __name__ == "__main__":
    unittest.main()

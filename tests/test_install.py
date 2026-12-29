#!/usr/bin/python3
"""Install, update, switch language and uninstall against a fake PhoneBox in a temporary home folder.

Run: /usr/bin/python3 tests/test_install.py
"""
import copy
import http.server
import json
import os
import subprocess
import tempfile
import threading
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EMPTY = {"pages": [{"id": "home", "widgets": []}], "shortcuts": [{"id": "mute", "label": "Mute"}], "other": 1}


class FakePhoneBox(http.server.BaseHTTPRequestHandler):
    settings, version = None, 1

    def do_GET(self):
        self.send_response(200)
        self.send_header("X-Config-Version", str(FakePhoneBox.version))
        self.end_headers()
        self.wfile.write(json.dumps(FakePhoneBox.settings).encode())

    def do_PUT(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        current = self.headers["X-Config-Version"] == str(FakePhoneBox.version)
        if current:
            FakePhoneBox.settings = body
            FakePhoneBox.version += 1
        self.send_response(200 if current else 409)
        self.end_headers()

    def log_message(self, *args):
        pass


class Install(unittest.TestCase):
    def setUp(self):
        FakePhoneBox.settings = copy.deepcopy(EMPTY)
        self.server = http.server.HTTPServer(("127.0.0.1", 0), FakePhoneBox)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.home = tempfile.TemporaryDirectory()
        self.base = os.path.join(self.home.name, "Library/Application Support/PhoneBox")
        self.scripts = os.path.join(self.base, "scripts")
        os.makedirs(self.base)
        with open(os.path.join(self.base, "running-port"), "w") as f:
            f.write(str(self.server.server_port))

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.home.cleanup()

    def run_installer(self, *args):
        return subprocess.run(["/usr/bin/python3", os.path.join(ROOT, "install.py"), *args], capture_output=True, text=True,
                              env=dict(os.environ, HOME=self.home.name))

    def install(self, *args):
        r = self.run_installer(*args)
        self.assertEqual(r.returncode, 0, r.stderr)

    def page(self, pid):
        return next(p for p in FakePhoneBox.settings["pages"] if p["id"] == pid)

    def words(self):
        return os.path.join(self.scripts, "claude-voice-words.json")

    def test_whole_life(self):
        self.install("--lang", "en")
        self.assertEqual(self.page("voice")["title"], "Claude Voice")
        self.assertNotIn("{{", json.dumps(FakePhoneBox.settings))
        first = copy.deepcopy(FakePhoneBox.settings)
        self.install()
        self.assertEqual(FakePhoneBox.settings, first)

        # The user's layout, names and words survive an update and a language change
        self.page("voice")["widgets"][0]["w"] = 6
        self.page("claude")["title"] = "My page"
        with open(self.words(), "w") as f:
            json.dump({"wake": ["computer"]}, f)
        self.install("--lang", "ja")
        self.assertEqual(self.page("voice")["title"], "Claude 音声")
        self.assertEqual(self.page("voice")["widgets"][0]["w"], 6)
        self.assertEqual(self.page("claude")["title"], "My page")
        self.install("--lang", "en")
        with open(self.words()) as f:
            words = json.load(f)
        self.assertEqual(words["wake"], ["computer"])
        self.assertIn("corrections", words)  # settings missing from an older file are filled in

        self.install("--uninstall")
        self.assertEqual(FakePhoneBox.settings, EMPTY)
        self.assertEqual(os.listdir(self.scripts), [])

    def test_keeps_unrelated_page_with_same_id(self):
        FakePhoneBox.settings["pages"].append({"id": "voice", "title": "Mine", "widgets": []})
        before = copy.deepcopy(FakePhoneBox.settings)
        self.assertNotEqual(self.run_installer("--lang", "en").returncode, 0)
        self.install("--uninstall")
        self.assertEqual(FakePhoneBox.settings, before)


unittest.main()

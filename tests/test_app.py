#!/usr/bin/python3
"""Check parts of the voice app without a microphone or PhoneBox. The checks are in app/main.swift.

Run: /usr/bin/python3 tests/test_app.py
"""
import glob
import os
import subprocess
import tempfile
import threading
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Sends the signal to the test program only, never to a voice app that is running on this Mac
PKILL = """#!/bin/sh
[ "$2 $3" = "-x ClaudeListen" ] && kill "$1" "$TEST_PID"
"""


class App(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.app = os.path.join(cls.tmp.name, "check")
        sources = glob.glob(os.path.join(ROOT, "app", "*.swift"))
        sources.remove(os.path.join(ROOT, "app", "main.swift"))
        sources.append(os.path.join(ROOT, "tests", "app", "main.swift"))
        subprocess.run(["/usr/bin/swiftc", *sources, "-o", cls.app], check=True)
        pkill = os.path.join(cls.tmp.name, "pkill")
        with open(pkill, "w") as f:
            f.write(PKILL)
        os.chmod(pkill, 0o755)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def press(self, button, pid):
        path = self.tmp.name + ":" + os.environ["PATH"]
        return subprocess.run(
            ["/bin/sh", os.path.join(ROOT, "scripts", "claude-button.sh"), button],
            env=dict(os.environ, PATH=path, TEST_PID=str(pid)),
            timeout=20,
        ).returncode

    def test_decisions(self):
        result = subprocess.run([self.app], capture_output=True, text=True, timeout=20)
        self.assertEqual(result.stdout, "all ok\n")

    def test_buttons_reach_the_app(self):
        buttons = ["send", "discard", "again"]
        pipe = subprocess.PIPE
        with subprocess.Popen([self.app, "--buttons"], stdin=pipe, stdout=pipe, text=True) as app:
            # Ends a test that hangs or fails. Leaving the block would wait for the app forever
            stop = threading.Timer(60, app.kill)
            stop.start()
            try:
                self.check_buttons(app, buttons)
            finally:
                stop.cancel()
                app.kill()

    def check_buttons(self, app, buttons):
        self.assertEqual(app.stdout.readline(), "starting\n")
        for button in buttons:  # too early: ignored, and the app keeps running
            self.assertEqual(self.press(button, app.pid), 0)
        app.stdin.write("\n")
        app.stdin.flush()
        self.assertEqual(app.stdout.readline(), "ready\n")
        for button in buttons:
            self.press(button, app.pid)
            self.assertEqual(app.stdout.readline(), button + "\n")
        self.assertEqual(self.press("unknown", app.pid), 2)


if __name__ == "__main__":
    unittest.main()

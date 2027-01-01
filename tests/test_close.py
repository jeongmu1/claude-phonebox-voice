#!/usr/bin/python3
"""Check that claude-close.sh ends Claude and nothing else.

Run: /usr/bin/python3 tests/test_close.py
"""
import os
import signal
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Close(unittest.TestCase):
    def start(self, name):
        """A harmless process with this name."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        program = os.path.join(folder.name, name)
        os.symlink("/bin/sleep", program)
        process = subprocess.Popen([program, "60"])
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        return process

    def close(self, pid):
        script = os.path.join(ROOT, "scripts", "claude-close.sh")
        return subprocess.run(["/bin/sh", script, str(pid)], stderr=subprocess.DEVNULL, timeout=20).returncode

    def test_ends_claude(self):
        claude = self.start("claude")
        self.assertEqual(self.close(claude.pid), 0)
        self.assertEqual(claude.wait(10), -signal.SIGTERM)

    def test_leaves_other_programs_alone(self):
        other = self.start("claudette")
        self.assertEqual(self.close(other.pid), 3)
        self.assertIsNone(other.poll())

    def test_refuses_anything_but_one_process(self):
        for pid in ("", "-1", "abc", "1 2", "$$"):
            with self.subTest(pid):
                self.assertEqual(self.close(pid), 2)


if __name__ == "__main__":
    unittest.main()

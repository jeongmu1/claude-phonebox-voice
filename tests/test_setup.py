#!/usr/bin/python3
"""Check setup.sh with a stand-in for curl. Nothing is downloaded or installed.

Run: /usr/bin/python3 tests/test_setup.py
"""
import os
import subprocess
import tarfile
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Knows the latest version, and "downloads" a prepared archive for that version only.
# The attached file exists only when ATTACHED is 1. Every download that worked is written to the list.
CURL = """#!/bin/sh
for address; do :; done
case "$address" in
  */releases/latest) printf '%s' "$LATEST" ;;
  */releases/download/v1.2.3/claude-phonebox-voice.tar.gz)
    [ "$ATTACHED" = 1 ] || exit 22
    cp "$HERE/release.tar.gz" "$3"
    echo attached >> "$HERE/downloads" ;;
  */archive/refs/tags/v1.2.3.tar.gz)
    cp "$HERE/release.tar.gz" "$3"
    echo source >> "$HERE/downloads" ;;
  *) exit 22 ;;
esac
"""

INSTALLER = """#!/bin/sh
echo "folder: $(dirname "$0")"
echo "options: $*"
exit $INSTALLER_RESULT
"""


class Setup(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        self.temporary = os.path.join(self.folder, "tmp")
        os.mkdir(self.temporary)
        self.write("curl", CURL)
        installer = self.write("install-claude-phonebox-voice", INSTALLER)
        with tarfile.open(os.path.join(self.folder, "release.tar.gz"), "w:gz") as archive:
            archive.add(installer, "claude-phonebox-voice-1.2.3/install-claude-phonebox-voice")

    def write(self, name, text):
        path = os.path.join(self.folder, name)
        with open(path, "w") as f:
            f.write(text)
        os.chmod(path, 0o700)
        return path

    def run_setup(self, *options, latest="https://example.com/releases/tag/v1.2.3", result=0, cut=None, attached=True):
        """Pipe setup.sh into bash, as the README says. `cut` stops the download after that many characters."""
        with open(os.path.join(ROOT, "setup.sh")) as f:
            script = f.read()[:cut]
        environment = dict(
            os.environ,
            PATH=self.folder + ":" + os.environ["PATH"],
            TMPDIR=self.temporary,
            HERE=self.folder,
            LATEST=latest,
            ATTACHED=str(int(attached)),
            INSTALLER_RESULT=str(result),
        )
        command = ["/bin/bash", "-s", "--", *options]
        finished = subprocess.run(command, input=script, capture_output=True, text=True, env=environment)
        self.assertEqual(os.listdir(self.temporary), [])  # nothing is left behind
        return finished

    def test_runs_the_installer_of_the_latest_release(self):
        finished = self.run_setup("--lang", "ja")
        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertIn("claude-phonebox-voice v1.2.3", finished.stdout)
        self.assertIn("options: --lang ja\n", finished.stdout)

    def test_prefers_the_attached_file(self):
        for attached, expected in ((True, "attached\n"), (False, "source\n")):
            with self.subTest(attached=attached):
                finished = self.run_setup(attached=attached)
                self.assertEqual(finished.returncode, 0, finished.stderr)
                self.assertIn("options:", finished.stdout)
                downloads = os.path.join(self.folder, "downloads")
                with open(downloads) as f:
                    self.assertEqual(f.read(), expected)
                os.remove(downloads)

    def test_works_without_options(self):
        self.assertIn("options: \n", self.run_setup().stdout)

    def test_reports_problems(self):
        self.assertEqual(self.run_setup(result=3).returncode, 3)
        for latest in ("https://example.com/releases", "https://example.com/releases/tag/v9"):
            finished = self.run_setup(latest=latest)
            self.assertEqual(finished.returncode, 1)
            self.assertIn("Error:", finished.stderr)
            self.assertNotIn("options:", finished.stdout)

    def test_runs_nothing_when_cut_off(self):
        with open(os.path.join(ROOT, "setup.sh")) as f:
            script = f.read().rstrip("\n")
        last_line = script.rindex("\n") + 1
        # Every place in the last line counts: a cut after "main" would lose --uninstall and install instead
        for cut in (len(script) // 2, *range(last_line, len(script))):
            with self.subTest(end=script[last_line:cut]):
                self.assertNotIn("options:", self.run_setup("--uninstall", cut=cut).stdout)


if __name__ == "__main__":
    unittest.main()

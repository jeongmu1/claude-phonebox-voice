#!/usr/bin/python3
"""Resize the phone pages in every language in headless Chrome. Skipped without Chrome.

The checks themselves are in pages.js. Run: /usr/bin/python3 tests/test_pages.py
"""
import html
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from importlib.machinery import SourceFileLoader

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

# The installer has no .py extension, so a normal import does not work
install = SourceFileLoader("install", os.path.join(ROOT, "install-claude-phonebox-voice")).load_module()

# A stand-in for what PhoneBox gives a Custom HTML widget. pages.js uses H, calls, errors and show
FRAME = """<!doctype html>
<meta charset=utf-8>
<style>
  html, body { margin: 0; height: 100%; overflow: hidden; background: #15181d; color: #ddd }
</style>
<script>
  var H = {};  // event name -> calls all handlers of the page
  var handlers = {};
  var calls = [];  // shortcuts the page has run
  var errors = [];
  addEventListener("error", function (event) { errors.push(event.message); });
  phonebox = {
    on: function (name, handler) {
      (handlers[name] = handlers[name] || []).push(handler);
      H[name] = function (data) { handlers[name].forEach(function (handle) { handle(data); }); };
    },
    run: function () { calls.push([].slice.call(arguments)); }
  };

  // Headless Chrome may not report visibility in time on slow machines, so the test reports it itself
  var show;
  IntersectionObserver = function (callback) {
    show = function (ratio) { callback([{ intersectionRatio: ratio }]); };
    this.observe = function () {};
  };
</script>"""


def temporary_folder():
    """Chrome may still write to its profile while the folder is deleted. Python 3.10+ can ignore that."""
    if sys.version_info >= (3, 10):
        return tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    return tempfile.TemporaryDirectory()


def build_test_page():
    """One HTML page that holds all phone pages in all languages, and the script that checks them."""
    pages = {
        code: {
            "chat": FRAME + install.html("chat.html", lang)["html"],
            "voice-chat": FRAME + install.html("chat.html", lang, voice=True)["html"],
            "listen": FRAME + install.html("listen.html", lang)["html"],
        }
        for code, lang in install.languages().items()
    }
    pages_json = json.dumps(pages).replace("</", "<\\/")  # a closing tag would end the script early
    with open(os.path.join(ROOT, "tests", "pages.js"), encoding="utf-8") as f:
        script = f.read().replace("__PAGES__", pages_json)
    return "<!doctype html><meta charset=utf-8><body><script>" + script + "</script>"


@unittest.skipUnless(os.path.exists(CHROME), "needs Google Chrome")
class Pages(unittest.TestCase):
    def test_resizing(self):
        with temporary_folder() as tmp:
            path = os.path.join(tmp, "test.html")
            with open(path, "w", encoding="utf-8") as f:
                f.write(build_test_page())
            result = subprocess.run(
                [
                    CHROME,
                    "--headless=new",
                    "--disable-gpu",
                    "--no-first-run",
                    "--user-data-dir=" + os.path.join(tmp, "chrome"),
                    "--window-size=1300,900",
                    "--virtual-time-budget=3000000",
                    "--dump-dom",
                    "file://" + path,
                ],
                capture_output=True,
                text=True,
                timeout=240,
            )
        report = re.search(r'<pre id="r">(.*?)</pre>', result.stdout, re.S)
        self.assertTrue(report, result.stderr[-1000:])
        self.assertRegex(html.unescape(report.group(1)), r"^checks [1-9]\d+\nall ok$")


if __name__ == "__main__":
    unittest.main()

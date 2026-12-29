#!/usr/bin/python3
"""Resize the phone pages in every language in headless Chrome. Skipped without Chrome. Run: /usr/bin/python3 tests/test_pages.py"""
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
install = SourceFileLoader("install", os.path.join(ROOT, "install-claude-phonebox-voice")).load_module()

# A stand-in for what PhoneBox gives a Custom HTML widget
FRAME = """<!doctype html><meta charset=utf-8><style>html,body{margin:0;height:100%;overflow:hidden;background:#15181d;color:#ddd}</style><script>
var H={},calls=[];phonebox={on:function(k,f){H[k]=f},run:function(){calls.push([].slice.call(arguments))}};
// Headless Chrome may not report visibility in time on slow machines, so the test reports it itself
var show;IntersectionObserver=function(f){show=function(r){f([{intersectionRatio:r}])};this.observe=function(){}};
</script>"""


@unittest.skipUnless(os.path.exists(CHROME), "needs Google Chrome")
class Pages(unittest.TestCase):
    def test_resizing(self):
        pages = {code: {"chat": FRAME + install.html("chat.html", lang)["html"],
                        "voice-chat": FRAME + install.html("chat.html", lang, voice=True)["html"],
                        "listen": FRAME + install.html("listen.html", lang)["html"]} for code, lang in install.languages().items()}
        with open(os.path.join(ROOT, "tests", "pages.js"), encoding="utf-8") as f:
            script = f.read().replace("__PAGES__", json.dumps(pages).replace("</", "<\\/"))
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) if sys.version_info >= (3, 10) else tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "test.html")
            with open(path, "w", encoding="utf-8") as f:
                f.write("<!doctype html><meta charset=utf-8><body><script>" + script + "</script>")
            r = subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-first-run", "--user-data-dir=" + os.path.join(tmp, "chrome"),
                                "--window-size=1300,900", "--virtual-time-budget=900000", "--dump-dom", "file://" + path],
                               capture_output=True, text=True, timeout=240)
        found = re.search(r'<pre id="r">(.*?)</pre>', r.stdout, re.S)
        self.assertTrue(found, r.stderr[-1000:])
        self.assertRegex(html.unescape(found.group(1)), r"^checks \d+\nall ok$")


if __name__ == "__main__":
    unittest.main()

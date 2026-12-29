#!/usr/bin/python3
"""Install or remove the Claude chat and voice pages in PhoneBox.

Install:   /usr/bin/python3 install.py [--lang en|ko|ja]
Uninstall: /usr/bin/python3 install.py --uninstall

Run it again to update. Page layout and wake words are kept.
Without --lang it uses the installed language, then the Mac language, then English.
"""
import argparse
import glob
import hashlib
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.expanduser("~/Library/Application Support/PhoneBox")
DEST = os.path.join(BASE, "scripts")
WORDS, LANG = "claude-voice-words.json", "claude-lang.json"
BUILT = ".claude-listen-build"  # fingerprint of the sources the installed app was built from
SCRIPTS = ["claude-chat-sync.py", "claude-front.sh", "claude-target.sh", "claude-send.sh", "claude-listen.sh", "claude-learn.py", "claude-words.py"]
TESTED = "0.13"  # PhoneBox versions this was tested with. Its settings API can change between versions
STATE = [".claude-voice-target", ".claude-voice-text", ".claude-voice-on", ".claude-voice-log", ".claude-volume", "claude-voice-learned.json", ".claude-chat-sync.lock", BUILT]


def read(*path):
    with open(os.path.join(*path), encoding="utf-8") as f:
        return f.read()


def languages():
    """Load every file in lang/. Adding a file there adds a language."""
    names = sorted(n for n in os.listdir(os.path.join(HERE, "lang")) if n.endswith(".json"))
    return {n[:-5]: json.loads(read(HERE, "lang", n)) for n in names}


def installed():
    if os.path.exists(os.path.join(DEST, LANG)):
        return json.loads(read(DEST, LANG))["lang"]
    return None


def system_language():
    out = subprocess.run(["/usr/bin/defaults", "read", "-g", "AppleLanguages"], capture_output=True, text=True).stdout
    found = re.search(r"[a-z]{2,3}", out)
    return found.group(0) if found else "en"


def fill(text, values):
    """Replace {{name}} with page text. It lands in both HTML and JS strings, so reject characters that break either."""
    def one(m):
        value = values[m.group(1)]
        if re.search(r"['\\\\<&\n]", value):
            raise ValueError("page text %r must not contain ' \\\\ < & or a line break" % m.group(1))
        return value
    return re.sub(r"\{\{(\w+)\}\}", one, text)


def request(body=None, version=None, path="settings"):
    url = "http://127.0.0.1:%d/api/%s" % (int(read(BASE, "running-port")), path)
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode()
    headers = {"Content-Type": "application/json"}
    if version:
        headers["X-Config-Version"] = version
    req = urllib.request.Request(url, data, headers, method="PUT" if data else "GET")
    with urllib.request.urlopen(req, timeout=10) as r:
        return r.read(), r.headers.get("X-Config-Version")


def shortcut(sid, label, icon, script, tail="", value=False):
    s = {"id": sid, "label": label, "icon": icon, "color": "#d97757",
         "cmd": "/usr/bin/python3" if script.endswith(".py") else "/bin/sh",
         "args": '"%s"%s' % (os.path.join(DEST, script), tail),
         "toggle": False, "subPageHold": False, "folderKeepOpen": False}
    if value:
        s["value"] = {"min": 1, "max": 999999, "step": 1}
    return s


def shortcuts(lang):
    n = lang["names"]
    return [
        shortcut("claude-chat-sync", n["claude-chat-sync"], "🔄", "claude-chat-sync.py"),
        shortcut("claude-voice-toggle", n["claude-voice-toggle"], "🔊", "claude-chat-sync.py", " --voice"),
        shortcut("claude-front", n["claude-front"], "🖥️", "claude-front.sh", " {value}", True),
        shortcut("claude-target", n["claude-target"], "🎯", "claude-target.sh", " {value}", True),
        shortcut("claude-send", n["claude-send"], "💬", "claude-send.sh", " {value}", True),
        shortcut("claude-learn-toggle", n["claude-learn-toggle"], "📖", "claude-learn.py", " --toggle"),
        shortcut("claude-words", n["claude-words"], "⚙️", "claude-words.py"),
        shortcut("claude-listen", n["claude-listen"], "🎙️", "claude-listen.sh"),
    ]


def widget(wid, kind, x, y, w, h, options):
    return {"id": wid, "type": kind, "x": x, "y": y, "w": w, "h": h, "options": options}


def html(name, lang, voice=False):
    values = dict(lang["page"], voice="true" if voice else "false")
    # Shown until the sync script reports the user's own words
    values.update({k: lang["words"][w][0] for k, w in (("wake", "wake"), ("end", "send_after_pause"), ("cancel", "cancel"))})
    return {"html": fill(read(HERE, "pages", name), values), "url": "", "transparent": False, "swipe": True}


def pages(lang):
    quotas = {"providers": ["claude"], "layout": "cards", "sessionDetails": False, "showRemaining": False,
              "rotate": False, "pageSize": 1, "rotateInterval": 8}
    media = {"source": "auto", "align": "start", "artworkFit": "fill", "showVolume": True}
    return [
        {"id": "claude", "title": lang["names"]["claude"], "icon": "✳️", "enabled": True, "widgets": [
            widget("chat", "html", 0, 0, 8, 6, html("chat.html", lang)),
            widget("quotas", "quotas", 8, 0, 4, 3, quotas),
            widget("media", "media", 8, 3, 4, 3, media)]},
        {"id": "voice", "title": lang["names"]["voice"], "icon": "🎙️", "enabled": True, "widgets": [
            widget("chat", "html", 0, 0, 8, 6, html("chat.html", lang, voice=True)),
            widget("quotas", "quotas", 8, 0, 4, 3, quotas),
            widget("listen", "html", 8, 3, 4, 3, html("listen.html", lang))]},
    ]


def ours(page):
    """Whether this tool made the page, so an unrelated page with the same id is never overwritten or removed."""
    return any(w.get("type") == "html" and "claude-chat-sync" in (w.get("options") or {}).get("html", "")
               for w in page.get("widgets", []))


def merge(settings, lang, known):
    def rename(item, key, new):  # translate default names only, keep names the user changed
        if item.get(key) in {k["names"][item["id"]] for k in known}:
            item[key] = new

    have = {s["id"]: s for s in settings["shortcuts"]}
    for s in shortcuts(lang):
        if s["id"] in have:
            have[s["id"]].update(cmd=s["cmd"], args=s["args"])
            rename(have[s["id"]], "label", s["label"])
        else:
            settings["shortcuts"].append(s)
    for new in pages(lang):
        old = next((p for p in settings["pages"] if p["id"] == new["id"]), None)
        if old is None:
            settings["pages"].append(new)
            continue
        if not ours(old):
            sys.exit(lang["install"]["page_taken"].format(new["id"]))
        rename(old, "title", new["title"])
        for w in new["widgets"]:  # keep the layout, replace only the widget code
            for o in old["widgets"]:
                if w["type"] == "html" and o["id"] == w["id"] and o["type"] == "html":
                    o["options"]["html"] = w["options"]["html"]


def remove(settings, lang):
    ids = {s["id"] for s in shortcuts(lang)}
    settings["shortcuts"] = [s for s in settings["shortcuts"] if s["id"] not in ids]
    settings["pages"] = [p for p in settings["pages"] if not (p["id"] in ("claude", "voice") and ours(p))]


def write_json(path, value):
    with open(path, "w", encoding="utf-8") as f:
        f.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def save_language(lang, before):
    """Write the language and wake word files. Switching languages stores the current words and restores them on return."""
    words = os.path.join(DEST, WORDS)
    if before and before != lang["lang"] and os.path.exists(words):
        os.replace(words, words + "." + before)
    if not os.path.exists(words):
        kept = words + "." + lang["lang"]
        if os.path.exists(kept):
            os.replace(kept, words)
        else:
            write_json(words, lang["words"])
    mine = json.loads(read(words))
    if set(lang["words"]) - set(mine):  # settings added in a newer version
        write_json(words, dict(lang["words"], **mine))
    shutil.copy(os.path.join(HERE, "lang", lang["lang"] + ".json"), os.path.join(DEST, LANG))


def build(lang):
    """Build the voice app on this Mac. macOS asks for permissions again after a rebuild, so skip it if nothing changed."""
    app, stamp = os.path.join(DEST, "ClaudeListen.app"), os.path.join(DEST, BUILT)
    sources = sorted(glob.glob(os.path.join(HERE, "app", "*.swift")))
    with open(os.path.join(HERE, "app", "Info.plist"), "rb") as f:
        info = plistlib.dumps(dict(plistlib.load(f), **lang["plist"]))
    want = hashlib.sha256(info + "".join(read(p) for p in sources).encode()).hexdigest()
    if os.path.isdir(app) and os.path.exists(stamp) and read(stamp) == want:
        return False
    with tempfile.TemporaryDirectory() as tmp:
        made = os.path.join(tmp, "ClaudeListen.app")
        os.makedirs(os.path.join(made, "Contents", "MacOS"))
        with open(os.path.join(made, "Contents", "Info.plist"), "wb") as f:
            f.write(info)
        subprocess.run(["/usr/bin/swiftc", "-O", *sources, "-o", os.path.join(made, "Contents", "MacOS", "ClaudeListen")], check=True)
        subprocess.run(["/usr/bin/codesign", "--force", "-s", "-", made], check=True)
        shutil.rmtree(app, ignore_errors=True)
        shutil.move(made, app)
    with open(stamp, "w") as f:
        f.write(want)
    return True


def main():
    known = languages()
    parser = argparse.ArgumentParser(description="Claude Code chat and voice pages for PhoneBox")
    parser.add_argument("--lang", choices=sorted(known))
    parser.add_argument("--uninstall", action="store_true")
    parser.add_argument("--any-version", action="store_true", help="install on a PhoneBox version that has not been tested")
    args = parser.parse_args()
    before = installed()
    lang = known.get(args.lang or before or system_language()) or known["en"]
    say = lang["install"]
    if sys.platform != "darwin":
        sys.exit(say["mac_only"])
    try:
        phonebox = str(json.loads(request(path="info")[0]).get("version"))
        raw, version = request()
    except (OSError, ValueError):
        sys.exit(say["no_phonebox"])
    if not (args.uninstall or args.any_version or phonebox.startswith(TESTED + ".")):
        sys.exit(say["untested"].format(TESTED, phonebox))
    settings = json.loads(raw)
    if args.uninstall:
        remove(settings, lang)
    else:
        merge(settings, lang, known.values())
    built = False
    if not args.uninstall:
        os.makedirs(DEST, mode=0o700, exist_ok=True)
        built = build(lang)
        for name in SCRIPTS:
            shutil.copy(os.path.join(HERE, "scripts", name), DEST)
            os.chmod(os.path.join(DEST, name), 0o700)
        save_language(lang, before)
    if settings != json.loads(raw):
        backup = os.path.join(BASE, "settings-backup-%s.json" % time.strftime("%Y%m%d-%H%M%S"))
        with open(os.open(backup, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:
            f.write(raw)
        try:
            request(settings, version)
        except urllib.error.HTTPError as e:
            sys.exit(say["save_fail"].format(e.code))
        print(say["backup"].format(backup))
    if args.uninstall:
        for name in SCRIPTS + STATE + [WORDS, LANG] + [WORDS + "." + k for k in known]:
            if os.path.exists(os.path.join(DEST, name)):
                os.remove(os.path.join(DEST, name))
        shutil.rmtree(os.path.join(DEST, "ClaudeListen.app"), ignore_errors=True)
        print(say["removed"])
        return
    print(say["installed"].format(lang["names"]["voice"]))
    if built:
        print(say["rebuilt"])


if __name__ == "__main__":
    main()

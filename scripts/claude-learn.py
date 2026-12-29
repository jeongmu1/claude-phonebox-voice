#!/usr/bin/python3
"""Finds unusual words the user often uses with Claude, as hints for the speech recognizer.

It reads recent Claude session logs that are already on this Mac and writes only the chosen words to
claude-voice-learned.json. Speech is often misheard, so a word counts only if Claude wrote it too.
The list is rebuilt every time: words that are no longer used disappear by themselves.

--toggle turns learning on or off and deletes the learned words when off. --show only prints the words.
"""
import collections
import glob
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LOGS = os.path.expanduser("~/.claude/projects/*/*.jsonl")
DAYS, MAX_BYTES, MAX_WORDS = 30, 80_000_000, 30
MIN_USER, MIN_CLAUDE = 3, 3  # separate messages
SECRET = re.compile(r"(?i)password|passwd|secret|token|api[_ -]?key|private key|credential|비밀번호|비번|암호|토큰|인증번호|パスワード|暗証番号|トークン|認証コード|contraseña|mot de passe|passwort|senha|密码|令牌|验证码")
NOISE = re.compile(r"```.*?(?:```|$)|<pasted_content.*?(?:</pasted_content[^>]*>|$)|https?://\S+|\S+@\S+|\S*[/\\]\S*|\S*\d\S*", re.S)
LATIN = "A-Za-zÀ-ÖØ-öø-ÿ"
WORD = re.compile(r"[%s][%s+#-]{2,23}(?![%s])|" % (LATIN, LATIN, LATIN) + r"[가-힣]{2,12}|[ァ-ヴー]{3,20}")
PARTICLE = re.compile(r"(?:에서는|으로는|이라고|에서|으로|이랑|한테|부터|까지|처럼|보다|라고|은|는|이|가|을|를|에|의|로|와|과|도|만|랑)$")
KOREAN_VERB = re.compile(r"(?:다|요|해|줘|고|면|서|게|네|까|냐|함|됨|임|음|한|된|할|될|하는|되는|했|됐|봐|라|자|죠|든|던|니|데)$")


def load(name):
    try:
        with open(os.path.join(HERE, name), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save(path, value):
    with open(os.open(path + ".new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
    os.replace(path + ".new", path)


def words_in(text):
    """Distinct words of one message, without code, addresses, paths and numbers."""
    if SECRET.search(text):
        return set()
    out = set()
    for w in WORD.findall(NOISE.sub(" ", text)):
        if "가" <= w[0] <= "힣":
            stem = PARTICLE.sub("", w)
            w = stem if len(stem) >= 2 else w
            if KOREAN_VERB.search(w):
                continue
        out.add(w)
    return out


def messages(path):
    """Yields (who, text) for what the user typed or said and what Claude answered."""
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                x = json.loads(line)
                if x.get("isSidechain") or x.get("isMeta"):
                    continue
                kind, origin = x.get("type"), (x.get("origin") or {}).get("kind", "human")
                content = (x.get("message") or {}).get("content")
                if kind == "attachment" and x["attachment"].get("type") == "queued_command":
                    kind, content = "user", x["attachment"].get("prompt")
                    origin = (x["attachment"].get("origin") or {}).get("kind", "human")
                if isinstance(content, list):
                    content = "\n".join(b.get("text", "") for b in content if b.get("type") == "text")
                if not isinstance(content, str) or not content.strip():
                    continue
                if kind == "assistant":
                    yield "claude", content
                elif kind == "user" and origin == "human" and not content.startswith("<") and len(content) <= 1000:
                    yield "user", content
            except (ValueError, AttributeError, TypeError, KeyError):
                continue


def unusual(words, language="en"):
    """Drops words the macOS spelling dictionaries for English and the user's language know. The recognizer already knows those."""
    script = """ObjC.import('AppKit'); function run(a) { const c = $.NSSpellChecker.sharedSpellChecker, out = [];
      for (const w of JSON.parse(a[0])) { const ls = /[가-힣]/.test(w) ? ['ko'] : /[ァ-ヴ]/.test(w) ? [] : ['en', a[1]];
        if (ls.every(l => c.checkSpellingOfStringStartingAtLanguageWrapInSpellDocumentWithTagWordCount(w, 0, l, false, 0, null).length > 0)) out.push(w); }
      return JSON.stringify(out); }"""
    r = subprocess.run(["/usr/bin/osascript", "-l", "JavaScript", "-e", script, json.dumps(words), {"pt": "pt_BR"}.get(language, language)], capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        return []  # learn nothing rather than the wrong thing
    unknown = set(json.loads(r.stdout))
    try:
        with open("/usr/share/dict/words", encoding="utf-8") as f:
            common = {w.strip().lower() for w in f}
    except OSError:
        return [w for w in words if w in unknown]
    # The spelling dictionary accepts many product names, so also keep names with capitals that are not plain English.
    # Other languages have no such word list and German capitalizes every noun, so there only names like GitHub count
    european = language in ("de", "es", "fr", "pt")
    return [w for w in words if w in unknown or (w.isascii() and w.lower() not in common and (w[1:] if european else w) != (w[1:] if european else w).lower())]


def choose(logs, words, language="en"):
    used = {"user": collections.Counter(), "claude": collections.Counter()}
    spelling = collections.defaultdict(collections.Counter)
    for path in logs:
        for who, text in messages(path):
            found = words_in(text)
            used[who].update({w.lower() for w in found})
            if who == "claude":  # prefer Claude's spelling, such as GitHub over github
                for w in found:
                    spelling[w.lower()][w] += 1
    skip = {"".join(w.lower().split()) for k in ("wake", "send_after_pause", "send_now", "cancel", "vocabulary", "never_learn") for w in words.get(k) or []}
    skip |= {"".join(w.lower().split()) for pair in (words.get("corrections") or {}).items() for w in pair}
    ranked = [w for w, n in used["user"].most_common() if n >= MIN_USER and used["claude"][w] >= MIN_CLAUDE and w not in skip]
    return unusual([spelling[w].most_common(1)[0][0] for w in ranked[:300]], language)[:MAX_WORDS]


def main():
    words = load("claude-voice-words.json")
    out = os.path.join(HERE, "claude-voice-learned.json")
    if sys.argv[1:] == ["--toggle"]:
        if not words:
            sys.exit("cannot read claude-voice-words.json")  # never overwrite a file the user is fixing
        words["learn"] = words.get("learn") is False
        save(os.path.join(HERE, "claude-voice-words.json"), words)
    if words.get("learn") is False:
        if os.path.exists(out):
            os.remove(out)
        return
    logs, size = [], 0
    for path in sorted(glob.glob(LOGS), key=os.path.getmtime, reverse=True):
        size += os.path.getsize(path)
        if time.time() - os.path.getmtime(path) > DAYS * 86400 or (size > MAX_BYTES and logs):
            break
        logs.append(path)
    chosen = choose(logs, words, load("claude-lang.json").get("lang", "en"))
    if sys.argv[1:] == ["--show"]:
        print("\n".join(chosen))
        return
    save(out, {"words": chosen})


if __name__ == "__main__":
    main()

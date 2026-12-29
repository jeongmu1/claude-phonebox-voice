#!/usr/bin/python3
"""Checks Claude session logs (~/.claude/projects) every second and passes them to the PhoneBox chat widget.

The chat widget starts it through the PhoneBox shortcut claude-chat-sync. It is not a login item.
Only one copy runs. It exits when the phone is gone for 2 minutes or PhoneBox stops.
It talks only to PhoneBox on this computer (127.0.0.1). To stop it: pkill -f claude-chat-sync.py
"""
import fcntl
import glob
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

BASE = os.path.expanduser("~/Library/Application Support/PhoneBox")
MAX_SESSIONS, MAX_ITEMS, MAX_CHARS, MAX_TOTAL = 5, 80, 4000, 20000
PHONE_GONE, AGENT_GONE, BEAT = 120, 30, 15
with open(os.path.join(BASE, "scripts", "claude-lang.json"), encoding="utf-8") as f:
    LANG = json.load(f)
TEXT = LANG["sync"]
HIDDEN = TEXT["hidden"]


def call(path, body=None):
    with open(os.path.join(BASE, "running-port")) as f:
        port = int(f.read().strip())
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode()
    req = urllib.request.Request("http://127.0.0.1:%d/api%s" % (port, path), data, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=5) as r:
        raw = r.read()
    return json.loads(raw) if raw else None


VOICE = os.path.join(BASE, "scripts", ".claude-voice-on")


SECRETS = [
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(-----END [A-Z ]*PRIVATE KEY-----|$)", re.S), HIDDEN),
    (re.compile(r"\b(sk-[\w-]{16,}|gh[pousr]_\w{20,}|github_pat_\w{20,}|xox[abposr]-[\w-]{10,}|AKIA[0-9A-Z]{16}|AIza[\w-]{30,}|ntn_\w{20,}|glpat-[\w-]{16,}|eyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]*)"), HIDDEN),
    (re.compile(r"(?i)\b(authorization\s*:\s*)?(bearer|basic)\s+[\w.~+/=-]{12,}"), HIDDEN),
    (re.compile(r"(?i)(://[^/\s:@]+:)[^@\s/]+(@)"), r"\1" + HIDDEN + r"\2"),
    (re.compile(r"(?i)((?:password|passwd|pwd|secret|token|api[_-]?key|access[_-]?key|비밀번호|비번|암호|토큰|인증번호|パスワード|暗証番号|トークン|認証コード|contraseña|mot de passe|passwort|senha|密码|令牌|验证码)[\"'`]?\s*(?:=|:|：|은|는|は|是|\b(?:is|es|est|ist|é)\b)\s*[\"'`]?)(?=[^\s\"'`]*[\d!@#$%^&*])[^\s\"'`,]{4,}"), r"\1" + HIDDEN),
]


def mask(text):
    """Hide text that looks like a password or token before it reaches the phone. Pattern based, so not perfect."""
    for rule, to in SECRETS:
        text = rule.sub(to, text)
    return text


def spoken(text):
    """Drop code, tables and Markdown symbols so the text can be read aloud."""
    text = re.sub(r"```.*?(```|$)", TEXT["code"], text, flags=re.S)
    text = re.sub(r"^\s*\|.*$", "", text, flags=re.M)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"https?://\S+", TEXT["link"], text)
    text = re.sub(r"^\s*(#{1,6}|[-*+]|>)\s+", "", text, flags=re.M)
    text = re.sub(r"[*`_]{1,3}", "", text)
    for word, to in LANG["speak_replace"]:  # keep the spoken answer from triggering the wake word
        text = re.sub(word, to, text, flags=re.I)
    text = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", text)  # 1,000 can be read as "one, zero zero zero"
    text = re.sub(r"\s*\n\s*", "\n", text).strip()
    if len(text) <= 700:
        return text
    space = text.rfind(" ", 600, 700)  # languages without spaces are cut by length
    return text[:space if space > 0 else 700] + TEXT["more"]


def arg(name, inp):
    """Short note shown next to a tool name. Full commands and output are never sent."""
    inp = inp if isinstance(inp, dict) else {}
    for k in ("description", "file_path", "pattern", "query", "skill", "url", "path"):
        v = inp.get(k)
        if isinstance(v, str) and v:
            return (os.path.basename(v) if k in ("file_path", "path") else v)[:90]
    return ""


class Transcript:
    """Reads only new lines of a session log (jsonl) and keeps them in terminal order."""

    def __init__(self, sid):
        found = glob.glob(os.path.expanduser("~/.claude/projects/*/%s.jsonl" % glob.escape(sid)))
        self.path = max(found, key=os.path.getmtime) if found else None
        self.pos, self.rest, self.seq = 0, b"", 0
        self.items, self.tools, self.queue = [], {}, []
        self.asked, self.answer, self.done = "", "", None

    def add(self, kind, text, extra=None):
        self.seq += 1
        item = {"i": self.seq, "k": kind, "t": mask(text)}
        if extra:
            item["d"] = mask(extra)
        self.items = (self.items + [item])[-MAX_ITEMS:]
        return item

    def line(self, x):
        kind = x.get("type")
        if x.get("isSidechain") or x.get("isMeta"):
            return
        if kind == "queue-operation":
            op, text = x.get("operation"), x.get("content")
            if op == "enqueue":
                self.queue.append(text or "")
            elif op == "dequeue" and self.queue:
                self.queue.pop(0)
            elif op == "remove" and text in self.queue:
                self.queue.remove(text)
            elif op == "popAll":
                self.queue = []
        elif kind == "system" and x.get("subtype") == "turn_duration":
            self.done, self.answer = self.answer, ""
        elif kind == "attachment":
            a = x.get("attachment") or {}
            if a.get("type") == "queued_command":
                self.user(a.get("prompt"), a.get("origin"), x.get("timestamp"))
        elif kind == "user":
            content = (x.get("message") or {}).get("content")
            if isinstance(content, list):
                for b in content:
                    if b.get("type") == "tool_result" and b.get("tool_use_id") in self.tools:
                        self.tools.pop(b["tool_use_id"])["s"] = "err" if b.get("is_error") else "ok"
            self.user(content, x.get("origin"), x.get("timestamp"))
        elif kind == "assistant":
            for b in (x.get("message") or {}).get("content") or []:
                if b.get("type") == "text" and b.get("text", "").strip():
                    text = b["text"].strip()
                    self.answer = mask(text)
                    self.add("a", text if len(text) <= MAX_CHARS else text[:MAX_CHARS] + "\n\n" + TEXT["cut"])
                elif b.get("type") == "tool_use":
                    item = self.add("t", b.get("name") or "?", arg(b.get("name"), b.get("input")))
                    item["s"] = "run"
                    self.tools[b.get("id")] = item

    def user(self, content, origin, at):
        if isinstance(content, list):
            content = "\n".join(b.get("text", "") for b in content if b.get("type") == "text")
        text = (content or "").strip()
        if text and (origin or {}).get("kind", "human") == "human" and not text.startswith("<"):
            self.add("u", text[:MAX_CHARS])
            self.asked = at or self.asked

    def read(self):
        if not self.path:
            return
        size = os.path.getsize(self.path)
        if size < self.pos:
            self.__init__(os.path.basename(self.path)[:-6])
        if size == self.pos:
            return
        with open(self.path, "rb") as f:
            f.seek(self.pos)
            data = self.rest + f.read()
            self.pos = f.tell()
        lines = data.split(b"\n")
        self.rest = lines.pop()
        for raw in lines:
            try:
                self.line(json.loads(raw))
            except (ValueError, AttributeError, TypeError):
                continue

    def view(self):
        out, size = [], 0
        for item in reversed(self.items):
            size += len(item["t"]) + 60
            if size > MAX_TOTAL and out:
                break
            out.insert(0, item)
        return {"items": out, "queue": [mask(q)[:300] for q in self.queue if q and not q.startswith("<")]}


def main_words():
    """The words the user has to say, for the guide on the phone."""
    try:
        with open(os.path.join(BASE, "scripts", "claude-voice-words.json"), encoding="utf-8") as f:
            mine = json.load(f)
    except (OSError, ValueError):
        mine = {}
    return {name: (mine.get(key) or LANG["words"][key])[0] for name, key in (("wake", "wake"), ("end", "send_after_pause"), ("cancel", "cancel"))}


def listening():
    """Whether the voice app is taking dictation or sending."""
    item = ((call("/push") or {}).get("items") or {}).get("claude-voice") or {}
    return (item.get("data") or {}).get("state") in ("capture", "sending")


def main():
    lock = open(os.path.join(BASE, "scripts", ".claude-chat-sync.lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return  # already running
    # Detach so the shortcut returns immediately
    if os.fork():
        os._exit(0)
    os.setsid()
    null = os.open(os.devnull, os.O_RDWR)
    for fd in (0, 1, 2):
        os.dup2(null, fd)

    logs, sent, sent_at, beat, beat_at = {}, {}, {}, 0, 0
    agent_ok = phone_ok = time.time()
    phone_check, voice_sent = 0, None
    waiting, speaking_until = None, 0  # answer to read, estimated end of reading
    while True:
        now = time.time()
        try:
            ids = [s["id"].split(":", 1)[1] for s in call("/work").get("sessions") or []
                   if s.get("tool") == "claude" and ":" in s["id"]][:MAX_SESSIONS]
            for sid in ids:
                if sid not in logs or not logs[sid].path:
                    logs[sid] = Transcript(sid)
                    logs[sid].read()
                    logs[sid].done = None  # skip answers that finished before we started
                logs[sid].read()
                view = json.dumps(logs[sid].view(), ensure_ascii=False)
                if view != sent.get(sid) or now - sent_at.get(sid, 0) >= 40:
                    call("/push/claude-chat-%s?ttl=120" % sid, json.loads(view))
                    sent[sid], sent_at[sid] = view, now
            # Read aloud only finished answers from the session the user spoke to last
            voice = os.path.exists(VOICE)
            latest = max(ids, key=lambda i: logs[i].asked, default=None)
            for sid in ids:
                done, logs[sid].done = logs[sid].done, None
                if voice and done and sid == latest and spoken(done):
                    waiting = (sid, logs[sid].asked, spoken(done))
            if voice and (waiting or now < speaking_until):
                talking = listening()
                if talking and now < speaking_until:  # stop reading when the user starts speaking
                    speaking_until = 0
                    call("/notify", {"title": "Claude", "text": TEXT["paused"], "speak": ".", "lang": LANG["locale"], "level": "info"})
                if waiting and not talking:
                    sid, asked, text = waiting
                    waiting = None
                    # Skip the old answer if the user has asked something new
                    if sid in logs and logs[sid].asked == asked:
                        call("/notify", {"title": "Claude", "text": text[:120], "speak": text, "lang": LANG["locale"], "level": "info"})
                        speaking_until = now + 5 + len(text) / 4
            elif not voice:
                waiting, speaking_until = None, 0
            for sid in set(logs) - set(ids):
                del logs[sid]
            if now - beat_at >= BEAT or voice != voice_sent:
                beat, beat_at, voice_sent = beat + 1, now, voice
                call("/push/claude-chat?ttl=60", {"n": beat, "voice": voice, "words": main_words()})
            if now - phone_check >= 15:
                phone_check = now
                seen = max([p.get("lastSeen") or 0 for p in call("/phones")] or [0]) / 1000
                phone_ok = max(phone_ok, seen)
            agent_ok = now
        except Exception:
            pass
        if now - agent_ok > AGENT_GONE or now - phone_ok > PHONE_GONE:
            return
        time.sleep(1)


if sys.argv[1:] == ["--voice"]:  # toggle read aloud
    if os.path.exists(VOICE):
        os.remove(VOICE)
        try:  # new speech cuts off old speech, so a short notice stops the current answer
            call("/notify", {"title": "Claude", "text": TEXT["voice_off"], "speak": ".", "lang": LANG["locale"], "level": "info"})
        except Exception:
            pass
    else:
        open(VOICE, "w").close()
main()

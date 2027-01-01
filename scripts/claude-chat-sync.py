#!/usr/bin/python3
"""Checks Claude session logs (~/.claude/projects) every second and passes them to the PhoneBox chat widget.

The chat widget starts it through the PhoneBox shortcut claude-chat-sync. It is not a login item.
Only one copy runs. It exits when the phone is gone for 2 minutes or PhoneBox stops.
It talks only to PhoneBox on this computer (127.0.0.1). To stop it: pkill -f claude-chat-sync.py

--voice turns reading answers aloud on or off, then starts syncing if it is not running yet.
"""
import fcntl
import glob
import json
import os
import re
import sys
import time
import urllib.request

BASE = os.path.expanduser("~/Library/Application Support/PhoneBox")
SCRIPTS = os.path.join(BASE, "scripts")
VOICE_ON = os.path.join(SCRIPTS, ".claude-voice-on")  # answers are read aloud while this file exists
STOPPED = os.path.join(SCRIPTS, ".claude-voice-stop")  # written by the page and the voice app to stop the answer

# How much of each session the phone gets
MAX_SESSIONS = 100  # PhoneBox keeps at most 200 values, also those of other programs
MAX_ITEMS = 80  # messages and tool calls kept per session
MAX_CHARS = 4000  # per message
MAX_TOTAL = 20000  # per session
MAX_BYTES = 50000  # the same in bytes, because PhoneBox refuses more than 64 KB
FULL_CHATS = 5  # with more sessions than this, each chat gets shorter, so that all together stay as small
MIN_SHARE = 0.1  # but not shorter than this part of a full one
ITEM_OVERHEAD = 60  # rough size of an item besides its text, counted towards MAX_TOTAL
MAX_QUEUE = 10  # messages that are waiting for Claude
MAX_QUEUED_CHARS = 300  # per waiting message
MAX_NOTE_CHARS = 90  # note next to a tool name

# Times in seconds
PHONE_GONE = 120  # exit when no phone was seen for this long
PHONEBOX_GONE = 30  # exit when PhoneBox did not answer for this long
HEARTBEAT_EVERY = 15  # tells the phone that this script is alive
PHONE_CHECK_EVERY = 15
RESEND_EVERY = 40  # send unchanged chats again before PhoneBox forgets them
CHAT_TTL = 120  # PhoneBox forgets a chat after this
HEARTBEAT_TTL = 60

# Reading aloud
MAX_SPOKEN_CHARS = 700
CUT_AFTER = 600  # shorten a long answer at the last space between here and MAX_SPOKEN_CHARS
MAX_NOTICE_CHARS = 120
SPEECH_DELAY = 5  # seconds until the phone starts to speak
SPEECH_CHARS_PER_SECOND = 4  # slow estimate, so we do not think it is finished too early
NOTICE_MAX_AGE = 20  # do not say what the voice app reported longer ago than this
WAITING_BEFORE_ALERT = 3  # seconds a question stays open before the phone says so, in case it is answered at once

with open(os.path.join(SCRIPTS, "claude-lang.json"), encoding="utf-8") as f:
    LANG = json.load(f)
TEXT = LANG["sync"]
HIDDEN = TEXT["hidden"]


# --- PhoneBox ---


def to_bytes(value):
    """As JSON. Logs may contain half of an emoji, which cannot be encoded and becomes a question mark."""
    return json.dumps(value, ensure_ascii=False).encode(errors="replace")


def call(path, body=None):
    """Call the PhoneBox API on this Mac. With a body it is a POST, without one a GET."""
    with open(os.path.join(BASE, "running-port")) as f:
        port = int(f.read().strip())
    url = "http://127.0.0.1:%d/api%s" % (port, path)
    data = None if body is None else to_bytes(body)
    request = urllib.request.Request(url, data, {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=5) as response:
        raw = response.read()
    return json.loads(raw) if raw else None


def notify(text, speak, **more):
    """Show a notice on the phone and read `speak` aloud. New speech cuts off old speech."""
    notice = {
        "title": "Claude",
        "text": text,
        "speak": speak,
        "lang": LANG["locale"],
        "level": "info",
        **more,
    }
    call("/notify", notice)


def stop_speech(notice):
    """Cut off the current answer.

    Early 0.13 versions of PhoneBox do not know stopSpeaking and read the dot instead, which also cuts it off.
    Newer ones ignore the dot. Some engines say it out loud.
    """
    notify(notice, speak=".", stopSpeaking=True)


def voice_app():
    """What the voice app reported last, or {} if it is not running."""
    items = (call("/push") or {}).get("items") or {}
    return (items.get("claude-voice") or {}).get("data") or {}


def is_listening(app):
    """Whether the voice app is taking dictation or sending, or has just discarded something.

    A short "stop" can be over before we look, so the result of it counts too.
    """
    return app.get("state") in ("capture", "sending", "cancel")


# --- Text that leaves the Mac ---

PRIVATE_KEY = r"-----BEGIN [A-Z ]*PRIVATE KEY( BLOCK)?-----.*?(-----END [A-Z ]*PRIVATE KEY( BLOCK)?-----|$)"

# Not \b, because a Korean, Japanese or Chinese character may stand directly before the secret
WORD_START = r"(?<![A-Za-z0-9])"

# Tokens that can be recognized by how they start
TOKENS = [
    r"sk-[\w-]{16,}",
    r"gh[pousr]_\w{20,}",
    r"github_pat_\w{20,}",
    r"xox[abposr]-[\w-]{10,}",
    r"A[KS]IA[0-9A-Z]{16}",
    r"AIza[\w-]{30,}",
    r"ntn_\w{20,}",
    r"glpat-[\w-]{16,}",
    r"[rs]k_(?:live|test)_\w{10,}",
    r"npm_\w{20,}",
    r"hf_\w{20,}",
    r"eyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]*",  # JSON web token
]

AUTH_HEADER = r"(?i)" + WORD_START + r"(authorization\s*:\s*)?(bearer|basic)\s+[\w.~+/=-]{12,}"
PASSWORD_IN_URL = r"(?i)(://[^/\s:@]*:)[^@\s/]+(@)"

# "password: abc123", "la contraseña es abc123" and so on, in every supported language
SECRET_NAME = (
    "(?:"
    "password|passwd|pwd|secret[_-]?key|secret|token|api[ _-]?key|access[ _-]?key|"
    "비밀번호|비번|암호|토큰|인증번호|"
    "パスワード|暗証番号|トークン|認証コード|"
    "contraseña|mot de passe|passwort|senha|"
    "密码|令牌|验证码"
    ")"
)
IS = r"(?:=>|:=|=|:|：|\||은|는|이|가|は|是|\b(?:is|es|est|ist|é)\b)(?:\s*:)?"  # "|" is the next cell of a table
# A run of spaces always counts as a whole. If it could be split up, a long one would take minutes
SPACES = r"\s+(?!\s)"
MARKS = r"(?:" + SPACES + r"|[\"'`*_|]){0,10}"  # quotes and Markdown around the name and the value
HAS_DIGIT_OR_SYMBOL = r"(?=[^\s\"'`]*[\d!@#$%^&*])"  # so that "the password is wrong" stays readable
NAMED_SECRET = (
    r"(?i)("  # the name is kept, only the value is hidden
    + SECRET_NAME
    + MARKS
    + IS
    + MARKS
    + ")"
    + HAS_DIGIT_OR_SYMBOL
    + r"[^\s\"'`,]{4,}"
)
SECRET_OPTION = (
    r"(?i)(--?" + SECRET_NAME + r"(?:" + SPACES + r"|=){1,5}[\"']?)" + HAS_DIGIT_OR_SYMBOL + r"[^\s\"'`]{4,}"
)

# (what to find, what to put there), applied in this order
SECRETS = [
    (re.compile(PRIVATE_KEY, re.S), HIDDEN),
    (re.compile(WORD_START + "(" + "|".join(TOKENS) + ")"), HIDDEN),
    (re.compile(AUTH_HEADER), HIDDEN),
    (re.compile(PASSWORD_IN_URL), r"\1" + HIDDEN + r"\2"),
    (re.compile(NAMED_SECRET), r"\1" + HIDDEN),
    (re.compile(SECRET_OPTION), r"\1" + HIDDEN),
]


def mask(text):
    """Hide text that looks like a password or token before it reaches the phone. Not perfect."""
    for pattern, replacement in SECRETS:
        text = pattern.sub(replacement, text)
    return text


def own_words():
    """The words file, which the user may be editing right now."""
    try:
        with open(os.path.join(SCRIPTS, "claude-voice-words.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def phrase_pattern(phrase):
    """Finds the phrase, but not inside a longer Latin word."""
    words = r"[\s,]*".join(re.escape(word) for word in phrase.split())
    return r"(?<![A-Za-z])" + words + r"(?![A-Za-z])"


def spoken(text):
    """Drop code, tables and Markdown symbols so the text can be read aloud."""
    text = re.sub(r"```.*?(```|$)", TEXT["code"], text, flags=re.S)
    text = re.sub(r"^\s*\|.*$", "", text, flags=re.M)  # table rows
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)  # links: keep only the label
    text = re.sub(r"https?://\S+", TEXT["link"], text)
    text = re.sub(r"^\s*(#{1,6}|[-*+]|>)\s+", "", text, flags=re.M)  # headings, lists and quotes
    text = re.sub(r"[*`_]{1,3}", "", text)  # bold, italics and inline code

    # Keep the spoken answer from triggering the wake word
    for pattern, replacement in LANG["speak_replace"]:
        text = re.sub(pattern, replacement, text, flags=re.I)
    assistant = LANG["speak_replace"][0][1]
    for wake_word in own_words().get("wake") or []:
        if wake_word.strip() and wake_word not in LANG["words"]["wake"]:
            text = re.sub(phrase_pattern(wake_word), assistant, text, flags=re.I)

    text = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", text)  # 1,000 can be read as "one, zero zero zero"
    text = re.sub(r"\s*\n\s*", "\n", text).strip()
    if len(text) <= MAX_SPOKEN_CHARS:
        return text
    space = text.rfind(" ", CUT_AFTER, MAX_SPOKEN_CHARS)
    end = space if space > 0 else MAX_SPOKEN_CHARS  # languages without spaces are cut by length
    return text[:end] + TEXT["more"]


def tool_note(tool_input):
    """Short note shown next to a tool name. Full commands and output are never sent."""
    if not isinstance(tool_input, dict):
        return ""
    for key in ("description", "file_path", "pattern", "query", "skill", "url", "path"):
        value = tool_input.get(key)
        if isinstance(value, str) and value:
            if key in ("file_path", "path"):
                value = os.path.basename(value)
            return value
    return ""


# --- Session logs ---


class Transcript:
    """Reads only new lines of a session log (jsonl) and keeps them in terminal order.

    The chat page reads these short keys from each item:
      i: number, k: kind (u = user, a = Claude, t = tool), t: text or tool name,
      d: note about a tool call, s: state of a tool call (run, ok or err)
    """

    def __init__(self, session_id):
        self.session_id = session_id
        pattern = "~/.claude/projects/*/%s.jsonl" % glob.escape(session_id)
        found = glob.glob(os.path.expanduser(pattern))
        self.path = max(found, key=os.path.getmtime) if found else None

        self.position = 0  # how far the file has been read
        self.unfinished = b""  # last line, if Claude is still writing it

        self.items = []
        self.last_number = 0
        self.running_tools = {}  # tool use id -> its item
        self.queue = []  # messages the user sent while Claude was busy

        self.asked = ""  # time of the user's last message
        self.answer = ""  # Claude's latest text in this turn
        self.done = None  # the final answer, once the turn has finished
        self.unanswered = False  # Claude has not written anything since the user's last message
        self.reply = None  # the first text after that message, if Claude goes on working
        self.first_text = ""  # the same text, until it is known that Claude goes on
        self.replied = ""  # a reply that was taken to be read, to notice when it is the final answer too

    def add(self, kind, text, note=None):
        """Secrets are hidden before cutting, because half a secret would not be recognized."""
        text = mask(text)
        if len(text) > MAX_CHARS:
            text = text[:MAX_CHARS] + "\n\n" + TEXT["cut"]
        self.last_number += 1
        item = {"i": self.last_number, "k": kind, "t": text}
        if note:
            item["d"] = mask(note)[:MAX_NOTE_CHARS]
        self.items = (self.items + [item])[-MAX_ITEMS:]
        return item

    def add_entry(self, entry):
        """Take in one line of the log."""
        kind = entry.get("type")
        if entry.get("isSidechain") or entry.get("isMeta"):
            return
        if kind == "queue-operation":
            self.change_queue(entry.get("operation"), entry.get("content"))
        elif kind == "system" and entry.get("subtype") == "turn_duration":
            # Without more text, the answer is the reply that was already read
            self.done = self.answer if self.answer != self.replied else None
            self.answer = self.first_text = self.replied = ""
        elif kind == "attachment":
            attachment = entry.get("attachment") or {}
            if attachment.get("type") == "queued_command":
                self.add_user(attachment.get("prompt"), attachment.get("origin"), entry.get("timestamp"))
        elif kind == "user":
            content = (entry.get("message") or {}).get("content")
            self.finish_tools(content)
            self.add_user(content, entry.get("origin"), entry.get("timestamp"))
        elif kind == "assistant":
            message = entry.get("message") or {}
            for block in message.get("content") or []:
                self.add_claude(block, goes_on=message.get("stop_reason") == "tool_use")

    def change_queue(self, operation, text):
        if operation == "enqueue":
            self.queue.append(text or "")
        elif operation == "dequeue" and self.queue:
            self.queue.pop(0)
        elif operation == "remove" and text in self.queue:
            self.queue.remove(text)
        elif operation == "popAll":
            self.queue = []

    def finish_tools(self, content):
        """Tool results are logged as user messages. Only success or failure is kept, never the output."""
        if not isinstance(content, list):
            return
        for block in content:
            if block.get("type") == "tool_result" and block.get("tool_use_id") in self.running_tools:
                item = self.running_tools.pop(block["tool_use_id"])
                item["s"] = "err" if block.get("is_error") else "ok"

    def add_user(self, content, origin, timestamp):
        if isinstance(content, list):
            content = "\n".join(block.get("text", "") for block in content if block.get("type") == "text")
        text = (content or "").strip()
        typed_by_human = (origin or {}).get("kind", "human") == "human"
        # Text that starts with a tag was added by Claude Code, not typed
        if text and typed_by_human and not text.startswith("<"):
            self.add("u", text)
            self.asked = timestamp or self.asked
            self.unanswered = True
            self.reply = None
            self.first_text = ""

    def add_claude(self, block, goes_on):
        if block.get("type") == "text" and block.get("text", "").strip():
            text = block["text"].strip()
            self.answer = mask(text)
            if self.unanswered:
                self.first_text = self.answer
            self.unanswered = False
            self.add("a", text)
        elif block.get("type") == "tool_use":
            item = self.add("t", block.get("name") or "?", tool_note(block.get("input")))
            item["s"] = "run"
            self.running_tools[block.get("id")] = item
            goes_on = True  # the text before it may have been logged without a stop reason
        if goes_on and self.first_text:
            self.reply = self.first_text
            self.first_text = ""

    def read(self):
        """Take in what was written to the log since the last call."""
        if not self.path:
            return
        try:
            size = os.path.getsize(self.path)
        except OSError:
            self.path = None  # deleted or moved: look for it again next time
            return
        if size < self.position:  # the log was rewritten: start over
            self.__init__(self.session_id)
        if size == self.position:
            return
        with open(self.path, "rb") as f:
            f.seek(self.position)
            data = self.unfinished + f.read()
            self.position = f.tell()
        lines = data.split(b"\n")
        self.unfinished = lines.pop()
        for line in lines:
            try:
                self.add_entry(json.loads(line))
            except (ValueError, AttributeError, TypeError):
                continue  # the log format is not documented, so skip what we do not understand

    def view(self, share=1):
        """What the phone shows: the newest items that fit, and the messages waiting for Claude.

        share: how much of a full chat may be used
        """
        items = []
        size = 0
        size_in_bytes = 0
        for item in reversed(self.items):
            size += len(item["t"]) + ITEM_OVERHEAD
            size_in_bytes += len(to_bytes(item))
            if items and (size > MAX_TOTAL * share or size_in_bytes > MAX_BYTES * share):
                break
            items.insert(0, item)
        queue = [mask(text)[:MAX_QUEUED_CHARS] for text in self.queue if text and not text.startswith("<")]
        return {"items": items, "queue": queue[:MAX_QUEUE]}


# --- Reading aloud ---


class Reader:
    """Reads aloud, but only from the session the user spoke to last.

    While Claude works, only its first reply to each message is read, so the user knows it was heard.
    The final answer is read when the work is finished.
    """

    def __init__(self):
        self.waiting = None  # (session id, time of the question, text to read)
        self.speaking_until = 0  # estimated end of what is being read
        self.announcing_until = 0  # the same, but only for short announcements. An answer waits for them

    def collect(self, logs, session_ids, voice_on):
        """Take new replies and finished answers, even while reading is off, so old ones are never read."""
        latest = max(session_ids, key=lambda session_id: logs[session_id].asked, default=None)
        for session_id in session_ids:
            log = logs[session_id]
            done, log.done = log.done, None
            reply, log.reply = log.reply, None
            if voice_on and (done or reply) and session_id == latest:
                if not done:
                    log.replied = reply
                text = spoken(done or reply)
                if text:
                    self.waiting = (session_id, log.asked, text)

    def update(self, logs, voice_on, now):
        """Start the waiting answer when the user is quiet, and stop reading when they start speaking."""
        if not voice_on:
            self.forget()
            return
        speaking = now < self.speaking_until
        if not self.waiting and not speaking:
            return
        user_is_talking = is_listening(voice_app())
        if user_is_talking and speaking:
            self.speaking_until = self.announcing_until = 0
            stop_speech(TEXT["paused"])
        if self.waiting and not user_is_talking and now >= self.announcing_until:
            self.read_waiting(logs, now)

    def forget(self):
        """Drop the current and the waiting answer. Later answers are read again."""
        self.waiting = None
        self.speaking_until = self.announcing_until = 0

    def read_waiting(self, logs, now):
        session_id, asked, text = self.waiting
        self.waiting = None
        # Skip the old answer if the user has asked something new
        if session_id in logs and logs[session_id].asked == asked:
            self.read(text, now)

    def read(self, text, now):
        notify(text[:MAX_NOTICE_CHARS], speak=text)
        self.speaking_until = now + SPEECH_DELAY + len(text) / SPEECH_CHARS_PER_SECOND

    def announce(self, text, now):
        self.read(text, now)
        self.announcing_until = self.speaking_until


class Notices:
    """Says what became of a voice command: the session it chose, or why nothing was sent."""

    def __init__(self):
        self.said_at = 0  # time of the last notice, in milliseconds as sent by the app

    def update(self, reader, voice_on, now):
        if not voice_on:
            return
        app = voice_app()
        notice = app.get("notice") or {}
        at = notice.get("at") or 0
        if at <= self.said_at:
            return
        # If the user already goes on speaking, it is too late
        if now - at / 1000 <= NOTICE_MAX_AGE and not is_listening(app):
            reader.announce(spoken(mask(notice["text"])), now)
        self.said_at = at


class Alerts:
    """Says once when a session waits for the user's approval or answer. The page shows it as long as it lasts."""

    def __init__(self):
        self.waiting_since = {}  # session id -> when we first saw it waiting
        self.told = set()

    def update(self, sessions, reader, voice_on, now):
        waiting = {session_id: session for session_id, session in sessions.items() if is_waiting(session)}
        self.waiting_since = {session_id: self.waiting_since.get(session_id, now) for session_id in waiting}
        self.told &= set(waiting)
        if not voice_on:
            self.told = set(waiting)  # so that turning reading on does not bring up old ones
            return
        due = [
            session_id
            for session_id, since in self.waiting_since.items()
            if session_id not in self.told and now - since >= WAITING_BEFORE_ALERT
        ]
        # New speech cuts off old speech, so let the answer or the user finish first
        if not due or reader.waiting or now < reader.speaking_until:
            return
        app = voice_app()
        if is_listening(app):
            return
        if self.switched_to(due[0], app):
            self.told.add(due[0])
            return
        session = waiting[due[0]]
        name = session.get("title") or session.get("name") or session.get("project") or ""
        reader.announce(TEXT["needs_you"].format(spoken(mask(name))), now)
        self.told.add(due[0])  # only now, so that it is tried again if PhoneBox did not take it

    def switched_to(self, session_id, app):
        """Whether the user went to the session by voice while it was waiting, and so knows about it."""
        pick = app.get("pick") or {}
        # pick["at"] is in whole seconds
        return pick.get("id") == "claude:" + session_id and pick["at"] >= int(self.waiting_since[session_id])


# --- Main loop ---


def claude_sessions():
    """The running Claude sessions that PhoneBox knows, by id without its "claude:" prefix."""
    sessions = call("/work").get("sessions") or []
    running = [s for s in sessions if s.get("tool") == "claude" and ":" in s["id"]]
    return {s["id"].split(":", 1)[1]: s for s in running}


def is_waiting(session):
    """Claude shows a question, for example whether it may run a command. The same as in chat.js."""
    return bool(session.get("waitingFor")) or session.get("status") == "waiting"


def main_words():
    """The words the user has to say, for the guide on the phone."""
    own = own_words()

    def first(key):
        return (own.get(key) or LANG["words"][key])[0]

    return {"wake": first("wake"), "end": first("send_after_pause"), "cancel": first("cancel")}


def wait_for_stop(seconds):
    """Sleep, but only until the user stops the answer, so that it ends right away."""
    end = time.monotonic() + seconds
    while time.monotonic() < end and not os.path.exists(STOPPED):
        time.sleep(0.1)


class ChatSync:
    """Keeps the phone up to date with the running sessions until the phone or PhoneBox is gone."""

    def __init__(self):
        self.logs = {}  # session id -> Transcript
        self.sent = {}  # session id -> last view sent, as JSON
        self.sent_at = {}
        self.reader = Reader()
        self.alerts = Alerts()
        self.notices = Notices()

        self.beat = 0
        self.beat_at = 0
        self.voice_sent = None  # last (reading is on, an answer is being read) the phone was told

        self.phone_checked_at = 0
        self.phone_seen_at = self.phonebox_seen_at = time.time()

    def run(self):
        while True:
            now = time.time()
            try:
                self.update(now)
                self.phonebox_seen_at = now
            except Exception:
                pass  # PhoneBox may be restarting: try again until PHONEBOX_GONE
            if now - self.phonebox_seen_at > PHONEBOX_GONE or now - self.phone_seen_at > PHONE_GONE:
                return
            wait_for_stop(1)

    def update(self, now):
        # First, because wait_for_stop does not wait while the file exists, also if PhoneBox does not answer
        if os.path.exists(STOPPED):
            os.remove(STOPPED)
            self.reader.forget()
            stop_speech(TEXT["stopped"])
        sessions = claude_sessions()
        with_chat = list(sessions)[:MAX_SESSIONS]
        share = max(MIN_SHARE, min(1, FULL_CHATS / max(1, len(with_chat))))
        for session_id in with_chat:
            try:
                self.read_log(session_id)
                self.send_chat(session_id, share, now)
            except Exception:
                continue  # one broken session must not stop the others
        session_ids = [session_id for session_id in with_chat if session_id in self.logs]

        voice_on = os.path.exists(VOICE_ON)
        self.reader.collect(self.logs, session_ids, voice_on)
        try:
            self.notices.update(self.reader, voice_on, now)  # first, so that an answer does not get in between
        except Exception:
            pass  # tried again next time
        self.reader.update(self.logs, voice_on, now)
        try:
            self.alerts.update(sessions, self.reader, voice_on, now)  # all sessions, like the red edge on the page
        except Exception:
            pass  # tried again next time, and the phone must still get the heartbeat

        for session_id in set(self.logs) - set(session_ids):
            del self.logs[session_id]

        self.send_heartbeat(voice_on, now)
        self.check_phone(now)

    def read_log(self, session_id):
        if session_id not in self.logs or not self.logs[session_id].path:
            self.logs[session_id] = Transcript(session_id)
            self.logs[session_id].read()
            # Do not read aloud what was written before we started
            self.logs[session_id].done = self.logs[session_id].reply = None
        self.logs[session_id].read()

    def send_chat(self, session_id, share, now):
        view = json.dumps(self.logs[session_id].view(share), ensure_ascii=False)
        unchanged = view == self.sent.get(session_id)
        if unchanged and now - self.sent_at.get(session_id, 0) < RESEND_EVERY:
            return
        call("/push/claude-chat-%s?ttl=%d" % (session_id, CHAT_TTL), json.loads(view))
        self.sent[session_id] = view
        self.sent_at[session_id] = now

    def send_heartbeat(self, voice_on, now):
        """The page starts this script again when the number stops changing."""
        speaking = now < self.reader.speaking_until
        voice = (voice_on, speaking)
        if now - self.beat_at < HEARTBEAT_EVERY and voice == self.voice_sent:
            return
        self.beat += 1
        self.beat_at = now
        self.voice_sent = voice
        status = {"n": self.beat, "voice": voice_on, "speaking": speaking, "words": main_words()}
        call("/push/claude-chat?ttl=%d" % HEARTBEAT_TTL, status)

    def check_phone(self, now):
        if now - self.phone_checked_at < PHONE_CHECK_EVERY:
            return
        self.phone_checked_at = now
        last_seen = max((phone.get("lastSeen") or 0 for phone in call("/phones")), default=0)
        self.phone_seen_at = max(self.phone_seen_at, last_seen / 1000)  # PhoneBox uses milliseconds


# --- Starting ---


def toggle_voice():
    """Turn reading aloud on or off. The running copy notices the file."""
    if not os.path.exists(VOICE_ON):
        open(VOICE_ON, "w").close()
        return
    os.remove(VOICE_ON)
    try:
        stop_speech(TEXT["voice_off"])
    except Exception:
        pass  # reading is off either way


def stop_answer():
    """Stop the current answer and keep reading aloud on.

    The running copy does it, because a stop sent from here could arrive after it has started the next answer.
    """
    open(STOPPED, "w").close()


def lock_single_copy():
    """Returns the locked file, or None if another copy is running. The lock lasts while the file is open."""
    lock = open(os.path.join(SCRIPTS, ".claude-chat-sync.lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return None
    return lock


def detach():
    """Continue in the background, so the shortcut returns immediately."""
    if os.fork():
        os._exit(0)
    os.setsid()
    null = os.open(os.devnull, os.O_RDWR)
    for standard_stream in (0, 1, 2):
        os.dup2(null, standard_stream)


def main():
    if sys.argv[1:] == ["--stop"]:
        stop_answer()
        return
    if sys.argv[1:] == ["--voice"]:
        toggle_voice()
    lock = lock_single_copy()  # keep the variable: closing the file would release the lock
    if not lock:
        return
    detach()
    ChatSync().run()


if __name__ == "__main__":
    main()

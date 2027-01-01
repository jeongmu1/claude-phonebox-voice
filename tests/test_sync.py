#!/usr/bin/python3
"""Check what claude-chat-sync.py sends to the phone and reads aloud. Never contacts PhoneBox.

Run: /usr/bin/python3 tests/test_sync.py
"""
import importlib.util
import json
import os
import shutil
import tempfile
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SESSION = "00000000-0000-0000-0000-000000000000"


def load_sync(home):
    """Import the script as if `home` were the home folder. It reads its language file on import."""
    scripts = os.path.join(home, "Library/Application Support/PhoneBox/scripts")
    os.makedirs(scripts)
    shutil.copy(os.path.join(ROOT, "lang", "en.json"), os.path.join(scripts, "claude-lang.json"))
    # The file name has a dash, so a normal import does not work
    spec = importlib.util.spec_from_file_location(
        "sync", os.path.join(ROOT, "scripts", "claude-chat-sync.py")
    )
    sync = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sync)
    return sync


def user(text, timestamp="1"):
    return {"type": "user", "timestamp": timestamp, "message": {"content": text}}


def claude(*blocks):
    return {"type": "assistant", "message": {"content": list(blocks)}}


def working(*blocks):
    """Claude goes on with a tool after this."""
    entry = claude(*blocks)
    entry["message"]["stop_reason"] = "tool_use"
    return entry


def text(value):
    return {"type": "text", "text": value}


STOP = object()
TURN_FINISHED = {"type": "system", "subtype": "turn_duration"}


class SyncTest(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        environment = mock.patch.dict(os.environ, HOME=home.name)
        environment.start()
        self.addCleanup(environment.stop)

        self.sync = load_sync(home.name)
        logs = os.path.join(home.name, ".claude/projects/example")
        os.makedirs(logs)
        self.log_path = os.path.join(logs, SESSION + ".jsonl")
        self.write_log()

    def write_log(self, *entries, mode="a"):
        with open(self.log_path, mode, encoding="utf-8") as f:
            for entry in entries:
                f.write(json.dumps(entry) + "\n")


class Mask(SyncTest):
    def test_hides_secrets(self):
        letters = "abcdefghijklmnopqrstuvwxyz0123456789"
        for secret in (
            "sk-" + letters,
            "ghp_" + letters,
            "github_pat_" + letters,
            "xoxb-" + letters,
            "AKIA" + "ABCDEFGH12345678",
            "AIza" + letters,
            "ntn_" + letters,
            "glpat-" + letters,
            "eyJ" + letters + "." + letters + "." + letters,
            "Authorization: Bearer " + letters,
            "sk_live_" + letters,
            "npm_" + letters,
            "hf_" + letters,
            "ASIA" + "ABCDEFGH12345678",
            "-----BEGIN PGP PRIVATE KEY BLOCK-----\n" + letters,
            "-----BEGIN PRIVATE KEY-----\n" + letters + "\n-----END PRIVATE KEY-----",
            "-----BEGIN RSA PRIVATE KEY-----\n" + letters,  # cut off before the end
        ):
            with self.subTest(secret):
                self.assertEqual(self.sync.mask("a " + secret), "a [hidden]")
                self.assertEqual(self.sync.mask("키" + secret), "키[hidden]")

    def test_keeps_the_name_of_a_secret(self):
        for original, masked in (
            ("password: abc123", "password: [hidden]"),
            ('api_key = "abc123"', 'api_key = "[hidden]"'),
            ("password => abc123", "password => [hidden]"),
            (":password => 'abc123'", ":password => '[hidden]'"),
            ("password := abc123", "password := [hidden]"),
            ("비밀번호는 abc123", "비밀번호는 [hidden]"),
            ("パスワードは abc123", "パスワードは [hidden]"),
            ("la contraseña es abc123", "la contraseña es [hidden]"),
            ("密码是 abc123", "密码是 [hidden]"),
            ("https://name:abc@example.com", "https://name:[hidden]@example.com"),
            ("redis://:abc@example.com", "redis://:[hidden]@example.com"),
            ("**Password:** abc123", "**Password:** [hidden]"),
            ("**Password**: `abc123`", "**Password**: `[hidden]`"),
            ("| API key | abc123 |", "| API key | [hidden] |"),
            ('"secretKey": "abc123"', '"secretKey": "[hidden]"'),
            ("the password is: abc123", "the password is: [hidden]"),
            ("비밀번호가 abc123", "비밀번호가 [hidden]"),
            ("login --password abc123", "login --password [hidden]"),
        ):
            with self.subTest(original):
                self.assertEqual(self.sync.mask(original), masked)

    def test_hides_secrets_after_many_spaces(self):
        for count in (11, 5000):
            for name in (
                "password:",
                "password" + " " * count + ":",
                "password is",
                "--password",
                "--password =",
            ):
                with self.subTest(name, count=count):
                    before = name + " " * count
                    self.assertEqual(self.sync.mask(before + "abc123"), before + "[hidden]")

    def test_is_fast_with_long_runs_of_spaces(self):
        start = time.time()
        for name in ("password", "password:", "password is", "--password"):
            self.sync.mask(name + " " * 50000 + "unknown")
        self.assertLess(time.time() - start, 1)

    def test_keeps_other_text(self):
        for original in (
            "the password is wrong",
            "sk-short",
            "token count: many",
            "a basic question",
            "use --token here",
        ):
            with self.subTest(original):
                self.assertEqual(self.sync.mask(original), original)


class Spoken(SyncTest):
    def test_drops_what_cannot_be_read_aloud(self):
        for original, spoken in (
            ("# Title\n\n- **one**\n- `two`", "Title\none\ntwo"),
            ("before\n| a | b |\n|---|---|\nafter", "before\nafter"),
            ("see [the guide](https://example.com)", "see the guide"),
            ("see https://example.com", "see link"),
            ("Run this:\n```\nls\n```", "Run this:\n See the screen for the code."),
            ("1,000 and 1,234,567", "1000 and 1234567"),
        ):
            with self.subTest(original):
                self.assertEqual(self.sync.spoken(original).split(), spoken.split())

    def test_does_not_say_the_wake_word(self):
        self.assertEqual(self.sync.spoken("Say hey Claude"), "Say the assistant")
        with open(os.path.join(self.sync.SCRIPTS, "claude-voice-words.json"), "w") as f:
            json.dump({"wake": ["jarvis"]}, f)
        self.assertEqual(self.sync.spoken("Say Jarvis"), "Say the assistant")

    def test_shortens_long_answers(self):
        more = ". See the screen for the rest."
        self.assertEqual(self.sync.spoken("a" * 700), "a" * 700)
        self.assertEqual(self.sync.spoken("a" * 701), "a" * 700 + more)
        self.assertEqual(self.sync.spoken("a" * 650 + " " + "b" * 100), "a" * 650 + more)


class Transcript(SyncTest):
    def read(self):
        transcript = self.sync.Transcript(SESSION)
        transcript.read()
        return transcript

    def test_messages_and_tools(self):
        tool = {"type": "tool_use", "id": "1", "name": "Read", "input": {"file_path": "/folder/a.txt"}}
        self.write_log(user("question"), claude(text(" answer "), tool))
        transcript = self.read()
        shown = [
            {"i": 1, "k": "u", "t": "question"},
            {"i": 2, "k": "a", "t": "answer"},
            {"i": 3, "k": "t", "t": "Read", "d": "a.txt", "s": "run"},
        ]
        self.assertEqual(transcript.view(), {"items": shown, "queue": []})

        self.write_log(user([{"type": "tool_result", "tool_use_id": "1", "is_error": True, "content": "x"}]))
        transcript.read()
        shown[2]["s"] = "err"
        self.assertEqual(transcript.view()["items"], shown)

    def test_answer_is_done_when_the_turn_ends(self):
        self.write_log(user("question", "5"), claude(text("first")), claude(text("last")))
        transcript = self.read()
        self.assertIsNone(transcript.done)
        self.write_log(TURN_FINISHED)
        transcript.read()
        self.assertEqual((transcript.done, transcript.asked), ("last", "5"))

    def test_skips_what_the_user_did_not_type(self):
        self.write_log(
            user("<command-name>/help</command-name>"),
            dict(user("other agent"), isSidechain=True),
            dict(user("note"), isMeta=True),
            dict(user("task"), origin={"kind": "task"}),
            "not a log entry",
        )
        self.assertEqual(self.read().view()["items"], [])

    def test_queue(self):
        def queue(operation, content=None):
            return {"type": "queue-operation", "operation": operation, "content": content}

        self.write_log(queue("enqueue", "one"), queue("enqueue", "two"), queue("enqueue", "three"))
        transcript = self.read()
        for operation, left in (
            (queue("dequeue"), ["two", "three"]),
            (queue("remove", "three"), ["two"]),
            (queue("popAll"), []),
        ):
            self.write_log(operation)
            transcript.read()
            self.assertEqual(transcript.view()["queue"], left)

    def test_waits_for_the_rest_of_a_line(self):
        line = json.dumps(user("question")) + "\n"
        with open(self.log_path, "w") as f:
            f.write(line[:20])
        transcript = self.read()
        self.assertEqual(transcript.items, [])
        with open(self.log_path, "a") as f:
            f.write(line[20:])
        transcript.read()
        self.assertEqual(transcript.items[0]["t"], "question")

    def test_starts_over_when_the_log_was_rewritten(self):
        self.write_log(user("a long first question"))
        transcript = self.read()
        self.write_log(user("new"), mode="w")
        transcript.read()
        self.assertEqual([item["t"] for item in transcript.items], ["new"])

    def test_hides_secrets_everywhere(self):
        secret = "ghp_" + "a1" * 15
        cut_note = {"description": "x" * 75 + " " + secret}
        self.write_log(
            user("x" * 3990 + " " + secret),
            claude(text("y" * 3990 + " " + secret)),
            claude({"type": "tool_use", "id": "1", "name": "Bash", "input": cut_note}),
            {"type": "queue-operation", "operation": "enqueue", "content": secret},
            TURN_FINISHED,
        )
        transcript = self.read()
        self.assertEqual(len(transcript.items), 3)
        self.assertNotIn("ghp_", json.dumps(transcript.view()) + transcript.done)

    def test_fits_into_one_push(self):
        tool = {"type": "tool_use", "id": "1", "name": "Bash", "input": {"description": "語" * 90}}
        waiting = {"type": "queue-operation", "operation": "enqueue", "content": "語" * 300}
        self.write_log(*[claude(text("語" * 3700))] * 4, *[claude(tool)] * 76, *[waiting] * 30)
        view = self.read().view()
        self.assertLess(len(self.sync.to_bytes(view)), 64000)
        self.assertGreater(len(view["items"]), 76)

    def test_limits(self):
        self.write_log(*[claude(text("a" * 5000))] * 100)
        transcript = self.read()
        self.assertEqual(len(transcript.items), 80)
        items = transcript.view()["items"]
        self.assertEqual(items[-1]["t"], "a" * 4000 + "\n\n…(truncated)")
        self.assertEqual(len(items), 4)  # together at most 20,000 characters


class Loop(SyncTest):
    """The main loop, with a list of calls in place of PhoneBox."""

    def setUp(self):
        super().setUp()
        self.calls = []
        self.session_ids = [SESSION]
        self.voice_state = "listen"
        self.pick = None  # the last switch by voice
        self.notice = None  # what the voice app wants to be said
        self.waiting = {}  # session id -> what it waits for
        self.sync.call = self.fake_call
        self.chat_sync = self.sync.ChatSync()

    def fake_call(self, path, body=None):
        if path == "/work":
            running = [
                {
                    "tool": "claude",
                    "id": "claude:" + session_id,
                    "title": "backend",
                    "waitingFor": self.waiting.get(session_id),
                }
                for session_id in self.session_ids
            ]
            return {"sessions": running + [{"tool": "other", "id": "x:1"}]}
        if path == "/push":
            status = {"state": self.voice_state, "pick": self.pick, "notice": self.notice}
            return {"items": {"claude-voice": {"data": status}}}
        if path == "/phones":
            return []
        self.calls.append((path, body))

    def calls_at(self, now):
        self.calls = []
        self.chat_sync.update(now)
        return [path for path, _ in self.calls]

    def spoken_at(self, now):
        self.calls_at(now)
        return self.spoken()

    def spoken(self):
        """What the phone was told to say, or STOP."""
        notices = [body for path, body in self.calls if path == "/notify"]
        return [STOP if body.get("stopSpeaking") is True else body["speak"] for body in notices]

    def test_sends_changes_and_repeats_before_they_expire(self):
        chat = "/push/claude-chat-%s?ttl=120" % SESSION
        heartbeat = "/push/claude-chat?ttl=60"
        self.assertEqual(self.calls_at(1000), [chat, heartbeat])
        self.assertEqual(self.calls_at(1001), [])
        self.write_log(user("question"))
        self.assertEqual(self.calls_at(1002), [chat])
        self.assertEqual(self.calls_at(1015), [heartbeat])
        self.assertEqual(self.calls_at(1042), [chat, heartbeat])

    def test_goes_on_with_a_broken_session(self):
        self.write_log(user("half an emoji \ud83d"))
        self.assertEqual(len(self.calls_at(1000)), 2)
        self.sync.to_bytes(self.calls[0][1])
        os.remove(self.log_path)
        self.assertEqual(self.calls_at(1015)[-1], "/push/claude-chat?ttl=60")

    def test_a_broken_session_does_not_stop_the_next(self):
        read_log = self.chat_sync.read_log

        def fail_for_first(session_id):
            if session_id == "first":
                raise ValueError
            read_log(session_id)

        self.session_ids = ["first", SESSION]
        with mock.patch.object(self.chat_sync, "read_log", fail_for_first):
            self.assertIn("/push/claude-chat-%s?ttl=120" % SESSION, self.calls_at(1000))

    def test_reads_new_answers_aloud(self):
        open(self.sync.VOICE_ON, "w").close()
        self.write_log(user("old", "1"), claude(text("old answer")), TURN_FINISHED)
        self.assertEqual(self.spoken_at(1000), [])  # finished before we started

        self.write_log(user("new", "2"), claude(text("new answer")), TURN_FINISHED)
        self.voice_state = "capture"
        self.assertEqual(self.spoken_at(1001), [])  # not while the user speaks
        self.voice_state = "listen"
        self.assertEqual(self.spoken_at(1002), ["new answer"])
        self.voice_state = "capture"
        self.assertEqual(self.spoken_at(1003), [STOP])  # the user interrupts
        self.assertEqual(self.spoken_at(1004), [])

    def test_a_short_stop_command_is_not_missed(self):
        open(self.sync.VOICE_ON, "w").close()
        self.calls_at(1000)
        self.write_log(user("first", "1"), claude(text("answer")), TURN_FINISHED)
        self.assertEqual(self.spoken_at(1001), ["answer"])
        self.voice_state = "cancel"  # said and discarded between two looks
        self.assertEqual(self.spoken_at(1002), [STOP])

    def phone_shows_speaking(self, now):
        self.chat_sync.beat_at = 0  # send the status now
        self.calls_at(now)
        return [body["speaking"] for path, body in self.calls if path == "/push/claude-chat?ttl=60"]

    def test_stops_only_the_current_answer(self):
        open(self.sync.VOICE_ON, "w").close()
        self.calls_at(1000)
        self.write_log(user("first", "1"), claude(text("long answer " * 20)), TURN_FINISHED)
        self.assertEqual(self.phone_shows_speaking(1001), [True])

        self.calls = []
        with mock.patch.object(self.sync.sys, "argv", ["claude-chat-sync.py", "--stop"]):
            self.sync.main()
        self.assertEqual(self.calls, [])  # left to the running copy
        self.assertEqual(self.phone_shows_speaking(1002), [False])
        self.assertEqual(self.spoken(), [STOP])
        self.assertFalse(os.path.exists(self.sync.STOPPED))

        self.write_log(user("second", "2"), claude(text("next answer")), TURN_FINISHED)
        self.assertEqual(self.spoken_at(1003), ["next answer"])

    def test_stop_drops_a_waiting_answer(self):
        open(self.sync.VOICE_ON, "w").close()
        self.calls_at(1000)
        self.voice_state = "capture"  # the answer is finished while the user says "stop"
        self.write_log(user("first", "1"), claude(text("answer")), TURN_FINISHED)
        self.assertEqual(self.spoken_at(1001), [])
        open(self.sync.STOPPED, "w").close()
        self.voice_state = "listen"
        self.assertEqual(self.spoken_at(1002), [STOP])
        self.assertEqual(self.spoken_at(1003), [])

    def test_tells_the_phone_when_an_answer_starts_and_ends(self):
        open(self.sync.VOICE_ON, "w").close()
        self.calls_at(1000)
        self.write_log(user("first", "1"), claude(text("answer")), TURN_FINISHED)
        heartbeat = "/push/claude-chat?ttl=60"
        self.assertIn(heartbeat, self.calls_at(1001))
        self.assertNotIn(heartbeat, self.calls_at(1002))
        self.assertIn(heartbeat, self.calls_at(1010))

    def test_reads_the_first_reply_while_claude_works(self):
        open(self.sync.VOICE_ON, "w").close()
        self.calls_at(1000)
        self.write_log(user("first", "1"), working(text("on it")))
        self.assertEqual(self.spoken_at(1001), ["on it"])
        self.write_log(working(text("looking further")))
        self.assertEqual(self.spoken_at(1002), [])

        # A message the user sends meanwhile gets a reply too
        prompt = {"type": "queued_command", "prompt": "second"}
        self.write_log({"type": "attachment", "timestamp": "2", "attachment": prompt}, working(text("sure")))
        self.assertEqual(self.spoken_at(1003), ["sure"])

        self.write_log(claude(text("all done")), TURN_FINISHED)
        self.assertEqual(self.spoken_at(1004), ["all done"])

    def test_does_not_read_a_reply_twice(self):
        open(self.sync.VOICE_ON, "w").close()
        self.calls_at(1000)
        self.write_log(user("first", "1"), working(text("on it")))
        self.assertEqual(self.spoken_at(1001), ["on it"])
        self.write_log(TURN_FINISHED)  # without any more text
        self.assertEqual(self.spoken_at(1002), [])

        # A final answer waits for the end of the turn, so that it is read only once
        self.write_log(user("second", "2"), claude(text("answer")))
        self.assertEqual(self.spoken_at(1003), [])
        self.write_log(TURN_FINISHED)
        self.assertEqual(self.spoken_at(1004), ["answer"])

    def test_finds_the_reply_without_a_stop_reason(self):
        open(self.sync.VOICE_ON, "w").close()
        self.calls_at(1000)
        self.write_log(user("first", "1"), claude(text("on it")))
        self.assertEqual(self.spoken_at(1001), [])  # may still be the final answer
        self.write_log(claude({"type": "tool_use", "id": "t1", "name": "Bash", "input": {}}))
        self.assertEqual(self.spoken_at(1002), ["on it"])
        self.write_log(claude(text("looking further")), claude({"type": "tool_use", "id": "t2", "name": "Bash"}))
        self.assertEqual(self.spoken_at(1003), [])

    def test_reads_the_answer_if_the_reply_was_not_read(self):
        self.calls_at(1000)
        self.write_log(user("first", "1"), working(text("on it")))
        self.assertEqual(self.spoken_at(1001), [])  # reading is off
        open(self.sync.VOICE_ON, "w").close()
        self.write_log(TURN_FINISHED)
        self.assertEqual(self.spoken_at(1002), ["on it"])

        # The same after a start in the middle of a turn
        self.write_log(user("second", "2"), working(text("sure")))
        self.chat_sync = self.sync.ChatSync()
        self.assertEqual(self.spoken_at(1003), [])
        self.write_log(TURN_FINISHED)
        self.assertEqual(self.spoken_at(1004), ["sure"])

    def test_the_same_words_in_the_next_turn_are_read(self):
        open(self.sync.VOICE_ON, "w").close()
        self.calls_at(1000)
        self.write_log(user("first", "1"), working(text("done")), claude(text("answer")), TURN_FINISHED)
        self.assertEqual(self.spoken_at(1001), ["answer"])
        self.write_log(user("second", "2"), claude(text("done")), TURN_FINISHED)
        self.assertEqual(self.spoken_at(1002), ["done"])

    def test_reads_only_the_answer_if_the_reply_is_just_as_new(self):
        open(self.sync.VOICE_ON, "w").close()
        self.calls_at(1000)
        self.write_log(user("first", "1"), working(text("on it")), claude(text("answer")), TURN_FINISHED)
        self.assertEqual(self.spoken_at(1001), ["answer"])

    def test_skips_an_answer_when_the_user_asked_something_new(self):
        open(self.sync.VOICE_ON, "w").close()
        self.calls_at(1000)
        self.voice_state = "capture"
        self.write_log(user("first", "1"), claude(text("answer")), TURN_FINISHED)
        self.assertEqual(self.spoken_at(1001), [])
        self.voice_state = "listen"
        self.write_log(user("second", "2"))
        self.assertEqual(self.spoken_at(1002), [])

    def test_sends_the_chat_of_every_session(self):
        folder = os.path.dirname(self.log_path)
        self.session_ids = ["s%d" % number for number in range(30)]
        for session_id in self.session_ids:
            self.log_path = os.path.join(folder, session_id + ".jsonl")
            self.write_log(*[claude(text("a" * 1000))] * 30)
        calls = self.calls_at(1000)
        for session_id in self.session_ids:
            self.assertIn("/push/claude-chat-%s?ttl=120" % session_id, calls)
        # Together they are not bigger than five full chats
        self.assertLess(sum(len(json.dumps(body)) for _, body in self.calls), 5 * self.sync.MAX_TOTAL * 1.2)

    ALERT = "“backend” is waiting for your approval or answer"

    def test_says_once_that_a_session_waits(self):
        open(self.sync.VOICE_ON, "w").close()
        self.calls_at(1000)
        self.waiting = {SESSION: "permission"}
        self.assertEqual(self.spoken_at(1001), [])
        self.assertEqual(self.spoken_at(1004), [self.ALERT])
        self.assertEqual(self.spoken_at(1100), [])
        self.waiting = {}
        self.calls_at(1101)
        self.waiting = {SESSION: "permission"}
        self.calls_at(1102)
        self.assertEqual(self.spoken_at(1105), [self.ALERT])

    def test_says_nothing_if_the_question_is_answered_at_once(self):
        open(self.sync.VOICE_ON, "w").close()
        self.waiting = {SESSION: "permission"}
        self.calls_at(1000)
        self.waiting = {}
        self.assertEqual(self.spoken_at(1004), [])

    def test_an_alert_does_not_interrupt(self):
        open(self.sync.VOICE_ON, "w").close()
        self.calls_at(1000)
        self.write_log(user("first", "1"), working(text("on it")))
        self.assertEqual(self.spoken_at(1001), ["on it"])
        self.waiting = {SESSION: "permission"}
        self.assertEqual(self.spoken_at(1002), [])
        self.assertEqual(self.spoken_at(1006), [])
        self.voice_state = "capture"
        self.assertEqual(self.spoken_at(1030), [])
        self.voice_state = "listen"
        self.assertEqual(self.spoken_at(1031), [self.ALERT])

    def test_no_alert_after_switching_to_the_waiting_session(self):
        open(self.sync.VOICE_ON, "w").close()
        self.session_ids = [SESSION, "second"]
        self.calls_at(1000)
        self.waiting = {SESSION: "permission", "second": "permission"}
        self.calls_at(1001.5)
        self.pick = {"id": "claude:" + SESSION, "at": 1001}  # whole seconds
        self.assertEqual(self.spoken_at(1005), [])
        self.assertEqual(self.spoken_at(1006), [self.ALERT])  # the other one
        self.assertEqual(self.spoken_at(1100), [])

        # It waits again later, and the user may have left since the switch
        self.waiting = {}
        self.calls_at(1101)
        self.waiting = {SESSION: "permission"}
        self.calls_at(1102)
        self.assertEqual(self.spoken_at(1106), [self.ALERT])

    def test_says_what_became_of_a_command(self):
        self.notice = {"text": "Switched to hey Claude", "at": 1000500}
        self.assertEqual(self.spoken_at(1001), [])  # reading is off
        open(self.sync.VOICE_ON, "w").close()
        (said,) = self.spoken_at(1002)
        self.assertNotIn("hey Claude", said)  # it would wake the voice app
        self.assertEqual(self.spoken_at(1003), [])
        self.notice = {"text": "Not found", "at": 1004500}
        self.assertEqual(self.spoken_at(1005), ["Not found"])

        self.notice = {"text": "old", "at": 1010000}
        self.assertEqual(self.spoken_at(1060), [])
        self.notice = {"text": "the user goes on", "at": 1070000}
        self.voice_state = "capture"
        self.assertEqual(self.spoken_at(1071), [])
        self.voice_state = "listen"
        self.assertEqual(self.spoken_at(1072), [])

    def test_an_answer_waits_for_an_announcement(self):
        open(self.sync.VOICE_ON, "w").close()
        self.calls_at(1000)
        self.notice = {"text": "Switched", "at": 1001000}
        self.write_log(user("first", "1"), working(text("on it")))
        self.assertEqual(self.spoken_at(1001), ["Switched"])
        self.assertEqual(self.spoken_at(1003), [])
        self.assertEqual(self.spoken_at(1010), ["on it"])

    def test_no_alert_while_reading_is_off(self):
        self.waiting = {SESSION: "permission"}
        self.calls_at(1000)
        self.assertEqual(self.spoken_at(1010), [])
        open(self.sync.VOICE_ON, "w").close()
        self.assertEqual(self.spoken_at(1020), [])

    def test_says_it_for_each_session_in_turn(self):
        open(self.sync.VOICE_ON, "w").close()
        self.session_ids = [SESSION, "second"]
        self.waiting = {SESSION: "permission", "second": "permission"}
        self.calls_at(1000)
        self.assertEqual(self.spoken_at(1003), [self.ALERT])
        self.assertEqual(self.spoken_at(1004), [])
        self.assertEqual(self.spoken_at(1060), [self.ALERT])

    def test_says_it_for_a_session_without_a_chat_on_the_phone(self):
        open(self.sync.VOICE_ON, "w").close()
        others = ["other-%d" % number for number in range(self.sync.MAX_SESSIONS)]
        self.session_ids = others + ["last"]
        self.waiting = {"last": "permission"}
        self.assertNotIn("/push/claude-chat-last?ttl=120", self.calls_at(1000))
        self.assertEqual(self.spoken_at(1003), [self.ALERT])

    def test_tries_an_alert_again_if_it_could_not_be_sent(self):
        open(self.sync.VOICE_ON, "w").close()
        self.waiting = {SESSION: "permission"}
        self.calls_at(1000)
        with mock.patch.object(self.sync, "notify", side_effect=OSError):
            self.assertIn("/push/claude-chat?ttl=60", self.calls_at(1015))
        self.assertEqual(self.spoken_at(1016), [self.ALERT])
        self.assertEqual(self.spoken_at(1100), [])


if __name__ == "__main__":
    unittest.main()

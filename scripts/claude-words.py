#!/usr/bin/python3
"""Changes the words that start, send and discard a message.

Without options it asks in windows on the Mac (the gear button on the phone does this).
From a terminal: claude-words.py --wake "hey computer, computer" --end "over and out" --cancel "never mind that"
The voice app notices the change within 10 seconds and restarts itself.
"""
import argparse
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WORDS = os.path.join(HERE, "claude-voice-words.json")
KEYS = {"wake": "wake", "end": "send_after_pause", "cancel": "cancel"}
ASK = """on run argv
  tell me to activate
  set r to display dialog (item 1 of argv) default answer (item 2 of argv) with title (item 3 of argv) buttons {(item 4 of argv), (item 5 of argv)} default button 2 cancel button 1
  return text returned of r
end run"""


def split(text):
    return [w for w in (" ".join(p.split()) for p in re.split(r"[,、，\n]", text)) if w]


def core(word):
    return "".join(c for c in word.casefold() if c.isalnum())


def problem(words, text):
    """The message to show if these words cannot work, or None."""
    seen = {}
    for role in ("wake", "send_after_pause", "send_now", "cancel"):
        for w in words.get(role) or []:
            if len(core(w)) < (3 if core(w).isascii() else 2):
                return text["too_short"].format(w)
            if seen.setdefault(core(w), role) != role:
                return text["duplicate"].format(w)
    return None


def save(words):
    with open(os.open(WORDS + ".new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        json.dump(words, f, ensure_ascii=False, indent=2)
    os.replace(WORDS + ".new", WORDS)


def ask(message, answer, text):
    r = subprocess.run(["/usr/bin/osascript", "-e", ASK, message, answer, text["title"], text["close"], text["save"]], capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(1)  # the user closed the window: change nothing
    return r.stdout.rstrip("\n")


def main():
    parser = argparse.ArgumentParser(description="Change the words that start, send and discard a message. Separate several with commas.")
    for option in KEYS:
        parser.add_argument("--" + option)
    args = vars(parser.parse_args())
    with open(os.path.join(HERE, "claude-lang.json"), encoding="utf-8") as f:
        lang = json.load(f)
    with open(WORDS, encoding="utf-8") as f:
        words = json.load(f)
    text = lang["dialog"]
    windows = not any(args.values())
    for option, key in KEYS.items():
        current = words.get(key) or lang["words"][key]
        if not windows:
            words[key] = split(args[option] or "") or current
            continue
        note, answer = "", ", ".join(current)
        while True:
            answer = ask(note + text[option], answer, text)
            words[key] = split(answer) or lang["words"][key]  # empty: back to the default
            wrong = problem(words, text)
            if not wrong:
                break
            note = wrong + "\n\n"
    wrong = problem(words, text)
    if wrong:
        sys.exit(wrong)
    save(words)


if __name__ == "__main__":
    main()

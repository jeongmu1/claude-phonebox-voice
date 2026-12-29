#!/usr/bin/python3
"""Changes the words that start, send and discard a message.

Without options it asks in windows on the Mac (the gear button on the phone does this).
From a terminal:

  claude-words.py --wake "hey computer, computer" --end "over and out" --cancel "never mind that"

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

# Option on the command line -> key in claude-voice-words.json
KEYS = {"wake": "wake", "end": "send_after_pause", "cancel": "cancel"}

# All words that make the voice app do something
ROLES = ("wake", "send_after_pause", "send_now", "cancel")

# Shorter words are heard by accident too often.
# A Korean, Japanese or Chinese character says more than a letter, so fewer are enough
MIN_LETTERS = 3
MIN_LETTERS_NOT_ASCII = 2

# Shows a window with a text field. The text comes in as arguments, so it is never run as code
ASK = """on run argv
  set {question, currentWords, windowTitle, closeButton, saveButton} to argv
  tell me to activate
  set reply to display dialog question ¬
    default answer currentWords ¬
    with title windowTitle ¬
    buttons {closeButton, saveButton} ¬
    default button 2 ¬
    cancel button 1
  return text returned of reply
end run"""


def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save(words):
    """Write the words so that only the user can read them. The voice app never sees a half-written file."""
    new = WORDS + ".new"
    descriptor = os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with open(descriptor, "w", encoding="utf-8") as f:
        json.dump(words, f, ensure_ascii=False, indent=2)
    os.replace(new, WORDS)


def split(text):
    """Turn "hey  computer, computer" into ["hey computer", "computer"]."""
    parts = [" ".join(part.split()) for part in re.split(r"[,、，\n]", text)]
    return [part for part in parts if part]


def core(word):
    """What counts when words are compared: no capitals, spaces or punctuation."""
    return "".join(character for character in word.casefold() if character.isalnum())


def problem(words, text, roles=ROLES):
    """The message to show if the words of these roles cannot work, or None."""
    role_of = {}
    for role in ROLES:
        for word in words.get(role) or []:
            letters = core(word)
            if role in roles and len(letters) < (MIN_LETTERS if letters.isascii() else MIN_LETTERS_NOT_ASCII):
                return text["too_short"].format(word)
            other = role_of.setdefault(letters, role)
            if other != role and (role in roles or other in roles):
                return text["duplicate"].format(word)
    return None


def ask(question, current_words, text):
    result = subprocess.run(
        [
            "/usr/bin/osascript",
            "-e",
            ASK,
            question,
            current_words,
            text["title"],
            text["close"],
            text["save"],
        ],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        sys.exit(1)  # the user closed the window: change nothing
    return result.stdout.rstrip("\n")


def change_from_options(words, options, defaults):
    for option, key in KEYS.items():
        current = words.get(key) or defaults[key]
        words[key] = split(options[option] or "") or current


def change_in_windows(words, defaults, text):
    """Ask for each kind of word, again if the answer cannot work."""
    for option, key in KEYS.items():
        answer = ", ".join(words.get(key) or defaults[key])
        question = text[option]
        while True:
            answer = ask(question, answer, text)
            words[key] = split(answer) or defaults[key]  # empty: back to the default
            # A problem with another kind of word cannot be solved in this window
            wrong = problem(words, text, [key])
            if not wrong:
                break
            question = wrong + "\n\n" + text[option]


def parse_options():
    parser = argparse.ArgumentParser(
        description="Change the words that start, send and discard a message. Separate multiple phrases with commas."
    )
    for option in KEYS:
        parser.add_argument("--" + option)
    return vars(parser.parse_args())


def main():
    options = parse_options()
    lang = read_json(os.path.join(HERE, "claude-lang.json"))
    words = read_json(WORDS)
    text = lang["dialog"]

    if any(options.values()):
        change_from_options(words, options, lang["words"])
    else:
        change_in_windows(words, lang["words"], text)

    # The file may have changed while the windows were open, so replace only these words
    words = dict(read_json(WORDS), **{key: words[key] for key in KEYS.values()})
    wrong = problem(words, text)
    if wrong:
        sys.exit(wrong)
    save(words)


if __name__ == "__main__":
    main()

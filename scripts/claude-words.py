#!/usr/bin/python3
"""Changes the words that start, send and discard a message, the lists that help recognition, the language
and two switches.

Without options it asks in windows on the Mac (the gear button on the phone does this).
The words that start, send and discard a message can also be changed from a terminal:

  claude-words.py --wake "hey computer, computer" --end "over and out" --cancel "never mind that"

The voice app notices the change within 10 seconds and restarts itself.
"""
import argparse
import glob
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WORDS = os.path.join(HERE, "claude-voice-words.json")

LANGUAGE = os.path.join(HERE, "claude-lang.json")
SOURCE = os.path.join(HERE, "claude-phonebox-voice")  # the installer and all languages
APP = os.path.join(HERE, "ClaudeListen.app", "Contents", "MacOS", "ClaudeListen")

# Option on the command line -> key in claude-voice-words.json
KEYS = {"wake": "wake", "end": "send_after_pause", "cancel": "cancel"}

# Settings that are on or off. The learning switch is not here, because it has its own button
SWITCHES = ("chime", "lower_music")

# All words that make the voice app do something
ROLES = ("wake", "send_after_pause", "send_now", "cancel")

# Shorter words are heard by accident too often.
# A Korean, Japanese or Chinese character says more than a letter, so fewer are enough
MIN_LETTERS = 3
MIN_LETTERS_NOT_ASCII = 2

# The windows. Their text comes in as arguments, so it is never run as code

# Asks what to change. The answer is empty if the user is done
CHOOSE = """on run argv
  set {question, windowTitle, doneButton, changeButton} to items 1 thru 4 of argv
  set choices to items 5 thru -1 of argv
  tell me to activate
  set chosen to choose from list choices ¬
    with prompt question ¬
    with title windowTitle ¬
    default items {item 1 of choices} ¬
    OK button name changeButton ¬
    cancel button name doneButton
  if chosen is false then return ""
  return item 1 of chosen
end run"""

# Asks for a few words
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

# Shows a message. With two buttons, the first one closes everything
TELL = """on run argv
  set {message, windowTitle} to items 1 thru 2 of argv
  set windowButtons to items 3 thru -1 of argv
  tell me to activate
  if (count windowButtons) is 1 then
    display dialog message with title windowTitle buttons windowButtons default button 1
  else
    display dialog message with title windowTitle buttons windowButtons default button 2 cancel button 1
  end if
  return ""
end run"""

# Asks for a long list. The window of ASK grows with its text until it fills the screen, and Return closes it.
# This one scrolls, and Return starts a new line
ASK_LIST = """
ObjC.import("AppKit")
ObjC.import("stdlib")

function run([question, currentText, windowTitle, closeButton, saveButton]) {
  const app = $.NSApplication.sharedApplication
  app.setActivationPolicy($.NSApplicationActivationPolicyAccessory)

  // Never visible, but Command-Z, X, C, V and A only work if a menu has them
  const editMenu = $.NSMenu.alloc.init
  const shortcuts = { "undo:": "z", "redo:": "Z", "cut:": "x", "copy:": "c", "paste:": "v", "selectAll:": "a" }
  for (const action in shortcuts) {
    editMenu.addItemWithTitleActionKeyEquivalent(action, action, shortcuts[action])
  }
  const editItem = $.NSMenuItem.alloc.init
  editItem.submenu = editMenu
  app.mainMenu = $.NSMenu.alloc.init
  app.mainMenu.addItem(editItem)

  const scrollView = $.NSTextView.scrollableTextView
  scrollView.frame = $.NSMakeRect(0, 0, 400, 300)
  scrollView.borderType = $.NSBezelBorder
  const field = scrollView.documentView
  field.font = $.NSFont.systemFontOfSize(13)
  field.allowsUndo = true
  // Keep exactly what the user types
  field.richText = false
  field.automaticQuoteSubstitutionEnabled = false
  field.automaticDashSubstitutionEnabled = false
  field.automaticTextReplacementEnabled = false
  field.automaticSpellingCorrectionEnabled = false
  field.string = currentText

  const alert = $.NSAlert.alloc.init
  alert.messageText = windowTitle
  alert.informativeText = question
  alert.accessoryView = scrollView
  alert.addButtonWithTitle(saveButton)
  alert.addButtonWithTitle(closeButton).keyEquivalent = String.fromCharCode(27)  // Escape
  alert.layout
  alert.window.initialFirstResponder = field
  app.activateIgnoringOtherApps(true)
  if (alert.runModal != $.NSAlertFirstButtonReturn) $.exit(1)
  return field.string.js
}
"""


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
    parts = [" ".join(part.split()) for part in re.split(r"[,、，\n\u2028]", text)]
    return [part for part in parts if part]


def core(word):
    """What counts when words are compared: no capitals, spaces or punctuation."""
    return "".join(character for character in word.casefold() if character.isalnum())


def problem(words, text, roles):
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


def ask(script, *arguments, language="AppleScript"):
    """Show a window and return the answer."""
    command = ["/usr/bin/osascript", "-l", language, "-e", script, *arguments]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        sys.exit(1)  # the user closed the window: change nothing
    return result.stdout.rstrip("\n")


def ask_list(question, current_text, text):
    buttons = (text["close"], text["save"])
    return ask(ASK_LIST, question, current_text, text["title"], *buttons, language="JavaScript")


# Each of these returns the changed keys of claude-voice-words.json


def change_from_options(words, options, defaults):
    changes = {}
    for option, key in KEYS.items():
        current = words.get(key) or defaults[key]
        changes[key] = split(options[option] or "") or current
    return changes


def change_commands(words, defaults, text):
    """Ask for each kind of word, again if the answer cannot work."""
    words = dict(words)
    for option, key in KEYS.items():
        answer = ", ".join(words.get(key) or defaults[key])
        question = text[option]
        while True:
            answer = ask(ASK, question, answer, text["title"], text["close"], text["save"])
            words[key] = split(answer) or defaults[key]  # empty: back to the default
            # A problem with another kind of word cannot be solved in this window
            wrong = problem(words, text, [key])
            if not wrong:
                break
            question = wrong + "\n\n" + text[option]
    return {key: words[key] for key in KEYS.values()}


def change_vocabulary(words, defaults, text):
    current = "\n".join(words.get("vocabulary") or defaults["vocabulary"])
    answer = ask_list(text["vocabulary"], current, text)
    if answer == current:
        return {}  # a phrase with a comma, added by hand, stays whole
    vocabulary = split(answer) or defaults["vocabulary"]  # the voice app does the same with an empty list
    return {"vocabulary": list(dict.fromkeys(vocabulary))}


def change_corrections(words, defaults, text):
    """Ask for the corrections, again if a line cannot work."""
    current = words.get("corrections", defaults["corrections"])
    answer = "\n".join("%s = %s" % pair for pair in current.items())
    question = text["corrections"]
    while True:
        answer = ask_list(question, answer, text)
        corrections, wrong = read_corrections(answer, text)
        if not wrong:
            return {"corrections": corrections}
        question = wrong + "\n\n" + text["corrections"]


def read_corrections(answer, text):
    """Turn lines of "heard = meant" into a dictionary. Also returns the message to show if a line cannot work."""
    corrections = {}
    meanings = {}  # the voice app ignores capitals in what it heard
    for line in answer.splitlines():
        if not line.strip():
            continue
        # Japanese and Chinese keyboards may type a wide "="
        found = re.fullmatch(r"\s*([^\s=＝][^=＝]*?)\s*[=＝]\s*(\S.*?)\s*", line)
        if not found:
            return None, text["not_a_correction"].format(line.strip())
        heard, meant = found.groups()
        if meanings.setdefault(heard.casefold(), meant) != meant:
            return None, text["duplicate"].format(heard)
        corrections[heard] = meant
    return corrections, None


def change_language(text):
    """Ask for a language and install it. The installer keeps the words of the old one."""
    names = {}
    for path in sorted(glob.glob(os.path.join(SOURCE, "lang", "*.json"))):
        lang = read_json(path)
        names[lang["name"]] = lang
    chosen = ask(CHOOSE, text["choose_language"], text["title"], text["close"], text["change"], *names)
    if not chosen:
        return
    if speech_missing(names[chosen]["locale"]):
        ask(TELL, text["no_speech"].format(chosen), text["title"], text["close"], text["change"])

    installer = os.path.join(SOURCE, "install-claude-phonebox-voice")
    # Also for the current language, because the last change may have stopped half way.
    # Any version, because the add-on is already in use with this PhoneBox
    command = ["/usr/bin/python3", installer, "--any-version", "--lang", names[chosen]["lang"]]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        # The last lines say what went wrong
        problem_text = "\n".join(result.stderr.strip().splitlines()[-3:])
        ask(TELL, problem_text, text["title"], text["done"])


def speech_missing(locale):
    """Whether the voice app says that this Mac cannot recognize the language yet. Without an answer, no."""
    try:
        result = subprocess.run([APP, "--can-recognize", locale], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.stdout.strip() == "no"


def save_changes(changes, text):
    # The file may have changed while the windows were open, so replace only what was asked
    words = dict(read_json(WORDS), **changes)
    wrong = problem(words, text, changes)
    if wrong:
        sys.exit(wrong)
    save(words)


def change_in_windows():
    """Ask what to change and change it, until the user is done."""
    while True:
        lang = read_json(LANGUAGE)  # every time, because it can be changed here
        defaults = lang["words"]
        text = lang["dialog"]
        windows = {
            text["choose_commands"]: change_commands,
            text["choose_vocabulary"]: change_vocabulary,
            text["choose_corrections"]: change_corrections,
        }
        language = text["language"].format(lang["name"])
        words = read_json(WORDS)
        switches = {}  # shown in the list -> what choosing it changes
        for key in SWITCHES:
            is_on = words.get(key) is not False  # the voice app takes a missing setting as on
            switches[text[key].format(text["on"] if is_on else text["off"])] = {key: not is_on}

        choices = [*windows, *switches, language]
        chosen = ask(CHOOSE, text["choose"], text["title"], text["done"], text["change"], *choices)
        if chosen in switches:
            save_changes(switches[chosen], text)
        elif chosen == language:
            change_language(text)
        elif chosen:
            save_changes(windows[chosen](read_json(WORDS), defaults, text), text)
        else:
            return


def parse_options():
    parser = argparse.ArgumentParser(
        description="Change the words that start, send and discard a message. Separate multiple phrases with commas."
    )
    for option in KEYS:
        parser.add_argument("--" + option)
    return vars(parser.parse_args())


def main():
    options = parse_options()
    if any(options.values()):
        lang = read_json(LANGUAGE)
        save_changes(change_from_options(read_json(WORDS), options, lang["words"]), lang["dialog"])
    else:
        change_in_windows()


if __name__ == "__main__":
    main()

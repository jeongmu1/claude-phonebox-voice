# claude-phonebox-voice

**English** | [한국어](README.ko.md) | [日本語](README.ja.md)

Turn a spare phone into a Claude Code screen you can talk to. An add-on for [PhoneBox](https://github.com/ersinkoc/phonebox).

> "Hey Claude, run the tests and fix what fails, over and out."

- **Chat view**: follow your running Claude Code sessions live on the phone.
- **Voice input**: your words go to the session you picked, without switching the terminal tab you are looking at.
- **Read aloud**: the phone reads Claude's answer when it finishes.

This is a personal project, not affiliated with PhoneBox or Anthropic.

## Requirements

- A Mac that supports on-device speech recognition for your language (older macOS versions and Intel Macs are untested)
- Claude Code running in the built-in Terminal app. iTerm2 and sessions inside tmux are not supported.
- [PhoneBox](https://github.com/ersinkoc/phonebox) installed and connected on both the Mac and the phone
- Xcode Command Line Tools (`xcode-select --install`)

## Install

With PhoneBox running, run this in the project folder:

```sh
/usr/bin/python3 install.py --lang en
```

1. Open the `Claude Voice` page on the phone.
2. Tap the listening button.
3. Allow microphone, speech recognition and Terminal control if your Mac asks.

`--lang` accepts `en`, `ko` or `ja`. Without it, the installer keeps the installed language, or uses your Mac's language the first time. Run it again to update or to change the language. Your page layout and wake words are kept.

Your previous PhoneBox settings are saved to `~/Library/Application Support/PhoneBox/settings-backup-*.json`. They contain personal settings, so do not share them.

To uninstall:

```sh
/usr/bin/python3 install.py --uninstall
```

## What to say

| Say | Result |
|---|---|
| "Hey Claude …" | Starts taking dictation |
| "… over and out" or "… end message" | Sends after 0.8 seconds of silence |
| "Cancel message" | Discards it |
| "Hey Claude, switch to the backend session, over and out" | Switches to the session with the closest title or project name, and brings its tab to the front |
| "Hey Claude, switch to the next session, over and out" | Switches to the next session |

Change the words in `~/Library/Application Support/PhoneBox/scripts/claude-voice-words.json`, then turn listening off and on. To improve recognition, edit two more lists in the same file:

- `vocabulary`: words you use often, such as product and library names. The names of your open sessions are added automatically. About 100 phrases are used in total, the first ones first.
- `corrections`: words that keep coming out wrong, as `"what it writes": "what you mean"`.

```json
"vocabulary": ["Kubernetes", "Terraform"],
"corrections": { "cube control": "kubectl" }
```

Unusual words you use often are also learned automatically, up to 30. A word is learned only if both you and Claude used it in at least three messages in recent sessions. Everyday words, addresses, paths, code, numbers and messages that mention passwords or tokens are skipped. Learned words only help recognition and never change what you said. See them in `claude-voice-learned.json` next to the words file, block one with `never_learn`, or turn learning on and off with the 📖 button next to the listening button. Turning it off deletes the learned words.

Set `"lower_music": false` to keep the volume unchanged while you speak.

## What it reads, stores and sends

| | |
|---|---|
| Reads | Claude Code session logs in `~/.claude/projects`, PhoneBox's session list and settings, and the microphone while listening is on |
| Stores | Its scripts, your wake words, learned words, the chosen session and, for a moment, the message being sent, plus a short log of when listening was interrupted (never what was said), all in PhoneBox's `scripts` folder. Settings backups go in the PhoneBox folder. |
| Sends | Nothing outside your Mac, except chat text and status to your paired phone through PhoneBox. What you say goes to Claude Code, which works as usual. |

## Security

- Speech is recognized on the Mac only. Anything said before the wake word is not stored or sent.
- **It does not recognize who is speaking.** While listening is on, anyone nearby can give Claude instructions. Be careful with sessions that skip permission prompts.
- Your conversations are visible on the phone. Text that looks like a password or token is hidden, but this is not perfect.
- Listening stops when the Mac's screen locks or the phone is disconnected for 5 minutes.
- If the session's input box has unsent text, your words are added to it and sent together.

## Add a language

1. Copy `lang/en.json` to a new file named with the language code, such as `lang/de.json`.
2. Translate the text, and set `lang`, `locale`, the wake words and the `switch` pattern. The first group in `switch` must capture the session name.
3. Add sample phrases to `tests/test_languages.py` and run `/usr/bin/python3 tests/test_languages.py`.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Report security problems as described in [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE)

# Contributing

Issues and pull requests are welcome in English. For anything bigger than a small fix, open an issue first so we can agree on the approach.

## Good places to help

- Test or improve a language by actually speaking it
- Add a language (see the README)
- Support for other terminals, such as iTerm2
- Testing on other macOS versions and Intel Macs

## Working on it

You need a Mac with the Xcode Command Line Tools. There are no other dependencies, and it should stay that way.

```sh
sh tests/run.sh
```

The tests use a temporary home folder and a fake PhoneBox. They do not touch your own setup. `install-claude-phonebox-voice` does change your PhoneBox, and saves a backup first.

## How it fits together

```
microphone -> app/ -> claude-send.sh -> Terminal tab of the chosen Claude session
Claude session logs -> claude-chat-sync.py -> PhoneBox -> pages/ on the phone
```

| Path | What it does |
|---|---|
| `app/Listener.swift` | Connects the parts, follows the message being dictated and decides when to send it. Start here for the overall flow |
| `app/Speech.swift` | Decides what was said: wake word, end word, cancel, switch. Start here for recognition bugs |
| `app/SpeechRecognizer.swift`, `AudioFeed.swift`, `ExpectedWords.swift` | Microphone and on-device recognition, audio between two requests, phrases to expect |
| `app/MessageSender.swift`, `Sessions.swift` | Sends a message or switches session, finds a session by its spoken name |
| `app/PhoneStatus.swift` | Reports the status to the phone |
| `app/Buttons.swift`, `scripts/claude-button.sh` | Pass on the message buttons of the voice page to the running app |
| `app/Settings.swift`, `PhoneBox.swift`, `Sound.swift`, `Support.swift` | Language and words files, local API calls, sounds and volume, small helpers |
| `scripts/claude-send.sh` | Types a message into a session without showing its tab |
| `scripts/claude-target.sh` | Remembers which session gets speech. Does not touch the windows on the Mac |
| `scripts/claude-chat-sync.py` | Sends chats to the phone, hides secrets, reads answers aloud |
| `scripts/claude-words.py` | Changes the wake, end and cancel words, the lists that help recognition, the language and two switches |
| `scripts/claude-learn.py` | Picks unusual words to help recognition |
| `pages/chat.*`, `pages/listen.*` | Phone pages, each as `.html`, `.css` and `.js`. The installer joins them, because a PhoneBox widget holds a single text. `chat` serves both pages; the voice parts are in `startVoice()`. The chat page also holds `listen`, as the bar for talking |
| `lang/*.json` | All text, wake words and speech patterns |
| `README.*`, `docs/guide.*` | Setup and first steps, and how to use everything else. Each in English, Korean and Japanese |
| `setup.sh` | Downloads the latest release and runs its installer. This is the one-line install in the README. `.github/workflows/release.yml` attaches the file it downloads to every published release |
| `install-claude-phonebox-voice` | Puts everything in place. Also holds the removal code |
| `uninstall-claude-phonebox-voice` | Removes the add-on by calling `install-claude-phonebox-voice` |

The app, scripts and pages talk through small files in PhoneBox's `scripts` folder and through PhoneBox's push keys `claude-voice`, `claude-chat` and `claude-chat-<session>`.

## Rules

- **Nothing leaves the Mac except to the paired phone.** No analytics, no cloud speech, no new network requests.
- **Never pass speech or chat text to a shell as code.** Pass it as data, and check that the target is a running Claude session before sending.
- Show chat text in pages with `textContent`, never `innerHTML`.
- Do not change the visible Terminal tab unless the user asked for it.
- Put user-facing text in `lang/`, in every language. Say so in the pull request if a translation needs a native speaker.
- Write code comments and commit messages in English. Keep each pull request to one topic.

A maintainer reviews every pull request before merging. By contributing, you agree that your work is released under the [MIT license](LICENSE).

<h1><img src="docs/images/banner.en.svg" alt="claude-phonebox-voice: A phone shows a Claude Code chat and takes dictation" width="100%"></h1>

**English** | [한국어](README.ko.md) | [日本語](README.ja.md)

Turn a spare phone into a Claude Code screen you can talk to. An add-on for [PhoneBox](https://github.com/ersinkoc/phonebox).

> "Hey Claude, run the tests and fix what fails, over and out."

- **Chat view**: follow all running Claude Code sessions live on the phone, and close the ones you no longer need.
- **Voice input**: your words go to the session you picked, without switching the terminal tab you are looking at.
- **Read aloud**: the phone reads Claude's answer when it finishes, and its first reply if it goes on working.
- **Waiting sessions**: the phone shows and says when a session needs your approval or answer.

| A message is dictated. Say the end word or tap Send | The edge is red while a session waits for you |
|---|---|
| ![The chat card while a message is dictated](docs/images/talking.png) | ![The chat card with a red edge](docs/images/waiting.png) |

This is a personal project, not affiliated with PhoneBox or Anthropic.

## Requirements

- A Mac with on-device speech recognition for your language (older macOS versions and Intel Macs are untested). If your language is not ready, add it in **System Settings > Keyboard > Dictation** and wait for the download.
- Claude Code running in the built-in Terminal app. iTerm2 and sessions inside tmux are not supported.
- An Android phone with PhoneBox 0.13 (see step 1). Tested with 0.13.7 on an Apple Silicon Mac.
- Xcode Command Line Tools (`xcode-select --install`)

## Install

### 1. Set up PhoneBox

[PhoneBox](https://github.com/ersinkoc/phonebox) is a free app that shows pages from your Mac on a spare Android phone. Skip this step if your phone already shows them.

1. Install it on the Mac. This is PhoneBox's own setup script:

   ```sh
   curl -fsSL https://raw.githubusercontent.com/ersinkoc/phonebox/main/setup.sh | bash
   ```

2. Install its app on the phone and connect the two over USB or Wi-Fi, as described in [Connect the phone](https://github.com/ersinkoc/phonebox#2-connect-the-phone). The phone app is not in any app store.
3. Check that the phone shows PhoneBox pages.

### 2. Install this add-on

With PhoneBox running, paste this into Terminal:

```sh
curl -fsSL https://raw.githubusercontent.com/jeongmu1/claude-phonebox-voice/main/setup.sh | bash
```

It downloads the latest release and builds the voice app on your Mac. Its files stay in PhoneBox's `scripts` folder. In the PhoneBox settings, which are backed up first, it adds two pages and the shortcuts they use, and hides these from your [shortcut grids](docs/guide.md#shortcuts). You can read [setup.sh](setup.sh) first.

Or ask Claude Code to do it:

> Install https://github.com/jeongmu1/claude-phonebox-voice on this Mac. Read its README first, check that PhoneBox is set up, and tell me what I need to do on the phone.

### 3. Start talking

1. Start Claude Code in Terminal.
2. Open the `Claude Voice` page on the phone.
3. Tap the listening button.
4. Allow microphone, speech recognition and Terminal control if your Mac asks. If you denied the microphone or speech recognition, the matching page of System Settings opens when you turn listening on.
5. To hear answers read aloud, turn on **Settings > General > Display > Let notifications speak** in PhoneBox. If you hear nothing, choose another text-to-speech engine in the phone's Android settings and restart the PhoneBox app on the phone.

You can also talk from the `Claude` page with the 🎙️ button in its corner.

### Update or remove

To update, paste the install line again. Your language, page layout and words are kept. Options of the installer are in the [guide](docs/guide.md#language-and-install-options).

Your previous PhoneBox settings are saved to `~/Library/Application Support/PhoneBox/settings-backup-*.json`. They contain personal settings, so do not share them.

To remove this add-on, turn listening off first, then run this. It deletes the add-on's pages, buttons, voice app and saved words. PhoneBox and your other pages stay.

```sh
curl -fsSL https://raw.githubusercontent.com/jeongmu1/claude-phonebox-voice/main/setup.sh | bash -s -- --uninstall
```

## What to say

| Say | Result |
|---|---|
| "Hey Claude …" | Starts taking dictation |
| "… over and out" or "… end message" | Sends after 0.8 seconds of silence |
| "… cancel message" | Discards it after 0.8 seconds of silence |
| "Hey Claude, switch to the waiting session, over and out" | Switches to a session that waits for your approval or answer. Answer it in Terminal |

Switching between sessions, your own words, reading aloud and everything else is in the **[guide](docs/guide.md)**.

## What it reads, stores and sends

| | |
|---|---|
| Reads | Claude Code session logs in `~/.claude/projects`, PhoneBox's session list and settings, and the microphone while listening is on |
| Stores | Its scripts, a copy of its installer, your wake words, learned words, the chosen session and, for a moment, the message being sent, plus a short log of when listening was interrupted (never what was said), all in PhoneBox's `scripts` folder. Settings backups go in the PhoneBox folder. PhoneBox itself keeps the recent chat sent to the phone in its `data.json`, so do not share that file |
| Sends | Nothing outside your Mac, except chat text and status to your paired phone through PhoneBox. Answers are read aloud by the text-to-speech engine chosen on the phone, and some engines use the internet; the 🔊 button turns reading off. What you say goes to Claude Code, which works as usual. The add-on does not report installs or use. GitHub only counts how often each release file is downloaded |

## Security

- Speech is recognized on the Mac only. Anything said before the wake word is not stored or sent.
- **It does not recognize who is speaking.** While listening is on, anyone nearby can give Claude instructions. Be careful with sessions that skip permission prompts.
- Your conversations are visible on the phone. Text that looks like a password or token is hidden, but this is not perfect.
- Listening stops when the Mac's screen locks or the phone is disconnected for 5 minutes.
- If the session's input box has unsent text, your words are added to it and sent together.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Report security problems as described in [SECURITY.md](SECURITY.md). To add a language, see the [guide](docs/guide.md#add-a-language).

## License

[MIT](LICENSE)

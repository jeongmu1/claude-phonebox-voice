# claude-phonebox-voice

**English** | [한국어](README.ko.md) | [日本語](README.ja.md)

Turn a spare phone into a Claude Code screen you can talk to. An add-on for [PhoneBox](https://github.com/ersinkoc/phonebox).

> "Hey Claude, run the tests and fix what fails, over and out."

- **Chat view**: follow up to five running Claude Code sessions live on the phone.
- **Voice input**: your words go to the session you picked, without switching the terminal tab you are looking at.
- **Read aloud**: the phone reads Claude's answer when it finishes, and its first reply if it goes on working.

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

It downloads the latest release and builds the voice app on your Mac. Everything stays in PhoneBox's `scripts` folder. You can read [setup.sh](setup.sh) first.

Or ask Claude Code to do it:

> Install https://github.com/jeongmu1/claude-phonebox-voice on this Mac. Read its README first, check that PhoneBox is set up, and tell me what I need to do on the phone.

### 3. Start talking

1. Start Claude Code in Terminal.
2. Open the `Claude Voice` page on the phone.
3. Tap the listening button.
4. Allow microphone, speech recognition and Terminal control if your Mac asks. If you denied the microphone or speech recognition, the matching page of System Settings opens when you turn listening on.
5. To hear answers read aloud, turn on **Settings > General > Display > Let notifications speak** in PhoneBox. If you hear nothing, choose another text-to-speech engine in the phone's Android settings and restart the PhoneBox app on the phone.

You can also talk from the `Claude` page: tap 🎙️ in the corner of the chat to open a bar with the same buttons. Tap it again to close the bar. Listening stays on, and 🎙️ has a green dot while it does. The bar is closed again when the page reloads, for example when you turn the phone.

### Update or remove

To update, paste the install line again.

The installer asks for your language the first time and keeps it afterward. To change it later, tap ⚙️ on the voice page. To skip the question, put `-s -- --lang ja` after `bash`. The languages are `en`, `zh`, `es`, `fr`, `de`, `pt`, `ja` and `ko`. Your page layout and wake words are kept. The installer stops on PhoneBox versions it has not been tested with; add `--any-version` in the same way to try anyway.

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
| "Hey Claude, stop" | Stops the answer being read aloud. Nothing is sent |
| "Hey Claude, switch to the backend session, over and out" | Switches to the session with the closest title or project name |
| "Hey Claude, switch to the next session, over and out" | Switches to the next session |
| "Hey Claude, switch to the waiting session, over and out" | Switches to a session that waits for your approval or answer. Answer it in Terminal |

If the end word is misheard, tap **Send** or **Discard** on the voice page. The buttons appear while you dictate and act right away.

Nothing is sent while Claude waits for your approval or an answer. Choose in Terminal instead, because sending would also press Return and accept the highlighted answer. Then tap **Send again** on the voice page. The button appears when a message could not be sent and stays for up to 5 minutes, or until you start a new message. Until then the message is kept in memory only.

While any session waits, the edge of the chat is red. With 🔊 on, the phone also says once which session it is, after about 3 seconds and not while you speak or an answer is being read.

Default words in each language:

| Language | Start | Send | Discard |
|---|---|---|---|
| English | hey Claude | over and out | cancel message |
| Chinese (Simplified) | 克劳德 | 说完了 | 取消语音输入 |
| Spanish | oye Claude | cambio y fuera | cancelar mensaje |
| French | dis Claude | fin de transmission | annule ce message |
| German | hey Claude | Ende der Durchsage | Diktat abbrechen |
| Portuguese (Brazil) | ei Claude | câmbio desligo | cancelar mensagem |
| Japanese | クロード | 以上 | 音声キャンセル |
| Korean | 클로드 | 전송 | 음성취소 |

Most languages have only been checked with written samples, not with real speech. If a phrase in your language is misheard or sounds odd, please open an issue.

**Use your own words.** Tap ⚙️ on the voice page and a window opens on your Mac. There you can change the words that start, send and discard a message, and improve recognition with two lists:

- **Words to recognize better**: words you use often, such as product and library names. The names of your open sessions are added automatically. About 100 phrases are used in total, the first ones first.
- **Corrections**: words that keep coming out wrong, one per line, such as `cube control = kubectl`.

The words that start, send and discard a message can also be changed in Terminal:

```sh
~/Library/Application\ Support/PhoneBox/scripts/claude-words.py --wake "hey computer" --end "over and out" --cancel "cancel message"
```

Pick phrases you would not say otherwise. The change takes effect within about 10 seconds. All settings are in `~/Library/Application Support/PhoneBox/scripts/claude-voice-words.json`.

Unusual words you use often are also learned automatically, up to 30. A word is learned only if both you and Claude used it in at least three messages in recent sessions. Everyday words, addresses, paths, code, numbers and messages that mention passwords or tokens are skipped. Learned words only help recognition and never change what you said. See them in `claude-voice-learned.json` next to the words file, block one with `never_learn`, or turn learning on and off with the 📖 button next to the listening button. Turning it off deletes the learned words.

To stop an answer while it is read aloud, say "Hey Claude, stop" or tap ⏹ next to 🔊. The next answer is read again. ⏹ may stay for a moment after the answer ends.

The volume is lowered while you speak. The ⚙️ window also has switches for this and for the sounds when a message starts and is sent.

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

## Add a language

1. Copy `lang/en.json` to a new file named with the language code, such as `lang/it.json`.
2. Translate the text, and set `lang`, `name` (shown in the installer), `locale`, the wake words and the `switch` pattern. Set `spaces` to false if the language has no spaces between words. The capture group that matches in `switch` must contain the session name. `switch_not` finds sentences that go on with another instruction, which are sent as a message; it may be empty. `next` and `waiting` are the names for the next session and for one that waits for an answer, as they come out of `switch`.
3. Add sample phrases to `tests/speech/it.json` and run `sh tests/run.sh`.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Report security problems as described in [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE)

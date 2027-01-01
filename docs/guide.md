# Using claude-phonebox-voice

Setup and the first steps are in the [README](../README.md).

## Talk from the chat page

You can also talk from the `Claude` page: tap 🎙️ in the corner of the chat to open a bar with the same buttons. Tap it again to close the bar. Listening stays on, and 🎙️ has a green dot while it does. The bar is closed again when the page reloads, for example when you turn the phone.

## Many sessions

Every running session has a tab. Swipe over the tabs to see the others. With more than five sessions, the chats go back less far.

Tap ✕ on the tab you are looking at to close it. You are asked first:

- **End session** ends Claude on the Mac, also if it is working. Terminal stays open, and `claude --resume` continues the chat later.
- **Hide tab** only takes the tab away. It comes back when the session starts to work or waits for you, and when you switch to it by voice. Tap the button with the number of hidden tabs, such as **+2**, and choose the one you want back. They also come back when the page reloads, for example when you turn the phone.

If another session waits for you, the line below the chat names it. Tap the line to see that session.

## What to say

| Say | Result |
|---|---|
| "Hey Claude …" | Starts taking dictation |
| "… over and out" or "… end message" | Sends after 0.8 seconds of silence |
| "… cancel message" | Discards it after 0.8 seconds of silence |
| "Hey Claude, stop" | Stops the answer being read aloud. Nothing is sent |
| "Hey Claude, switch to the backend session, over and out" | Switches to the session with the closest title or project name. Words that sound alike count too, also if the name is written in another script |
| "Hey Claude, switch to the next session, over and out" | Switches to the next session |
| "Hey Claude, switch to the waiting session, over and out" | Switches to a session that waits for your approval or answer. Answer it in Terminal |

If the end word is misheard, tap **Send** or **Discard** on the voice page. The buttons appear while you dictate and act right away.

## When a message is not sent

Nothing is sent while Claude waits for your approval or an answer. Choose in Terminal instead, because sending would also press Return and accept the highlighted answer. Then tap **Send again** on the voice page. The button appears when a message could not be sent and stays for up to 5 minutes, or until you start a new message. Until then the message is kept in memory only.

## Hear what happened

A switch and a sent message have different sounds. With 🔊 on, the phone also says which session you switched to, or why a message was not sent.

## When a session waits for you

While any session waits, the edge of the chat is red. With 🔊 on, the phone also says once which session it is, after about 3 seconds and not while you speak or an answer is being read. A session that was already waiting when you turn 🔊 on is not announced, and neither is one you have just switched to by voice.

## Default words in each language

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

## Use your own words

Tap ⚙️ on the voice page and a window opens on your Mac. There you can change the words that start, send and discard a message, and improve recognition with two lists:

- **Words to recognize better**: words you use often, such as product and library names. The names of your open sessions are added automatically. About 100 phrases are used in total, the first ones first.
- **Corrections**: words that keep coming out wrong, one per line, such as `cube control = kubectl`.

The words that start, send and discard a message can also be changed in Terminal:

```sh
~/Library/Application\ Support/PhoneBox/scripts/claude-words.py --wake "hey computer" --end "over and out" --cancel "cancel message"
```

Pick phrases you would not say otherwise. The change takes effect within about 10 seconds. All settings are in `~/Library/Application Support/PhoneBox/scripts/claude-voice-words.json`.

## Words it learns

Unusual words you use often are also learned automatically, up to 30. A word is learned only if both you and Claude used it in at least three messages in recent sessions. Everyday words, addresses, paths, code, numbers and messages that mention passwords or tokens are skipped. Learned words only help recognition and never change what you said. See them in `claude-voice-learned.json` next to the words file, block one with `never_learn`, or turn learning on and off with the 📖 button next to the listening button. Turning it off deletes the learned words.

## Reading aloud

To stop an answer while it is read aloud, say "Hey Claude, stop" or tap ⏹ next to 🔊. The next answer is read again. ⏹ may stay for a moment after the answer ends.

## Sounds and volume

The volume is lowered while you speak. The ⚙️ window also has switches for this and for the sounds when a message starts and is sent.

## Language and install options

The installer asks for your language the first time and keeps it afterward. To change it later, tap ⚙️ on the voice page. To skip the question, put `-s -- --lang ja` after `bash`. The languages are `en`, `zh`, `es`, `fr`, `de`, `pt`, `ja` and `ko`. Your page layout and wake words are kept. The installer stops on PhoneBox versions it has not been tested with; add `--any-version` in the same way to try anyway.

## Shortcuts

The pages run their actions as PhoneBox shortcuts. The installer hides these from every shortcut grid that shows all shortcuts, by choosing your other ones in it. Do not delete them, or the buttons on the pages stop working. If you have no other shortcuts, they stay visible. A shortcut you add later appears in such a grid after the next update, or when you choose it in the settings of the grid. Uninstalling shows all shortcuts there again. A grid in which you chose the shortcuts yourself is not changed.

## Add a language

1. Copy `lang/en.json` to a new file named with the language code, such as `lang/it.json`.
2. Translate the text, and set `lang`, `name` (shown in the installer), `locale`, the wake words and the `switch` pattern. Set `spaces` to false if the language has no spaces between words. The capture group that matches in `switch` must contain the session name. `switch_maybe` finds a message that is only a name, such as "backend session", which switches only if it matches an open session; it may be empty. `switch_not` finds sentences that go on with another instruction, which are sent as a message; it may be empty. `next` and `waiting` are the names for the next session and for one that waits for an answer, as they come out of `switch`.
3. Add sample phrases to `tests/speech/it.json` and run `sh tests/run.sh`.

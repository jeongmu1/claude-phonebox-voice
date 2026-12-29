# claude-phonebox-voice

[English](README.md) | [한국어](README.ko.md) | **日本語**

使っていないスマホをClaude Code専用の画面にして、声で指示できる[PhoneBox](https://github.com/ersinkoc/phonebox)用アドオンです。

> 「クロード、テストを実行して、失敗したものだけ直して、オーバー」

- **会話表示**: 実行中のClaude Codeセッションの会話をスマホでリアルタイムに確認できます。
- **音声入力**: 選んだセッションに話した内容を送信します。表示中のターミナルのタブは切り替わりません。
- **読み上げ**: 回答が終わるとスマホが読み上げます。

PhoneBox、Anthropicとは関係のない個人プロジェクトです。

## 必要なもの

- 使用する言語のデバイス上の音声認識に対応したMac (以前のmacOSとIntel Macでは未確認)
- 標準のターミナルアプリで実行しているClaude Code。iTerm2とtmux内のセッションには対応していません。
- Macとスマホの両方にインストールして接続した[PhoneBox](https://github.com/ersinkoc/phonebox)
- Xcode Command Line Tools (`xcode-select --install`)

## インストール

PhoneBoxを起動した状態で、このフォルダに移動して実行します。

```sh
/usr/bin/python3 install.py --lang ja
```

1. スマホで`Claude 音声`ページを開きます。
2. 音声待機ボタンを押します。
3. Macにマイク、音声認識、ターミナル制御の確認が出たら許可します。

`--lang`には`en`、`ko`、`ja`を指定できます。省略すると、インストール済みの言語を維持し、初回はMacの言語に従います。更新や言語の変更も、もう一度実行するだけです。画面の配置と呼びかけの設定は維持されます。

以前のPhoneBoxの設定は`~/Library/Application Support/PhoneBox/settings-backup-*.json`に保存されます。個人の設定が含まれるため、共有しないでください。

アンインストール:

```sh
/usr/bin/python3 install.py --uninstall
```

## 話し方

| 言葉 | 動作 |
|---|---|
| 「クロード …」 | 聞き取りを開始 |
| 「… オーバー」または「… 以上です」 | 0.8秒間発話がなければ送信 |
| 「音声キャンセル」 | 破棄 |
| 「クロード、バックエンドのセッションに切り替えて、オーバー」 | タイトルやプロジェクト名が近いセッションに切り替え、そのタブを前面に表示 |
| 「クロード、次のセッションに、オーバー」 | 次のセッションに切り替え |

言葉は`~/Library/Application Support/PhoneBox/scripts/claude-voice-words.json`で変更し、音声待機を一度オフにしてからオンにします。話している間に音量を下げたくない場合は`"lower_music": false`にします。

## 読み取り、保存、送信する内容

| | |
|---|---|
| 読み取り | `~/.claude/projects`のClaude Codeセッション記録、PhoneBoxのセッション一覧と設定、音声待機がオンの間のマイク |
| 保存 | スクリプト、呼びかけの言葉、選んだセッション、送信中のメッセージ(一時的)、音声待機が中断した時刻と理由(発話内容は除く)をPhoneBoxの`scripts`フォルダに保存。設定のバックアップはPhoneBoxのフォルダに保存 |
| 送信 | PhoneBox経由でペアリング済みのスマホに会話と状態を送る以外、Macの外には送信しません。話した内容はClaude Codeに入力され、その後はClaude Codeの通常の動作と同じです |

## セキュリティ

- 音声認識はMac上でのみ行います。呼びかけより前の発話は保存も送信もしません。
- **話者は区別しません。** 音声待機がオンの間は、近くにいる誰でもClaudeに指示できます。権限の確認を省略しているセッションでは特に注意してください。
- 会話の内容がスマホの画面に表示されます。パスワードやトークンらしい文字は隠しますが、完全ではありません。
- Macの画面がロックされるか、スマホが5分間接続されないと、音声待機を終了します。
- セッションの入力欄に書きかけの文があると、その後ろに追加されて一緒に送信されます。

## 言語の追加

1. `lang/en.json`を`lang/de.json`のように言語コードの名前でコピーします。
2. 文言を翻訳し、`lang`、`locale`、呼びかけの言葉、`switch`パターンを変更します。`switch`の最初のグループがセッション名になるようにします。
3. `tests/test_languages.py`に例文を追加し、`/usr/bin/python3 tests/test_languages.py`を実行します。

## コントリビューション

[CONTRIBUTING.md](CONTRIBUTING.md)をご覧ください。セキュリティの問題は[SECURITY.md](SECURITY.md)の方法で報告してください。

## ライセンス

[MIT](LICENSE)

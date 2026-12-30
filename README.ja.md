# claude-phonebox-voice

[English](README.md) | [한국어](README.ko.md) | **日本語**

使っていないスマホをClaude Code専用の画面にして、声で指示できる[PhoneBox](https://github.com/ersinkoc/phonebox)用アドオンです。

> 「クロード、テストを実行して、失敗したものだけ直して、以上」

- **会話表示**: 実行中のClaude Codeセッションの会話を最大5件までスマホでリアルタイムに確認できます。
- **音声入力**: 選んだセッションに話した内容を送信します。表示中のターミナルのタブは切り替わりません。
- **読み上げ**: 回答が終わるとスマホが読み上げます。

PhoneBox、Anthropicとは関係のない個人プロジェクトです。

## 必要なもの

- 使用する言語のオンデバイス音声認識に対応したMac (古いmacOSとIntel Macでは動作未確認)。準備できていない場合は、**システム設定 > キーボード > 音声入力**で言語を追加し、ダウンロードが終わるまで待ちます。
- 標準のターミナルアプリで実行しているClaude Code。iTerm2とtmux内のセッションには対応していません。
- PhoneBox 0.13を入れたAndroidスマホ(手順1を参照)。Apple SiliconのMacと0.13.7で動作確認済み
- Xcode Command Line Tools (`xcode-select --install`)

## インストール

### 1. PhoneBoxを準備する

[PhoneBox](https://github.com/ersinkoc/phonebox)は、余っているAndroidスマホにMacの情報を表示する無料アプリです。スマホにPhoneBoxの画面がすでに表示されている場合は、この手順を飛ばしてください。

1. Macにインストールします。PhoneBox公式のセットアップスクリプトです。

   ```sh
   curl -fsSL https://raw.githubusercontent.com/ersinkoc/phonebox/main/setup.sh | bash
   ```

2. スマホにPhoneBoxアプリを入れ、USBまたはWi-Fiで接続します。方法は[Connect the phone](https://github.com/ersinkoc/phonebox#2-connect-the-phone)(英語)にあります。スマホ用アプリはアプリストアにはありません。
3. スマホにPhoneBoxの画面が表示されることを確認します。

### 2. アドオンをインストールする

PhoneBoxを起動した状態で、ターミナルに貼り付けます。

```sh
curl -fsSL https://raw.githubusercontent.com/jeongmu1/claude-phonebox-voice/main/setup.sh | bash
```

最新リリースをダウンロードしてMac上で音声アプリをビルドし、ほかのファイルは残しません。先に[setup.sh](setup.sh)を読んで確認することもできます。

Claude Codeに任せることもできます。

> https://github.com/jeongmu1/claude-phonebox-voice をこのMacにインストールして。先にREADMEを読んで、PhoneBoxが準備できているか確認し、スマホ側で必要な操作を教えて。

### 3. 話しかける

1. ターミナルでClaude Codeを起動します。
2. スマホで`Claude 音声`ページを開きます。
3. 音声待機ボタンを押します。
4. Macにマイク、音声認識、ターミナル制御の確認が出たら許可します。マイクまたは音声認識を拒否した場合は、音声待機をオンにするとシステム設定の該当画面が開きます。
5. 回答を音声で聞くには、PhoneBoxの**Settings > General > Display > Let notifications speak**をオンにします。

### 更新と削除

更新するときは、インストールのコマンドをもう一度貼り付けます。

インストール中に質問されることはありません。言語を選ぶには、`bash`の後に`-s -- --lang ja`を付けます。`en`、`zh`、`es`、`fr`、`de`、`pt`、`ja`、`ko`を指定できます。省略すると、インストール済みの言語を維持し、初回はMacの言語に従います。画面の配置と呼びかけの設定は維持されます。未確認のPhoneBoxのバージョンではインストールを中止します。そのまま続ける場合は、同じように`--any-version`を付けてください。

以前のPhoneBoxの設定は`~/Library/Application Support/PhoneBox/settings-backup-*.json`に保存されます。個人の設定が含まれるため、共有しないでください。

このアドオンを削除するときは、先に音声待機をオフにしてから次のコマンドを実行します。アドオンのページ、ボタン、音声アプリ、保存した言葉を削除します。PhoneBoxとほかのページはそのまま残ります。

```sh
curl -fsSL https://raw.githubusercontent.com/jeongmu1/claude-phonebox-voice/main/setup.sh | bash -s -- --uninstall
```

## 話し方

| 言葉 | 動作 |
|---|---|
| 「クロード …」 | 聞き取りを開始 |
| 「… 以上」 | 0.8秒間発話がなければ送信 |
| 「… 音声キャンセル」 | 0.8秒間発話がなければ破棄 |
| 「クロード、バックエンドのセッションに切り替えて、以上」 | タイトルやプロジェクト名が近いセッションに切り替え、そのタブを前面に表示 |
| 「クロード、次のセッションに、以上」 | 次のセッションに切り替え |

終了の言葉がうまく認識されないときは、音声ページの**送信**または**破棄**を押してください。聞き取り中に表示され、押すとすぐに実行されます。

Claudeが承認や回答を待っている間は送信しません。送信時のReturnキーで、選択中の答えが承認されるおそれがあるためです。ターミナルで直接選んでから、音声ページの**再送信**を押してください。このボタンは送信できなかったときに表示され、最大5分間、または次のメッセージを話し始めるまで残ります。その間、メッセージはメモリにだけ保持します。

**自分の言葉に変更する。** 音声ページの⚙️を押すとMacにウインドウが開き、開始、送信、破棄の言葉を変更できます。ターミナルからも変更できます。

```sh
~/Library/Application\ Support/PhoneBox/scripts/claude-words.py --wake "コンピューター" --end "以上" --cancel "音声キャンセル"
```

普段は使わない言葉を選んでください。約10秒以内に反映されます。すべての設定は`~/Library/Application Support/PhoneBox/scripts/claude-voice-words.json`にあります。

認識率を上げるには、同じファイルの2つのリストを編集します。

- `vocabulary`: 製品名やライブラリ名など、よく使う言葉。開いているセッションの名前は自動で追加されます。先頭から合計約100個まで使われます。
- `corrections`: 何度も間違って書き起こされる言葉。`"書き起こされた言葉": "本来の言葉"`の形式です。

```json
"vocabulary": ["Kubernetes", "Terraform"],
"corrections": { "キューブコントロール": "kubectl" }
```

よく使う珍しい言葉は、最大30個まで自動で学習します。最近のセッションで、自分とClaudeの両方がそれぞれ3件以上のメッセージで使った言葉だけが対象です。日常的な言葉、アドレス、パス、コード、数字、パスワードやトークンに触れたメッセージは除外します。学習した言葉は認識の補助にだけ使い、話した内容は書き換えません。言葉のファイルと同じ場所の`claude-voice-learned.json`で確認でき、不要な言葉は`never_learn`に入れると学習しません。音声待機ボタンの横の📖ボタンでオン/オフを切り替えます。オフにすると学習した言葉も削除されます。

話している間に音量を下げたくない場合は`"lower_music": false`にします。

## 読み取り、保存、送信する内容

| | |
|---|---|
| 読み取り | `~/.claude/projects`のClaude Codeセッション記録、PhoneBoxのセッション一覧と設定、音声待機がオンの間のマイク |
| 保存 | スクリプト、呼びかけの言葉、学習した言葉、選んだセッション、送信中のメッセージ(一時的)、音声待機が中断した時刻と理由(発話内容は除く)をPhoneBoxの`scripts`フォルダに保存。設定のバックアップはPhoneBoxのフォルダに保存。スマホに送った最近の会話はPhoneBox自身の`data.json`に残るため、このファイルは共有しないでください |
| 送信 | PhoneBox経由でペアリング済みのスマホに会話と状態を送る以外、Macの外には送信しません。回答はスマホで選んだ音声合成エンジンが読み上げ、エンジンによってはインターネットを使用します。読み上げは🔊ボタンでオフにできます。話した内容はClaude Codeに入力され、その後はClaude Codeの通常の動作と同じです |

## セキュリティ

- 音声認識はMac上でのみ行います。呼びかけより前の発話は保存も送信もしません。
- **話者は区別しません。** 音声待機がオンの間は、近くにいる誰でもClaudeに指示できます。権限の確認を省略しているセッションでは特に注意してください。
- 会話の内容がスマホの画面に表示されます。パスワードやトークンらしい文字は隠しますが、完全ではありません。
- Macの画面がロックされるか、スマホが5分間接続されないと、音声待機を終了します。
- セッションの入力欄に書きかけの文があると、その後ろに追加されて一緒に送信されます。

## 言語の追加

1. `lang/en.json`を`lang/it.json`のように言語コードの名前でコピーします。
2. 文言を翻訳し、`lang`、`locale`、呼びかけの言葉、`switch`パターンを変更します。単語の間に空白を入れない言語では`spaces`をfalseにします。`switch`で一致したグループがセッション名になるようにします。
3. `tests/speech/it.json`に例文を追加し、`sh tests/run.sh`を実行します。

## コントリビューション

[CONTRIBUTING.md](CONTRIBUTING.md)をご覧ください。セキュリティの問題は[SECURITY.md](SECURITY.md)の方法で報告してください。

## ライセンス

[MIT](LICENSE)

<h1><img src="docs/images/banner.ja.svg" alt="claude-phonebox-voice: スマホにClaude Codeの会話が表示され、話した内容を聞き取っている様子" width="100%"></h1>

[English](README.md) | [한국어](README.ko.md) | **日本語**

使っていないスマホをClaude Code専用の画面にして、声で指示できる[PhoneBox](https://github.com/ersinkoc/phonebox)用アドオンです。

> 「クロード、テストを実行して、失敗したものだけ直して、以上」

- **会話表示**: 実行中のすべてのClaude Codeセッションの会話をスマホでリアルタイムに確認し、不要なセッションを閉じられます。
- **音声入力**: 選んだセッションに話した内容を送信します。表示中のターミナルのタブは切り替わりません。
- **読み上げ**: 回答が終わるとスマホが読み上げます。作業が続くときは、最初の返事も先に読み上げます。
- **承認待ちの通知**: セッションが承認や回答を待っていると、スマホが画面と音声で知らせます。

| 聞き取り中。終了の言葉を言うか、送信を押すと送信 | セッションが待っている間は枠が赤色 |
|---|---|
| ![聞き取り中の会話の画面](docs/images/talking.png) | ![枠が赤い会話の画面](docs/images/waiting.png) |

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

最新リリースをダウンロードしてMac上で音声アプリをビルドします。ファイルはすべてPhoneBoxの`scripts`フォルダに入ります。PhoneBoxの設定は先にバックアップし、ページ2つとそれが使うショートカットを追加して、既存の[ショートカット一覧](docs/guide.ja.md#ショートカット)には表示されないようにします。先に[setup.sh](setup.sh)を読んで確認することもできます。

Claude Codeに任せることもできます。

> https://github.com/jeongmu1/claude-phonebox-voice をこのMacにインストールして。先にREADMEを読んで、PhoneBoxが準備できているか確認し、スマホ側で必要な操作を教えて。

### 3. 話しかける

1. ターミナルでClaude Codeを起動します。
2. スマホで`Claude 音声`ページを開きます。
3. 音声待機ボタンを押します。
4. Macにマイク、音声認識、ターミナル制御の確認が出たら許可します。マイクまたは音声認識を拒否した場合は、音声待機をオンにするとシステム設定の該当画面が開きます。
5. 回答を音声で聞くには、PhoneBoxの**Settings > General > Display > Let notifications speak**をオンにします。音が出ないときは、スマホのAndroidの設定で別の音声合成エンジンを選び、スマホのPhoneBoxアプリを再起動してください。

`Claude`ページからも、右上の🎙️ボタンで話しかけられます。

### 更新と削除

更新するときは、インストールのコマンドをもう一度貼り付けます。 選んだ言語、画面の配置、呼びかけの設定は維持されます。インストールのオプションは[使い方ガイド](docs/guide.ja.md#言語とインストールのオプション)にあります。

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
| 「クロード、待っているセッションに切り替えて、以上」 | 承認や回答を待っているセッションに切り替え。回答はターミナルで選択 |

セッションの切り替え、言葉の変更、読み上げなど、詳しい使い方は**[使い方ガイド](docs/guide.ja.md)**にあります。

## 読み取り、保存、送信する内容

| | |
|---|---|
| 読み取り | `~/.claude/projects`のClaude Codeセッション記録、PhoneBoxのセッション一覧と設定、音声待機がオンの間のマイク |
| 保存 | スクリプト、インストーラーのコピー、呼びかけの言葉、学習した言葉、選んだセッション、送信中のメッセージ(一時的)、音声待機が中断した時刻と理由(発話内容は除く)をPhoneBoxの`scripts`フォルダに保存。設定のバックアップはPhoneBoxのフォルダに保存。スマホに送った最近の会話はPhoneBox自身の`data.json`に残るため、このファイルは共有しないでください |
| 送信 | PhoneBox経由でペアリング済みのスマホに会話と状態を送る以外、Macの外には送信しません。回答はスマホで選んだ音声合成エンジンが読み上げ、エンジンによってはインターネットを使用します。読み上げは🔊ボタンでオフにできます。話した内容はClaude Codeに入力され、その後はClaude Codeの通常の動作と同じです。アドオンはインストールや使用状況を報告しません。GitHubがリリースファイルのダウンロード回数を数えるだけです |

## セキュリティ

- 音声認識はMac上でのみ行います。呼びかけより前の発話は保存も送信もしません。
- **話者は区別しません。** 音声待機がオンの間は、近くにいる誰でもClaudeに指示できます。権限の確認を省略しているセッションでは特に注意してください。
- 会話の内容がスマホの画面に表示されます。パスワードやトークンらしい文字は隠しますが、完全ではありません。
- Macの画面がロックされるか、スマホが5分間接続されないと、音声待機を終了します。
- セッションの入力欄に書きかけの文があると、その後ろに追加されて一緒に送信されます。

## コントリビューション

[CONTRIBUTING.md](CONTRIBUTING.md)をご覧ください。セキュリティの問題は[SECURITY.md](SECURITY.md)の方法で報告してください。言語を追加する方法は[使い方ガイド](docs/guide.ja.md#言語の追加)にあります。

## ライセンス

[MIT](LICENSE)

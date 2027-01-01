# claude-phonebox-voice

[English](README.md) | **한국어** | [日本語](README.ja.md)

안 쓰는 폰을 Claude Code 전용 화면으로 만들고, 말로 지시하는 [PhoneBox](https://github.com/ersinkoc/phonebox) 애드온입니다.

> "클로드, 테스트 돌리고 실패한 것만 고쳐 줘, 전송"

- **대화 화면**: 실행 중인 Claude Code 세션의 대화를 최대 5개까지 폰에서 실시간으로 봅니다.
- **음성 입력**: 고른 세션에 말을 전송합니다. 보고 있던 터미널 탭은 바뀌지 않습니다.
- **읽어주기**: 답변이 끝나면 폰이 소리 내어 읽습니다. 작업이 이어지면 첫 대답도 먼저 읽습니다.

PhoneBox, Anthropic과 관련 없는 개인 프로젝트입니다.

## 필요한 것

- 사용할 언어의 온디바이스 음성 인식을 지원하는 맥 (이전 macOS와 Intel Mac은 확인하지 않음). 준비되지 않았다면 **시스템 설정 > 키보드 > 받아쓰기**에서 언어를 추가하고 다운로드를 기다립니다.
- 기본 터미널 앱에서 실행한 Claude Code. iTerm2와 tmux 안의 세션은 지원하지 않습니다.
- PhoneBox 0.13을 설치한 Android 폰(1단계 참고). Apple Silicon Mac에서 0.13.7 버전으로 확인했습니다.
- Xcode Command Line Tools (`xcode-select --install`)

## 설치

### 1. PhoneBox 준비

[PhoneBox](https://github.com/ersinkoc/phonebox)는 남는 Android 폰에 맥의 정보를 화면으로 보여 주는 무료 앱입니다. 폰에 이미 PhoneBox 화면이 나온다면 건너뜁니다.

1. 맥에 설치합니다. PhoneBox의 공식 설치 스크립트입니다.

   ```sh
   curl -fsSL https://raw.githubusercontent.com/ersinkoc/phonebox/main/setup.sh | bash
   ```

2. 폰에 PhoneBox 앱을 설치하고 USB나 Wi-Fi로 연결합니다. 방법은 [Connect the phone](https://github.com/ersinkoc/phonebox#2-connect-the-phone)(영어)에 있습니다. 폰 앱은 앱 스토어에 없습니다.
3. 폰에 PhoneBox 화면이 나오는지 확인합니다.

### 2. 애드온 설치

PhoneBox를 켠 상태에서 터미널에 붙여 넣습니다.

```sh
curl -fsSL https://raw.githubusercontent.com/jeongmu1/claude-phonebox-voice/main/setup.sh | bash
```

최신 릴리스를 받아 맥에서 음성 앱을 빌드합니다. 파일은 모두 PhoneBox의 `scripts` 폴더에 들어갑니다. 먼저 [setup.sh](setup.sh)를 읽어 봐도 됩니다.

Claude Code에 맡겨도 됩니다.

> https://github.com/jeongmu1/claude-phonebox-voice 를 이 맥에 설치해 줘. README부터 읽고, PhoneBox가 준비됐는지 확인하고, 폰에서 내가 할 일을 알려 줘.

### 3. 말하기 시작

1. 터미널에서 Claude Code를 켭니다.
2. 폰에서 `Claude 음성` 페이지를 엽니다.
3. 듣기 버튼을 누릅니다.
4. 맥에 마이크, 음성 인식, 터미널 제어 권한 창이 뜨면 허용합니다. 마이크나 음성 인식을 거부했다면 듣기를 켤 때 시스템 설정의 해당 화면이 열립니다.
5. 답변을 소리로 들으려면 PhoneBox의 **Settings > General > Display > Let notifications speak**를 켭니다. 소리가 나지 않으면 폰의 Android 설정에서 다른 음성 합성(TTS) 엔진을 고르고 폰의 PhoneBox 앱을 다시 시작하세요.

`Claude` 페이지에서도 말할 수 있습니다. 대화 오른쪽 위의 🎙️를 누르면 같은 버튼이 있는 줄이 열리고, 다시 누르면 닫힙니다. 닫아도 듣기는 꺼지지 않으며, 듣는 동안 🎙️에 초록색 점이 표시됩니다. 폰을 돌릴 때처럼 화면을 새로 불러오면 이 줄은 닫힙니다.

### 업데이트와 제거

업데이트할 때는 설치 명령을 다시 붙여 넣습니다.

처음 설치할 때 언어를 묻고, 업데이트할 때는 고른 언어를 유지합니다. 나중에 바꾸려면 음성 화면에서 ⚙️를 누릅니다. 질문을 건너뛰려면 `bash` 뒤에 `-s -- --lang ko`를 붙입니다. `en`, `zh`, `es`, `fr`, `de`, `pt`, `ja`, `ko`를 쓸 수 있습니다. 폰 화면 배치와 호출어 설정은 유지됩니다. 확인하지 않은 PhoneBox 버전에서는 설치를 멈춥니다. 그래도 설치하려면 같은 방법으로 `--any-version`을 붙입니다.

이전 PhoneBox 설정은 `~/Library/Application Support/PhoneBox/settings-backup-*.json`에 백업합니다. 개인 설정이 들어 있으니 공유하지 마세요.

이 애드온을 제거할 때는 먼저 듣기를 끄고 아래 명령을 실행합니다. 애드온이 만든 페이지, 버튼, 음성 앱, 저장한 단어를 지웁니다. PhoneBox와 다른 페이지는 그대로 남습니다.

```sh
curl -fsSL https://raw.githubusercontent.com/jeongmu1/claude-phonebox-voice/main/setup.sh | bash -s -- --uninstall
```

## 말하는 법

| 말 | 동작 |
|---|---|
| "클로드 …" | 받아쓰기 시작 |
| "… 전송" 또는 "… 오버" | 0.8초 동안 말이 없으면 전송 |
| "… 음성취소" | 0.8초 동안 말이 없으면 버리기 |
| "클로드 그만" | 읽고 있는 답변을 멈춤. 아무것도 보내지 않음 |
| "클로드 백엔드 세션으로 전송" | 제목이나 프로젝트 이름이 비슷한 세션으로 전환 |
| "클로드 다음 세션으로 전송" | 다음 세션으로 전환 |

끝말을 잘못 알아들으면 음성 화면의 **보내기**나 **버리기** 버튼을 누르세요. 받아쓰는 동안 나타나며, 누르면 바로 처리됩니다.

Claude가 승인이나 답변을 기다리는 동안에는 보내지 않습니다. 보내면서 Return 키를 누르면 선택된 답이 승인될 수 있기 때문입니다. 이때는 터미널에서 직접 선택한 뒤 음성 화면의 **다시 보내기**를 누르세요. 이 버튼은 말을 보내지 못했을 때 나타나며, 최대 5분 동안 또는 새로 말을 시작할 때까지 남아 있습니다. 그동안 못 보낸 말은 메모리에만 둡니다.

기다리는 세션이 있는 동안 대화 화면의 테두리가 빨간색으로 표시됩니다. 🔊가 켜져 있으면 3초쯤 뒤에 어느 세션인지 한 번 말해 줍니다. 말하는 중이거나 답변을 읽는 중이면 끝난 뒤에 알립니다.

**원하는 말로 바꾸기.** 음성 화면에서 ⚙️를 누르면 맥에 창이 뜹니다. 여기서 호출어, 끝말, 취소말을 바꾸고, 두 목록으로 인식률을 높일 수 있습니다.

- **더 잘 알아들을 단어**: 제품명, 라이브러리 이름처럼 자주 쓰는 단어. 열려 있는 세션 이름은 자동으로 추가됩니다. 모두 합쳐 앞에서부터 100개 정도만 쓰입니다.
- **잘못 적히는 말 고치기**: 자꾸 잘못 적히는 말. `큐브 컨트롤 = kubectl`처럼 한 줄에 하나씩 적습니다.

호출어, 끝말, 취소말은 터미널에서도 바꿀 수 있습니다.

```sh
~/Library/Application\ Support/PhoneBox/scripts/claude-words.py --wake "컴퓨터야" --end "전송" --cancel "음성취소"
```

평소에 잘 안 쓰는 말로 고르세요. 약 10초 안에 적용됩니다. 전체 설정은 `~/Library/Application Support/PhoneBox/scripts/claude-voice-words.json`에 있습니다.

자주 쓰는 특이한 단어는 30개까지 자동으로 배웁니다. 최근 세션에서 사용자와 Claude가 각각 3개 이상의 메시지에 쓴 단어만 배웁니다. 일상 단어, 주소, 경로, 코드, 숫자, 비밀번호나 토큰을 언급한 메시지는 제외합니다. 배운 단어는 인식을 돕기만 하고 말한 내용을 바꾸지 않습니다. 단어 파일 옆의 `claude-voice-learned.json`에서 볼 수 있고, 원치 않는 단어는 `never_learn`에 넣어 막습니다. 듣기 버튼 옆의 📖 버튼으로 켜고 끕니다. 끄면 배운 단어도 지워집니다.

읽고 있는 답변을 멈추려면 "클로드 그만"이라고 말하거나 🔊 옆 ⏹를 누르세요. 다음 답변은 다시 읽어 줍니다. 답변이 끝난 뒤에도 ⏹가 잠시 남아 있을 수 있습니다.

말하는 동안에는 음량을 줄입니다. 이 기능과 효과음은 ⚙️ 창에서 끌 수 있습니다.

## 읽고, 저장하고, 보내는 것

| | |
|---|---|
| 읽기 | `~/.claude/projects`의 Claude Code 세션 기록, PhoneBox의 세션 목록과 설정, 마이크(듣기가 켜져 있는 동안) |
| 저장 | 스크립트, 설치 파일 사본, 호출어, 배운 단어, 고른 세션, 전송 중인 말(잠깐), 듣기가 끊긴 시각과 이유(말한 내용은 제외)를 PhoneBox의 `scripts` 폴더에 저장. 설정 백업은 PhoneBox 폴더에 저장. 폰에 보낸 최근 대화는 PhoneBox가 자체 `data.json`에 보관하므로 이 파일을 공유하지 마세요 |
| 전송 | PhoneBox를 통해 연결된 폰으로 대화와 상태를 보내는 것 외에는 맥 밖으로 보내지 않음. 답변은 폰에서 고른 음성 합성 엔진이 읽으며, 일부 엔진은 인터넷을 사용함. 🔊 버튼으로 읽어주기를 끌 수 있음. 말한 내용은 Claude Code에 입력되며, 이후는 Claude Code의 평소 동작과 같음. 애드온은 설치나 사용 기록을 보내지 않음. GitHub가 릴리스 파일의 다운로드 횟수만 셈 |

## 보안

- 음성 인식은 맥 안에서만 합니다. 호출어 이전의 말은 저장하거나 보내지 않습니다.
- **목소리를 구분하지 않습니다.** 듣기가 켜져 있으면 근처의 누구든 Claude에 지시할 수 있습니다. 권한 확인을 끈 세션에서는 특히 주의하세요.
- 대화 내용이 폰 화면에 보입니다. 비밀번호와 토큰처럼 보이는 글자는 가리지만 완벽하지 않습니다.
- 맥 화면이 잠기거나 폰이 5분 동안 연결되지 않으면 듣기를 끝냅니다.
- 세션 입력창에 쓰다 만 글이 있으면 그 뒤에 붙어 함께 전송됩니다.

## 언어 추가

1. `lang/en.json`을 `lang/it.json`처럼 언어 코드 이름으로 복사합니다.
2. 문구를 번역하고 `lang`, `name`(설치할 때 표시되는 이름), `locale`, 호출어, `switch` 패턴을 바꿉니다. 띄어쓰기가 없는 언어는 `spaces`를 false로 둡니다. `switch`의 캡처 그룹에는 세션 이름이 잡혀야 합니다.
3. `tests/speech/it.json`에 예문을 추가하고 `sh tests/run.sh`를 실행합니다.

## 기여

[CONTRIBUTING.md](CONTRIBUTING.md)를 참고하세요. 보안 문제는 [SECURITY.md](SECURITY.md)에 적힌 방법으로 알려 주세요.

## 라이선스

[MIT](LICENSE)

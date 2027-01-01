// Checks parts of the voice app that need no microphone, PhoneBox or permissions, see test_app.py.
// Built with the app's own files, except its main.swift

import Foundation

var failures = 0

func check(_ name: String, _ isRight: Bool) {
    if isRight { return }
    print("FAILED: " + name)
    failures += 1
}

/// Prints every button that arrives, until the test stops this program.
/// The first line comes before listening starts, so that the test can press a button too early
func printButtons() {
    print("starting")
    _ = readLine()
    listenForButtons { print($0) }
    print("ready")
    RunLoop.main.run()
}

setvbuf(stdout, nil, _IOLBF, 0)
if CommandLine.arguments.contains("--buttons") { printButtons() }

// The Send button does what the end word does
check("sends", messageToSend(.dictating("run the tests")) == "run the tests")
check("sends before the pause is over", messageToSend(.ending("run the tests")) == "run the tests")
check("nothing said yet", messageToSend(.dictating("")) == "")
check("does not send a canceled message", messageToSend(.canceling("run cancel message")) == nil)
check("no message", messageToSend(.nothing) == nil)

// A message that was not typed is kept for a few minutes
let now = Date()
var unsent = UnsentMessage()
check("nothing to send again", unsent.text(at: now) == nil)
unsent.keep("run the tests", at: now)
check("keeps the message", unsent.text(at: now + 240) == "run the tests")
check("does not keep it for long", unsent.text(at: now + 301) == nil)
check("deletes an old message", unsent.text(at: now) == nil)
unsent.keep("run the tests", at: now)
unsent.forget()
check("forgets the message", unsent.text(at: now) == nil)

// The files tell whether the text may have been typed. Then sending it again would double it
let file = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
let typing = file.appendingPathExtension("typing")
try? Data("run the tests".utf8).write(to: file)
check("not typed", giveUp(file, typing: typing) == .notTyped)
check("deletes the text", !FileManager.default.fileExists(atPath: file.path))
try? Data("run the tests".utf8).write(to: typing)
check("may be typed", giveUp(file, typing: typing) == .failed)
check("deletes the typed text", !FileManager.default.fileExists(atPath: typing.path))
try? Data().write(to: typing)
check("Terminal did not take it", giveUp(file, typing: typing) == .notTyped)
check("already done", giveUp(file, typing: typing) == .failed)

// A script that is still busy with an earlier attempt must not find the file of the next one
check("new names for every attempt", messageFiles(for: "12").text != messageFiles(for: "12").text)
check("names the session", messageFiles(for: "12").text.lastPathComponent.hasPrefix(".claude-voice-text.12."))

// "Switch to the waiting session" goes through the ones that wait, and ends at the current one
func session(_ pid: Int, waits: Bool) -> Session {
    Session(id: "claude:\(pid)", pid: pid, title: "", project: "", isWaiting: waits)
}
let open = [session(1, waits: true), session(2, waits: false), session(3, waits: true)]
check("next waiting session", nextWaiting(in: open, after: 1)?.pid == 3)
check("goes around", nextWaiting(in: open, after: 3)?.pid == 1)
check("from a session that does not wait", nextWaiting(in: open, after: 2)?.pid == 3)
check("no session chosen yet", nextWaiting(in: open, after: nil)?.pid == 1)
check("only the current one waits", nextWaiting(in: [open[0], open[1]], after: 1)?.pid == 1)
check("nobody waits", nextWaiting(in: [open[1]], after: 2) == nil)
check("no sessions", nextWaiting(in: [], after: 1) == nil)

// A name may be written in another script than the speech
for (spoken, written) in [
    ("폰박스", "phonebox"), ("백엔드", "backend"), ("프론트엔드", "frontend"), ("서버", "server"), ("도커", "docker"),
    ("깃허브", "github"), ("리액트", "react"), ("노션", "notion"), ("위젯", "widget"), ("데이터베이스", "database"),
    ("테스팅", "testing"), ("컨트롤러", "controller"), ("풀리퀘스트", "pullrequest"),
    ("バックエンド", "backend"), ("フロントエンド", "frontend"), ("サーバー", "server"),
] {
    let sounds = (consonants(spoken), consonants(written))
    check("\(spoken) sounds like \(written): \(sounds)", sounds.0 == sounds.1)
}
func named(_ pid: Int, _ title: String, project: String = "") -> Session {
    Session(id: "claude:\(pid)", pid: pid, title: title, project: project, isWaiting: false)
}
let mixed = [
    named(1, "API 문서 쓰기", project: "shop-backend"),
    named(2, "PhoneBox 이슈 #12 위젯 이름"),
    named(3, "폰박스 화면 정리"),
    named(4, "docker 배포"),
]
for (name, pid) in [
    ("폰박스 이슈", 2), ("PhoneBox 이슈", 2), ("폰 박스 이슈", 2), ("폰박스이슈", 2), ("이슈 위젯", 2),
    ("폰박스 화면", 3), ("폰박스 정리", 3), ("PhoneBox 정리", 3), ("API 문서", 1), ("백엔드", 1), ("백 엔드", 1),
    ("도커", 4), ("도커 배포", 4), ("docker 배포", 4),
    // Misheard
    ("폰막스 이슈", 2), ("폼박스 화면", 3),
] {
    check("finds " + name, pick(name, from: mixed, current: nil)?.pid == pid)
}
let alike = [
    named(1, "배포"), named(2, "배포 롤백"), named(3, "이슈 #12"), named(4, "이슈 #112"),
    named(5, "프론트 로그인 화면", project: "shop"),
]
for (name, pid) in [("배포", 1), ("배포 롤백", 2), ("이슈 12", 3), ("이슈 12번", 3), ("이슈 112", 4), ("로그인 화면", 5)] {
    check("finds " + name, pick(name, from: alike, current: nil)?.pid == pid)
}
check("one number", pick("issue 1000", from: [named(1, "issue #1,000 deployment")], current: nil)?.pid == 1)
check("other number", pick("issue 1", from: [named(1, "issue #1,000 deployment")], current: nil) == nil)
check("half by sound", pick("phonebox issue", from: [named(1, "폰박스")], current: nil) == nil)
check("split word", pick("백 엔드", from: [named(1, "backend")], current: nil)?.pid == 1)
// Another session is worse than none
for name in ["이슈 13번", "모바일 로그인", "서버", "승인 필요한", "이슈"] {
    check("does not guess " + name, pick(name, from: alike, current: nil) == nil)
}
check("prefers the same letters", pick("폰박스", from: mixed, current: nil)?.pid == 3)
check("one sound of five is different", abs(soundSimilarity("pnmks", "pnpks") - 0.8) < 0.001)
check("one sound is missing", abs(soundSimilarity("pnpk", "pnpks") - 0.8) < 0.001)
check("no sounds", soundSimilarity("", "") == 0)
check("fits none", pick("결제 오류", from: mixed, current: nil) == nil)
check("the same script is compared by letters", pick("소비", from: [named(1, "서버")], current: nil) == nil)

// Problems stay longer than other results, and nothing else goes away by itself
check("problem", PhoneStatus.State.error.showTime == 10)
check("results", [.sent, .cancel].allSatisfy { (state: PhoneStatus.State) in state.showTime == 4 })
check(
    "lasting states",
    [.start, .listen, .capture, .sending].allSatisfy { (state: PhoneStatus.State) in state.showTime == nil }
)

print(failures == 0 ? "all ok" : "\(failures) failed")

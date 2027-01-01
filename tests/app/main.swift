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

// Problems stay longer than other results, and nothing else goes away by itself
check("problem", PhoneStatus.State.error.showTime == 10)
check("results", [.sent, .cancel].allSatisfy { (state: PhoneStatus.State) in state.showTime == 4 })
check(
    "lasting states",
    [.start, .listen, .capture, .sending].allSatisfy { (state: PhoneStatus.State) in state.showTime == nil }
)

print(failures == 0 ? "all ok" : "\(failures) failed")

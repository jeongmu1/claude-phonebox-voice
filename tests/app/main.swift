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
unsent.forget()
check("forgets the message", unsent.text(at: now) == nil)

// What is left of the file tells whether the text was typed. Then sending it again would double it
let file = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
try? Data("run the tests".utf8).write(to: file)
check("not typed", giveUp(file) == .notTyped)
check("deletes the text", !FileManager.default.fileExists(atPath: file.path))
try? Data().write(to: file)
check("typed, but Return did not work", giveUp(file) == .failed)
check("already done", giveUp(file) == .failed)

// Problems stay longer than other results, and nothing else goes away by itself
check("problem", PhoneStatus.State.error.showTime == 10)
check("results", [.sent, .cancel].allSatisfy { (state: PhoneStatus.State) in state.showTime == 4 })
check(
    "lasting states",
    [.start, .listen, .capture, .sending].allSatisfy { (state: PhoneStatus.State) in state.showTime == nil }
)

print(failures == 0 ? "all ok" : "\(failures) failed")

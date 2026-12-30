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

print(failures == 0 ? "all ok" : "\(failures) failed")

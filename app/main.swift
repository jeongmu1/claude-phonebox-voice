// Listens to the Mac microphone while the PhoneBox voice button is on.
// Sends what is said between the wake word and the end word to the chosen Claude session.
// Words and text come from the language file.
// Recognition runs on this Mac only. Speech before the wake word is never stored or sent.

import AppKit
import Speech

/// For tests: print what the speech means.
/// Speech is split by "|" into recognizer results, and a result by "~" into guesses, best first.
/// A result ending in "#" is the last one before a pause, and one ending in "##" before a pause of two seconds
func printMeaning(of speech: String, titles: [String]) {
    var heard = Dictation()
    var now = Date()
    for part in speech.split(separator: "|") {
        let isLast = part.hasSuffix("#")
        // Only at the end, because a name may contain one: "issue #12"
        let speech = part.hasSuffix("##") ? part.dropLast(2) : isLast ? part.dropLast() : part
        let guesses = speech.split(separator: "~").map(String.init)
        heard.hear(guesses, at: now)
        if meaning(of: heard.all) != .nothing { heard.capturing = true }
        if isLast { heard.end(at: now) }
        if part.hasSuffix("##") { now += 2 }
    }
    switch meaning(of: heard.all) {
    case .nothing:
        print("none")
    case .canceling:
        print("cancel")
    case .stoppingReading:
        print("stop")
    case .dictating(let body):
        print("capture|" + body)
    case .ending(let body), .finished(let body):
        let text = correct(body)
        let open = titles.map { Session(id: $0, pid: 0, title: $0, project: "", isWaiting: false) }
        if let name = switchName(text) ?? sessionMeant(by: text, among: open, current: nil)?.title {
            print("switch|" + name)
        } else {
            print("send|" + text)
        }
    }
}

// For the installer: --can-recognize <locale> prints whether this Mac recognizes the language by itself.
// Only looking this up needs no permission and no microphone
if CommandLine.arguments.dropFirst().first == "--can-recognize" {
    let recognizer = SFSpeechRecognizer(locale: Locale(identifier: CommandLine.arguments[2]))
    print(recognizer?.supportsOnDeviceRecognition == true ? "yes" : "no")
    exit(0)
}

if parsing {
    printMeaning(of: CommandLine.arguments[4], titles: Array(CommandLine.arguments.dropFirst(5)))
    exit(0)
}

// The last run may have ended abnormally: restore the volume and delete an unsent message
unduck()
deleteOldMessages()

// The voice button stops the app with SIGTERM. Restore the volume before quitting
signal(SIGTERM, SIG_IGN)
let term = DispatchSource.makeSignalSource(signal: SIGTERM, queue: .main)
term.setEventHandler { quitApp() }
term.resume()

let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let listener = Listener()  // keep it in a variable, because the app holds its delegate weakly
app.delegate = listener
listenForButtons { listener.press($0) }
app.run()

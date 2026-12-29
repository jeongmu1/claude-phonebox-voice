// Listens to the Mac microphone while the PhoneBox voice button is on.
// Sends what is said between the wake word and the end word to the chosen Claude session. Words and text come from the language file.
// Recognition runs on this Mac only. Speech before the wake word is never stored or sent.
import AppKit

// For tests: print what the speech means and exit.
// Speech is split by "|" into recognizer results. A result ending in "#" is the last one before a pause
if parsing {
    var heard = Dictation()
    for part in CommandLine.arguments[4].split(separator: "|") {
        heard.hear(part.hasSuffix("#") ? String(part.dropLast()) : String(part))
        if meaning(of: heard.all) != .nothing { heard.capturing = true }
        if part.hasSuffix("#") { heard.end() }
    }
    switch meaning(of: heard.all) {
    case .nothing: print("none")
    case .canceled: print("cancel")
    case .dictating(let body): print("capture|" + body)
    case .ending(let body), .finished(let body):
        let text = correct(body)
        print(switchName(text).map { "switch|" + $0 } ?? "send|" + text)
    }
    exit(0)
}

unduck()  // restore the volume if the last run ended abnormally
signal(SIGTERM, SIG_IGN)
let term = DispatchSource.makeSignalSource(signal: SIGTERM, queue: .main)
term.setEventHandler { unduck(); exit(0) }
term.resume()
let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let listener = Listener()
app.delegate = listener
app.run()

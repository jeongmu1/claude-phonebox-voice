// Phrases the recognizer should expect, so it writes unusual words and session names correctly

import Foundation

final class ExpectedWords {
    private var learning = true
    private var learned: [String] = []
    private var sessionNames: [String] = []

    /// Most important first, because Apple advises keeping this list to about 100 phrases
    var phrases: [String] {
        var all = wakeWords + lastWords + finishWords + cancelWords
        all += sessionNames
        all += vocabulary
        all += corrections.map { $0.value }
        all += learned
        return Array(all.prefix(100))
    }

    /// Learning can be switched on the phone or in the words file
    func setLearning(_ isOn: Bool) {
        guard isOn != learning else { return }
        learning = isOn
        learnWords()
    }

    /// Finds unusual words in recent sessions. The script decides what is safe to learn.
    /// It is also run when learning is switched off, because it then deletes the learned words
    func learnWords() {
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
        process.arguments = [script("claude-learn.py").path]
        process.qualityOfService = .background
        process.terminationHandler = { _ in
            let found = loadJSON(script("claude-voice-learned.json"))["words"] as? [String] ?? []
            DispatchQueue.main.async { self.learned = found }
        }
        try? process.run()
    }

    /// Session names are said when switching sessions
    func learnSessionNames() {
        api("/work", method: "GET") { _, data in
            let names = sessions(data).flatMap { [$0.project, $0.title] }
            let usable = names.filter { !$0.isEmpty && $0.count <= 40 }
            self.sessionNames = Set(usable).sorted()
        }
    }
}

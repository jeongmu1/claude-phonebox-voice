// Tells the phone what the app is doing, and notices when the phone is gone

import Foundation

final class PhoneStatus {
    /// The phone page knows these names
    enum State: String {
        case start
        case listen
        case capture
        case sending
        case sent
        case error
        case cancel

        /// How many seconds a result stays on the phone. nil for what lasts until something happens
        var showTime: Double? {
            switch self {
            case .error: return 10
            case .sent, .cancel: return 4
            case .start, .listen, .capture, .sending: return nil
            }
        }
    }

    /// Whether a message is being dictated or sent. Restarting then would lose it
    var isBusy: () -> Bool = { false }
    /// Whether the phone should offer to send the last message again
    var canSendAgain: () -> Bool = { false }
    /// The session chosen by voice, so the phone can show it
    var picked: [String: Any]?

    /// What the phone should read aloud
    private var notice: [String: Any]?

    private(set) var state = State.start
    private var text = ""
    private var shownAt = Date()
    private var beat = 0
    private var lastSeen = Date()
    private let goneAfter = 300.0
    private let expected: ExpectedWords

    init(expected: ExpectedWords) {
        self.expected = expected
    }

    /// Whether a result was on the phone long enough to read it
    var isResultOld: Bool {
        guard let showTime = state.showTime else { return false }
        return seconds(since: shownAt) >= showTime
    }

    /// Goes out with the next status. The sync script passes it on, because it knows when the phone is speaking
    func say(_ text: String) {
        notice = ["text": text, "at": Int(Date().timeIntervalSince1970 * 1000)]
    }

    func show(_ newState: State, _ newText: String) {
        shownAt = Date()
        if newState == state, newText == text { return }
        state = newState
        text = newText
        push()
    }

    /// Sends the status, even if it is the same, so the phone knows the app is running.
    /// This is also when changes to the words file are noticed
    func push() {
        beat += 1
        let saved = loadJSON(wordsFile)
        if wordsChanged(in: saved) || languageChanged(), !isBusy() {
            note("words or language changed, restarting")
            return restartApp()
        }
        let learn = saved["learn"] as? Bool ?? true
        expected.setLearning(learn)

        let report: [String: Any] = [
            "state": state.rawValue,
            "text": text,
            "n": beat,
            "pick": picked ?? NSNull(),
            "notice": notice ?? NSNull(),
            "learn": learn,
            "again": canSendAgain(),
        ]
        api("/push/claude-voice", ["ttl": "25"], json: report)
    }

    /// The voice button is on the phone, so do not keep the microphone on without it
    func quitIfPhoneIsGone() {
        api("/phones", method: "GET") { _, data in
            let phones = (try? JSONSerialization.jsonObject(with: data)) as? [[String: Any]] ?? []
            if let milliseconds = phones.compactMap({ $0["lastSeen"] as? Double }).max() {
                self.lastSeen = max(self.lastSeen, Date(timeIntervalSince1970: milliseconds / 1000))
            }
            if seconds(since: self.lastSeen) > self.goneAfter { quitApp() }
        }
    }
}

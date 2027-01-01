// Carries out a finished message: types it into the chosen Claude session, or switches to another session

import Foundation

enum Outcome {
    case done
    case switched
    case failed
    /// Failed before anything was typed into a session, so the message can be sent again
    case notTyped
}

/// Keeps a message that was not typed, so the user can send it again. In memory only, and not for long
struct UnsentMessage {
    private let maxAge = 300.0
    private var text = ""
    private var keptAt = Date.distantPast

    mutating func keep(_ newText: String, at now: Date = Date()) {
        text = newText
        keptAt = now
    }

    mutating func forget() {
        text = ""
    }

    /// The voice app asks at least every 10 seconds, so an old message does not stay in memory
    mutating func text(at now: Date = Date()) -> String? {
        if now.timeIntervalSince(keptAt) > maxAge { forget() }
        return text.isEmpty ? nil : text
    }
}

/// The files that pass a message to claude-send.sh. Every attempt has its own names, so a script that is still
/// busy with an earlier attempt can never take this one
func messageFiles(for pid: String) -> (text: URL, typing: URL) {
    let attempt = pid + "." + UUID().uuidString
    return (script(".claude-voice-text." + attempt), script(".claude-voice-typing." + attempt))
}

/// Deletes the files of messages that an earlier run of the app left behind
func deleteOldMessages() {
    let files = FileManager.default
    for name in (try? files.contentsOfDirectory(atPath: script("").path)) ?? []
    where name.hasPrefix(".claude-voice-text") || name.hasPrefix(".claude-voice-typing") {
        try? files.removeItem(at: script(name))
    }
}

/// Stops waiting for claude-send.sh. The script renames the file to `typing` before it types the text.
/// Only one side can take the file, so a message that is given up here is never typed later
func giveUp(_ file: URL, typing: URL) -> Outcome {
    if (try? FileManager.default.removeItem(at: file)) != nil { return .notTyped }
    let left = try? Data(contentsOf: typing)
    try? FileManager.default.removeItem(at: typing)
    return left?.isEmpty == true ? .notTyped : .failed  // the script empties it if Terminal did not take the text
}

/// Handles one message at a time. The caller waits for `onDone` before the next one
final class MessageSender {
    /// Called once per message, with the text to show
    var onDone: (_ message: String, _ outcome: Outcome) -> Void = { _, _ in }

    private let maxLength = 1000
    private let checkDelay = 0.2
    private let maxChecks = 50
    private let phone: PhoneStatus

    init(phone: PhoneStatus) {
        self.phone = phone
    }

    func send(_ body: String) {
        let pid = savedTarget()
        guard Int(pid) != nil else {
            return finish(tr("pick_session"), .notTyped)
        }
        guard body.count <= maxLength else {
            return finish(tr("too_long"), .failed)
        }
        if let name = switchName(body) {
            switchSession(to: name, from: Int(pid))
        } else {
            sendUnlessWaiting(body, to: pid)
        }
    }

    /// Without a look at the phone, only the voice tells that a command went wrong or which session it chose.
    /// `spoken` replaces a text that is too long to listen to
    private func finish(_ message: String, _ outcome: Outcome, spoken: String? = nil) {
        if outcome != .done { phone.say(spoken ?? message) }
        onDone(message, outcome)
    }

    /// The pid of the session that receives speech
    private func savedTarget() -> String {
        let target = (try? String(contentsOf: script(".claude-voice-target"), encoding: .utf8)) ?? ""
        return target.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    // MARK: - Typing into a session

    /// Return would accept the highlighted answer, even if the message says no
    private func sendUnlessWaiting(_ body: String, to pid: String) {
        phone.show(.sending, body)
        api("/work", method: "GET") { _, data in
            let open = sessions(data)
            if let title = switchTitle(body, among: open.map { $0.title }),
                let session = open.first(where: { $0.title == title })
            {
                return self.choose(session)
            }
            let target = open.first { String($0.pid) == pid }
            if target?.isWaiting == true {
                return self.finish(tr("waiting"), .notTyped)
            }
            self.typeText(body, into: pid)
        }
    }

    /// Uses a script, because it can type into the session without changing the visible tab
    private func typeText(_ body: String, into pid: String) {
        // The text goes through a file only this user can read, so it never becomes part of a command
        let (file, typing) = messageFiles(for: pid)
        let saved = FileManager.default.createFile(
            atPath: file.path,
            contents: Data(body.utf8),
            attributes: [.posixPermissions: 0o600]
        )
        guard saved else {
            return finish(tr("save_fail"), .notTyped)
        }
        api("/run/claude-send", ["value": pid]) { code, _ in
            guard code == 200 else {
                return self.finish(tr("send_fail") + " (\(code))", giveUp(file, typing: typing))
            }
            self.waitUntilTyped(body, file: file, typing: typing, checks: self.maxChecks)
        }
    }

    /// 200 only means that the script was started. It deletes the file on success, so check that.
    /// Look at `file` first, because the script renames it to `typing`
    private func waitUntilTyped(_ body: String, file: URL, typing: URL, checks: Int) {
        if ![file, typing].contains(where: { FileManager.default.fileExists(atPath: $0.path) }) {
            return finish(body, .done)
        }
        if checks == 0 {
            return finish(tr("send_fail"), giveUp(file, typing: typing))
        }
        after(checkDelay) {
            self.waitUntilTyped(body, file: file, typing: typing, checks: checks - 1)
        }
    }

    // MARK: - Switching the session

    private func switchSession(to name: String, from pid: Int?) {
        phone.show(.sending, tr("searching", name))
        api("/work", method: "GET") { _, data in
            let open = sessions(data)
            guard let session = pick(name, from: open, current: pid) else {
                let titles = open.map { $0.title }.joined(separator: ", ")
                let spoken = tr("not_found_spoken", name)
                return self.finish(tr("not_found", name, titles), .failed, spoken: spoken)
            }
            self.choose(session)
        }
    }

    /// Leaves the windows on the Mac alone, because the user may be working in another one
    private func choose(_ session: Session) {
        api("/run/claude-target", ["value": String(session.pid)]) { code, _ in
            guard code == 200 else {
                return self.finish(tr("switch_fail"), .failed)
            }
            self.waitUntilTarget(session, checks: self.maxChecks)
        }
    }

    /// The script stores the pid as the new target. Until then messages still go to the old session
    private func waitUntilTarget(_ session: Session, checks: Int) {
        if savedTarget() == String(session.pid) {
            phone.picked = ["id": session.id, "at": Int(Date().timeIntervalSince1970)]
            return finish(tr("switched", session.title), .switched)
        }
        guard checks > 0 else {
            return finish(tr("switch_fail"), .failed)
        }
        after(checkDelay) {
            self.waitUntilTarget(session, checks: checks - 1)
        }
    }
}

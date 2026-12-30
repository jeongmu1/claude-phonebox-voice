// Carries out a finished message: types it into the chosen Claude session, or switches to another session

import Foundation

enum Outcome {
    case done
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

    func text(at now: Date = Date()) -> String? {
        let isTooOld = now.timeIntervalSince(keptAt) > maxAge
        return text.isEmpty || isTooOld ? nil : text
    }
}

/// Stops waiting for claude-send.sh. The script empties the file when it has typed the text
func giveUp(_ file: URL) -> Outcome {
    let left = (try? Data(contentsOf: file)) ?? Data()
    try? FileManager.default.removeItem(at: file)
    return left.isEmpty ? .failed : .notTyped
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
            return onDone(tr("pick_session"), .notTyped)
        }
        guard body.count <= maxLength else {
            return onDone(tr("too_long"), .failed)
        }
        if let name = switchName(body) {
            switchSession(to: name, from: Int(pid))
        } else {
            sendUnlessWaiting(body, to: pid)
        }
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
                return self.bringToFront(session)
            }
            let target = open.first { String($0.pid) == pid }
            if target?.isWaiting == true {
                return self.onDone(tr("waiting"), .notTyped)
            }
            self.typeText(body, into: pid)
        }
    }

    /// Uses a script, because it can type into the session without changing the visible tab
    private func typeText(_ body: String, into pid: String) {
        // The text goes through a file only this user can read, so it never becomes part of a command
        let file = script(".claude-voice-text")
        let saved = FileManager.default.createFile(
            atPath: file.path,
            contents: Data(body.utf8),
            attributes: [.posixPermissions: 0o600]
        )
        guard saved else {
            return onDone(tr("save_fail"), .notTyped)
        }
        api("/run/claude-send", ["value": pid]) { code, _ in
            guard code == 200 else {
                return self.onDone(tr("send_fail") + " (\(code))", giveUp(file))
            }
            self.waitUntilTyped(body, file: file, checks: self.maxChecks)
        }
    }

    /// 200 only means that the script was started. It deletes the file on success, so check that
    private func waitUntilTyped(_ body: String, file: URL, checks: Int) {
        if !FileManager.default.fileExists(atPath: file.path) {
            return onDone(body, .done)
        }
        if checks == 0 {
            return onDone(tr("send_fail"), giveUp(file))
        }
        after(checkDelay) {
            self.waitUntilTyped(body, file: file, checks: checks - 1)
        }
    }

    // MARK: - Switching the session

    private func switchSession(to name: String, from pid: Int?) {
        phone.show(.sending, tr("searching", name))
        api("/work", method: "GET") { _, data in
            let open = sessions(data)
            guard let session = pick(name, from: open, current: pid) else {
                let titles = open.map { $0.title }.joined(separator: ", ")
                return self.onDone(tr("not_found", name, titles), .failed)
            }
            self.bringToFront(session)
        }
    }

    private func bringToFront(_ session: Session) {
        api("/run/claude-front", ["value": String(session.pid)]) { code, _ in
            guard code == 200 else {
                return self.onDone(tr("open_fail"), .failed)
            }
            self.waitUntilTarget(session, checks: self.maxChecks)
        }
    }

    /// The script stores the pid as the new target. Until then messages still go to the old session
    private func waitUntilTarget(_ session: Session, checks: Int) {
        if savedTarget() == String(session.pid) {
            phone.picked = ["id": session.id, "at": Int(Date().timeIntervalSince1970)]
            return onDone(tr("switched", session.title), .done)
        }
        guard checks > 0 else {
            return onDone(tr("open_fail"), .failed)
        }
        after(checkDelay) {
            self.waitUntilTarget(session, checks: checks - 1)
        }
    }
}

// Claude sessions known to PhoneBox, and finding one by a spoken name

import Foundation

struct Session {
    let id: String
    let pid: Int
    let title: String
    let project: String
    /// Claude shows a question, for example whether it may run a command
    let isWaiting: Bool
}

/// Reads the answer of PhoneBox's /work
func sessions(_ data: Data) -> [Session] {
    let answer = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any]
    let all = answer?["sessions"] as? [[String: Any]] ?? []
    return all.compactMap { item in
        guard item["tool"] as? String == "claude",
            let id = item["id"] as? String,
            let pid = item["pid"] as? Int
        else { return nil }
        return Session(
            id: id,
            pid: pid,
            title: (item["title"] ?? item["name"]) as? String ?? "",
            project: item["project"] as? String ?? "",
            isWaiting: item["waitingFor"] is String || item["status"] as? String == "waiting"
        )
    }
}

/// Finds the session with the most similar name, or nil if none is clearly the best.
/// Speech rarely matches a name exactly, so this compares how many pairs of letters they share, and how words
/// sound that are written in another script
func pick(_ name: String, from open: [Session], current: Int?) -> Session? {
    let nextWords = lang["next"] as? [String] ?? []
    if nextWords.contains(name.lowercased()) {
        return next(in: open, after: current)
    }
    let waitingWords = lang["waiting"] as? [String] ?? []
    if waitingWords.contains(where: { same($0, name) }) {
        return nextWaiting(in: open, after: current)
    }

    let spoken = plain(name)
    guard !spoken.isEmpty else { return nil }
    // "deploy" must reach the session "deploy" although there is a "deploy rollback" too
    let exact = open.filter { same($0.title, name) }
    if exact.count == 1 { return exact[0] }

    // "issue 13" is never the session "issue 12"
    let saidNumbers = numbers(name)
    let possible = open.filter { saidNumbers.isSubset(of: numbers($0.title + " " + $0.project)) }
    let scored = possible.map { session -> (session: Session, score: Double) in
        let names = [session.title, session.project]
        let sound = soundScore(name, in: names) { word in similarity(plain(word), to: names) }
        // One of two words is not enough: "mobile login" is not "login page"
        let score = max(similarity(spoken, to: names), sound > 0.5 ? sound : 0)
        return (session, score)
    }
    let ranked = scored.sorted { $0.score > $1.score }
    guard let best = ranked.first, best.score >= 0.5 else { return nil }
    let tied = ranked.count > 1 && ranked[1].score == best.score
    return tied ? nil : best.session
}

/// Goes around, so saying "next" again and again reaches every session
private func next(in open: [Session], after current: Int?) -> Session? {
    guard open.count > 1 else { return nil }
    let index = open.firstIndex { $0.pid == current } ?? -1
    return open[(index + 1) % open.count]
}

/// The next session that waits for the user's approval or answer. The current one comes last
func nextWaiting(in open: [Session], after current: Int?) -> Session? {
    let index = open.firstIndex { $0.pid == current } ?? -1
    let inTurn = open[(index + 1)...] + open[..<(index + 1)]
    return inTurn.first { $0.isWaiting }
}

private func numbers(_ text: String) -> Set<String> {
    // "1,000" is one number
    let ungrouped = text.replacingOccurrences(
        of: "(?<=\\d),(?=\\d{3}(?!\\d))",
        with: "",
        options: .regularExpression
    )
    return Set(ungrouped.split { !$0.isNumber }.map(String.init))
}

/// The part of the pairs of letters that one of the names has too
private func similarity(_ spoken: [Character], to names: [String]) -> Double {
    let wanted = pairs(spoken)
    // A single letter has no pairs, so compare letters
    let has = names.map { spoken.count < 2 ? letters(plain($0)) : pairs(plain($0)) }
    let shared = wanted.intersection(has.reduce([]) { $0.union($1) })
    return wanted.isEmpty ? 0 : Double(shared.count) / Double(wanted.count)
}

private func letters(_ text: [Character]) -> Set<String> {
    Set(text.map { String($0) })
}

/// "abcd" becomes "ab", "bc", "cd"
private func pairs(_ text: [Character]) -> Set<String> {
    guard text.count > 1 else { return letters(text) }
    return Set(zip(text, text.dropFirst()).map { String([$0, $1]) })
}

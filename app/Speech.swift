// Understands what was said. No audio or network here, so tests can cover all of it
import Foundation

// The recognizer may insert spaces, so allow them between letters, and a comma where the phrase has a space ("Hey, Claude").
// Latin words must not match inside longer words
func pattern(_ l: [String]) -> String {
    let latin = "A-Za-z0-9À-ÖØ-öø-ÿ"
    func isLatin(_ c: Character?) -> Bool { c.map { String($0).range(of: "[\(latin)]", options: .regularExpression) != nil } ?? false }
    return "(?:" + l.map { w in
        let words = w.split(whereSeparator: { $0.isWhitespace })
        let body = words.map { $0.map { NSRegularExpression.escapedPattern(for: String($0)) }.joined(separator: "\\s*") }.joined(separator: "[\\s,、，]*")
        return (isLatin(words.first?.first) ? "(?<![\(latin)])" : "") + body + (isLatin(words.last?.last) ? "(?![\(latin)])" : "")
    }.joined(separator: "|") + ")"
}
let punctuation = ",.!?。、，！？¿¡"
let marks = CharacterSet(charactersIn: punctuation + " \n")
let wakeWords = list("wake"), lastWords = list("send_after_pause")
let finishWords = list("send_now"), cancelWords = list("cancel")
let wake = pattern(wakeWords) + (lang["wake_suffix"] as? String ?? ""), finish = pattern(finishWords), cancel = pattern(cancelWords)
// Languages such as Japanese have no spaces between words, so the end word may follow directly
let last = (lang["spaces"] as? Bool ?? true ? "(?:^|[\\s\(punctuation)])" : "") + pattern(lastWords) + "[\\s\(punctuation)]*$"

// Words the recognizer should expect, and fixes for words it keeps getting wrong
let vocabulary = list("vocabulary")
let corrections = ((words["corrections"] ?? (lang["words"] as? [String: Any])?["corrections"]) as? [String: String] ?? [:])
    .filter { $0.key.contains { !$0.isWhitespace } }.sorted { ($0.key.count, $0.key) > ($1.key.count, $1.key) }
func correct(_ s: String) -> String {
    corrections.reduce(s) { $0.replacingOccurrences(of: pattern([$1.key]), with: NSRegularExpression.escapedTemplate(for: $1.value), options: [.regularExpression, .caseInsensitive]) }
}

func find(_ p: String, in s: String) -> Range<String.Index>? { s.range(of: p, options: [.regularExpression, .caseInsensitive]) }

// Joins the recognizer's partial results into one text
struct Dictation {
    var committed = "", current = "", capturing = false
    private var finished = "", finishedAt = Date.distantPast
    var all: String { committed + current }

    // After a pause the recognizer drops earlier text and starts over, so keep finished parts separately
    mutating func commit() {
        if capturing || find(wake, in: current) != nil { committed += current + " " } else { committed = "" }
        current = ""
    }
    mutating func hear(_ result: String, at now: Date = Date()) {
        var t = result
        // The recognizer can repeat a part right after finishing it. That part is already in committed
        if !finished.isEmpty, now.timeIntervalSince(finishedAt) < 1.5, t.hasPrefix(finished) { t = String(t.dropFirst(finished.count)).trimmingCharacters(in: marks) }
        guard !t.isEmpty else { return }
        // Same beginning means the recognizer rewrote the text, for example spoken numbers into digits, not a new start
        if t.count * 2 < current.count, !current.hasPrefix(t), t.prefix(2) != current.prefix(2) { commit() }
        current = t
    }
    mutating func end(at now: Date = Date()) {
        if !current.isEmpty { finished = current; finishedAt = now }
        commit()
    }
}
// Punctuation and spacing may still change after the end word, so compare only letters and digits
func same(_ a: String, _ b: String) -> Bool { plain(a) == plain(b) }

func plain(_ s: String) -> [Character] { Array(s.lowercased().filter { $0.isLetter || $0.isNumber }) }

/// What the text heard so far means
enum Meaning: Equatable {
    case nothing                // no wake word yet
    case canceled
    case dictating(String)
    case ending(String)         // the end word was said: send if silence follows
    case finished(String)       // send right away
}
func meaning(of all: String) -> Meaning {
    guard let w = find(wake, in: all) else { return .nothing }
    let rest = String(all[w.upperBound...])
    if find(cancel, in: rest) != nil { return .canceled }
    if let end = find(finish, in: rest) { return .finished(rest[..<end.lowerBound].trimmingCharacters(in: marks)) }
    let body = rest.trimmingCharacters(in: marks)
    if let end = find(last, in: body) { return .ending(body[..<end.lowerBound].trimmingCharacters(in: marks)) }
    return .dictating(body)
}

/// Returns "backend" for "switch to the backend session", or nil if it is not a switch command
func switchName(_ body: String) -> String? {
    let said = body.trimmingCharacters(in: marks)
    guard said.count <= lang["switch_max"] as? Int ?? 30, let p = lang["switch"] as? String,
          let m = (try? NSRegularExpression(pattern: p, options: .caseInsensitive))?.firstMatch(in: said, range: NSRange(said.startIndex..., in: said)),
          let r = (1..<m.numberOfRanges).lazy.compactMap({ Range(m.range(at: $0), in: said) }).first else { return nil }
    let name = said[r].trimmingCharacters(in: marks)
    return name.isEmpty ? nil : name
}

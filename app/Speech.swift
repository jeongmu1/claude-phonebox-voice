// Understands what was said. No audio or network here, so tests can cover all of it

import Foundation

// MARK: - Words to listen for

let punctuation = ",.!?。、，！？¿¡"
let marks = CharacterSet(charactersIn: punctuation + " \n")

let wakeWords = list("wake")
let lastWords = list("send_after_pause")
let finishWords = list("send_now")
let cancelWords = list("cancel")
/// The words file keeps the list of the version it was made with, so add what is new since
let stopReadingWords = list("stop_reading") + defaultList("stop_reading")

let wake = pattern(wakeWords) + (lang["wake_suffix"] as? String ?? "")
private let wakeAtStart = "^[\\s\(punctuation)]*" + wake
/// Not as a part of a longer word or expression: "클로드가", "claude.md"
private let wakeAfterPause =
    "^[ \(punctuation)]*\(pause)[\\s\(punctuation)]*" + wake + "(?=[,!?。、，！？]|\\.?(?:\\s|$))"
let finish = pattern(finishWords)
let cancel = pattern(cancelWords) + atEnd
let last = lastPattern()
/// Only these words and nothing else: the wake word has stopped the reading, so there is nothing to send
private let stopReading = "^" + pattern(stopReadingWords) + atEnd
/// The user cancels and starts again without a pause
private let cancelThenWake = pattern(cancelWords) + "[\\s\(punctuation)]*(?=\(wake))"

/// Nothing but spaces and punctuation may follow
private let atEnd = "[\\s\(punctuation)]*$"

/// Matches any of the phrases, however the recognizer writes them.
/// It may insert spaces, so allow them between letters, and a comma where the phrase has a space ("Hey, Claude")
func pattern(_ phrases: [String]) -> String {
    "(?:" + phrases.map(phrasePattern).joined(separator: "|") + ")"
}

/// Languages such as Japanese have no spaces between words
private let hasSpaces = lang["spaces"] as? Bool ?? true

private let latin = "A-Za-z0-9À-ÖØ-öø-ÿ"

private func phrasePattern(_ phrase: String) -> String {
    let words = phrase.split(whereSeparator: { $0.isWhitespace })
    let wordPatterns = words.map { word in
        word.map { NSRegularExpression.escapedPattern(for: String($0)) }.joined(separator: "\\s*")
    }
    // Latin words must not match inside longer words
    let before = isLatin(words.first?.first) ? "(?<![\(latin)])" : ""
    let after = isLatin(words.last?.last) ? "(?![\(latin)])" : ""
    return before + wordPatterns.joined(separator: "[\\s,、，]*") + after
}

private func isLatin(_ character: Character?) -> Bool {
    guard let character else { return false }
    return String(character).range(of: "[\(latin)]", options: .regularExpression) != nil
}

/// The end word counts only at the end of the text, and not after what the language excludes,
/// such as numbers in Japanese: "80%以上" means "80% or more"
private func lastPattern() -> String {
    // Without spaces between words, the end word may follow directly
    let before = hasSpaces ? "(?:^|[\\s\(punctuation)])" : ""
    let notAfter = lang["end_not_after"] as? String ?? ""
    // The exclusion is made for the default words. Words the user chose always count
    let defaults = defaultList("send_after_pause")
    let phrases = lastWords.map { (defaults.contains($0) ? notAfter : "") + phrasePattern($0) }
    return before + "(?:" + phrases.joined(separator: "|") + ")" + atEnd
}

func find(_ pattern: String, in text: String) -> Range<String.Index>? {
    text.range(of: pattern, options: [.regularExpression, .caseInsensitive])
}

// MARK: - Corrections

/// Words the recognizer should expect
let vocabulary = list("vocabulary")

/// Fixes for words it keeps getting wrong, longest first
let corrections = loadCorrections()

private func loadCorrections() -> [(key: String, value: String)] {
    let defaults = (lang["words"] as? [String: Any])?["corrections"]
    let all = (words["corrections"] ?? defaults) as? [String: String] ?? [:]
    return
        all
        .filter { wrong, _ in wrong.contains { !$0.isWhitespace } }
        .sorted { ($0.key.count, $0.key) > ($1.key.count, $1.key) }
}

/// Replaces words the recognizer got wrong
func correct(_ text: String) -> String {
    var text = text
    for (wrong, right) in corrections {
        text = text.replacingOccurrences(
            of: pattern([wrong]),
            with: NSRegularExpression.escapedTemplate(for: right),
            options: [.regularExpression, .caseInsensitive]
        )
    }
    return text
}

// MARK: - Joining results

/// Marks a pause in the text. Not a space, because the recognizer writes spaces without a pause too
private let pause = "\n"

/// Joins the recognizer's partial results into one text
struct Dictation {
    /// Parts that are finished
    var committed = ""
    /// The part the recognizer may still change
    var current = ""
    /// The wake word was said
    var capturing = false
    /// Also true while the last message is being sent and nobody has acted on the new one yet
    var hasStarted: Bool { capturing || find(wake, in: all) != nil }
    /// The best guess for the current part, if another guess was used because it has the wake word
    private var passedOver = ""
    private var finished = ""
    private var finishedPassedOver = ""
    private var finishedAt = Date.distantPast

    var all: String { committed + current }

    /// After a pause the recognizer drops earlier text and starts over, so keep finished parts separately
    mutating func commit() {
        if hasStarted {
            committed += current + pause
        } else {
            committed = ""
        }
        current = ""
    }

    /// Takes the recognizer's guesses for the same speech, best first. The best one may have lost the wake word:
    /// "클로드" can become "플로" in the last result. So until the wake word was said, look for it in the others too
    mutating func hear(_ guesses: [String], at now: Date = Date()) {
        let guesses = guesses.map(singleSpaced)
        guard let best = guesses.first else { return }
        if let repeated = repeatOfFinished(best, at: now) {
            passedOver = ""
            return hear(repeated, at: now)
        }
        // A new part keeps the best guess. Another guess may begin like the part before and would replace it
        let isNewPart = find(wake, in: current) != nil && startsOver(best)
        let isWaiting = !isNewPart && find(wake, in: committed) == nil && find(wake, in: best) == nil
        // Only at the beginning, because a guess further on is more likely to be wrong
        let woken = isWaiting ? guesses.first { find(wakeAtStart, in: $0) != nil } : nil
        hear(woken ?? best, at: now)
        passedOver = woken == nil ? "" : best
    }

    /// The recognizer can repeat a finished part with the guess that was passed over. Returns the repeat as it
    /// was accepted the first time, so that it is recognized as one
    private func repeatOfFinished(_ best: String, at now: Date) -> String? {
        guard !finishedPassedOver.isEmpty, hasJustFinished(at: now), best.hasPrefix(finishedPassedOver) else {
            return nil
        }
        let more = best.dropFirst(finishedPassedOver.count)
        // A longer word is another word: "플로" is not repeated in "플로차트"
        if let next = more.first, next.isLetter || next.isNumber { return nil }
        return finished + more
    }

    private func hasJustFinished(at now: Date) -> Bool {
        !finished.isEmpty && now.timeIntervalSince(finishedAt) < 1.5
    }

    /// One space is enough. The patterns look past a single one
    private func singleSpaced(_ text: String) -> String {
        text.replacingOccurrences(of: "\\s+", with: " ", options: .regularExpression)
    }

    /// Takes a partial result, which usually repeats the current part with more words
    mutating func hear(_ result: String, at now: Date = Date()) {
        var text = singleSpaced(result)
        // The recognizer can repeat a part right after finishing it. That part is already in committed
        if hasJustFinished(at: now), text.hasPrefix(finished) {
            if !continuesLastWord(text) {
                text = String(text.dropFirst(finished.count)).trimmingCharacters(in: marks)
            } else if isMoreThanOneWord(finished) {
                // "run the test" became "run the tests", so the new text replaces the finished part
                if committed.hasSuffix(finished + pause) { committed.removeLast(finished.count + 1) }
                finished = ""
            }
            // Otherwise it is a new word that begins like the finished one: "add" is not repeated in "address"
        }
        guard !text.isEmpty else { return }
        if startsOver(text) { commit() }
        current = text
    }

    /// The text begins with the finished part, but its last word is longer now
    private func continuesLastWord(_ text: String) -> Bool {
        let next = text.dropFirst(finished.count).first
        let goesOn = next.map { $0.isLetter || $0.isNumber } ?? false
        return goesOn && hasSpaces
    }

    private func isMoreThanOneWord(_ text: String) -> Bool {
        text.contains { $0.isWhitespace } || find(wake, in: text) != nil
    }

    /// Much shorter text means a new start. The same beginning means the recognizer rewrote the text,
    /// for example spoken numbers into digits
    private func startsOver(_ text: String) -> Bool {
        let muchShorter = text.count * 2 < current.count
        let sameBeginning = current.hasPrefix(text) || text.prefix(2) == current.prefix(2)
        return muchShorter && !sameBeginning
    }

    /// Call after the last result before a pause
    mutating func end(at now: Date = Date()) {
        if !current.isEmpty {
            finished = current
            finishedPassedOver = passedOver
            finishedAt = now
        }
        commit()
    }
}

/// Punctuation and spacing may still change after the end word, so compare only letters and digits
func same(_ first: String, _ second: String) -> Bool {
    plain(first) == plain(second)
}

/// Only the letters and digits, in lower case
func plain(_ text: String) -> [Character] {
    Array(text.lowercased().filter { $0.isLetter || $0.isNumber })
}

// MARK: - Meaning

/// What the text heard so far means
enum Meaning: Equatable {
    /// No wake word yet
    case nothing
    /// The cancel word was said: discard if silence follows
    case canceling(String)
    /// Only a word such as "stop" was said: stop reading aloud if silence follows
    case stoppingReading
    case dictating(String)
    /// The end word was said: send if silence follows
    case ending(String)
    /// Send right away
    case finished(String)
}

/// Looks at the whole text every time, because the recognizer may rewrite earlier words
func meaning(of all: String) -> Meaning {
    guard let start = find(wake, in: all) else { return .nothing }
    let rest = withoutRepeatedWake(all[start.upperBound...], first: all[start])
    if let canceled = find(cancelThenWake, in: rest) {
        return meaning(of: String(rest[canceled.upperBound...]))
    }
    let body = rest.trimmingCharacters(in: marks)
    if find(stopReading, in: body) != nil {
        return .stoppingReading
    }
    // Before the end words, because the cancel word may end with one of them
    if isCanceled(body) {
        return .canceling(message(body))
    }
    if let end = find(finish, in: body) {
        let message = message(body[..<end.lowerBound])
        return isCanceled(message) ? .canceling(message) : .finished(message)
    }
    if let end = find(last, in: body) {
        let message = message(body[..<end.lowerBound])
        return isCanceled(message) ? .canceling(message) : .ending(message)
    }
    return .dictating(message(body))
}

/// The wake word can come twice: the user repeats it when nothing seems to happen, or the recognizer does.
/// Only after a pause, and only the same word, because the message itself may begin with a similar one
private func withoutRepeatedWake(_ rest: Substring, first: Substring) -> String {
    var rest = String(rest)
    while let again = find(wakeAfterPause, in: rest) {
        let next = rest[again].trimmingCharacters(in: marks)
        guard sameWake(next, String(first)), !startsWithLongerPhrase(rest, than: next) else { break }
        rest = String(rest[again.upperBound...])
    }
    return rest
}

/// "클로드" and "클로드야" are the same wake word
private func sameWake(_ first: String, _ second: String) -> Bool {
    guard let first = find(pattern(wakeWords), in: first).map({ first[$0] }),
        let second = find(pattern(wakeWords), in: second).map({ second[$0] })
    else { return false }
    return same(String(first), String(second))
}

/// The message may be about "Claude Code" when the wake word is "Claude"
private func startsWithLongerPhrase(_ text: String, than wake: String) -> Bool {
    let text = text.trimmingCharacters(in: marks)
    // Also as the recognizer misspells it, because the corrections are made later
    return (vocabulary + corrections.map { $0.key }).contains { phrase in
        plain(phrase).count > plain(wake).count && find("^" + pattern([phrase]), in: text) != nil
    }
}

private func message<Text: StringProtocol>(_ text: Text) -> String {
    text.trimmingCharacters(in: marks).replacingOccurrences(of: pause, with: " ")
}

/// The message to send when the Send button is pressed, as if the end word had just been said.
/// nil if the user has canceled it
func messageToSend(_ meaning: Meaning) -> String? {
    switch meaning {
    case .nothing, .canceling, .stoppingReading:
        return nil
    case .dictating(let body), .ending(let body), .finished(let body):
        return body
    }
}

/// The cancel word may also be part of the message ("add a cancel message button"), so it counts only at the end
private func isCanceled(_ message: String) -> Bool {
    find(cancel, in: message) != nil
}

/// Returns "backend" for "switch to the backend session", or nil if it is not a switch command
func switchName(_ body: String) -> String? {
    let exclusion = lang["switch_not"] as? String ?? ""
    let isMore = !exclusion.isEmpty && find(exclusion, in: body) != nil
    return isMore ? nil : nameAfterSwitch(body)
}

/// The session of a message that is not clearly a switch command, but means one that is open:
/// it has exactly the title that was said, or the message is nothing but its name, as in "backend session"
func sessionMeant(by body: String, among open: [Session], current: Int?) -> Session? {
    if let title = switchTitle(body, among: open.map { $0.title }) {
        return open.first { $0.title == title }
    }
    guard let name = nameAfterSwitch(body, pattern: "switch_maybe"), plain(name).count > 1 else { return nil }
    return pick(name, from: open, current: current)
}

/// A title may contain words that usually start another instruction, as in "switch to the X and Y session".
/// So if a session has exactly this title, it is a switch command after all
func switchTitle(_ body: String, among titles: [String]) -> String? {
    guard let name = nameAfterSwitch(body), !plain(name).isEmpty else { return nil }
    return titles.first { same($0, name) }
}

private func nameAfterSwitch(_ body: String, pattern key: String = "switch") -> String? {
    let said = body.trimmingCharacters(in: marks)
    let maxLength = lang["switch_max"] as? Int ?? 30
    guard said.count <= maxLength,
        let pattern = lang[key] as? String, !pattern.isEmpty,
        let regex = try? NSRegularExpression(pattern: pattern, options: .caseInsensitive),
        let match = regex.firstMatch(in: said, range: NSRange(said.startIndex..., in: said))
    else { return nil }

    // The pattern has one group per way to say it. Use the first one that matched
    for group in 1..<match.numberOfRanges {
        guard let range = Range(match.range(at: group), in: said) else { continue }
        let name = said[range].trimmingCharacters(in: marks)
        return name.isEmpty ? nil : name
    }
    return nil
}

// Compares words by sound, because speech and a session name may use different scripts:
// the recognizer writes "폰박스" for a session named "PhoneBox"

import Foundation

/// Less than 1, so that the same letters are still the better match
private let sameSound = 0.9

/// How much of the spoken name is found in the words of the session, from 0 to 1.
/// `similarity` compares a single word by its letters
func soundScore(_ spoken: String, in names: [String], similarity: (String) -> Double) -> Double {
    let said = scriptWords(spoken)
    let named = names.map(scriptWords)
    var credit = said.map(similarity)
    // One word may be written as several: "백 엔드" for "backend", "풀리퀘스트" for "pull request"
    for run in runs(of: said) {
        let best = named.map { bestSound(said[run], in: $0) }.max() ?? 0
        for index in run { credit[index] = max(credit[index], best * sameSound) }
    }
    // One word must not make up for another: "phonebox issue" is not "폰박스". A single letter may be a particle
    guard zip(said, credit).allSatisfy({ $0.count == 1 || $1 >= 0.5 }) else { return 0 }
    let length = said.reduce(0) { $0 + $1.count }
    guard length > 0 else { return 0 }
    return zip(said, credit).reduce(0) { $0 + Double($1.0.count) * $1.1 } / Double(length)
}

/// How similar the words sound to the best fitting ones of a name, or 0 if that may be a coincidence
private func bestSound(_ said: ArraySlice<String>, in words: [String]) -> Double {
    let spoken = said.joined()
    let sound = said.map(consonants).joined()
    let scores = runs(of: words).map { run -> Double in
        let written = words[run].joined()
        // Word by word, because they may be in different scripts, and as one: "풀리퀘스트" has one r, "pull request" two
        let others = [words[run].map(consonants).joined(), consonants(written)]
        let score = others.map { soundSimilarity(sound, $0) }.max() ?? 0
        // Otherwise "phonebox issue" would be similar to "phonebox"
        if said.count > 1 { return score == 1 ? 1 : 0 }
        if min(sound.count, others[0].count) >= 4 { return score >= 0.75 ? score : 0 }
        // A few consonants say little, so they must be the same. Within one script the letters tell more:
        // "서버" is not "소비". Two consonants need as many syllables too: "서버" is "server" and not "shop"
        let isSame = score == 1 && isLatin(spoken) != isLatin(written)
        let isLong = sound.count > 2 || (sound.count == 2 && syllables(spoken) == syllables(written))
        return isSame && isLong ? 1 : 0
    }
    return scores.max() ?? 0
}

/// 1 for the same sounds, and less for each one that is missing, added or different (the Levenshtein distance)
func soundSimilarity(_ first: String, _ second: String) -> Double {
    let first = Array(first)
    let second = Array(second)
    guard !first.isEmpty, !second.isEmpty else { return 0 }
    var distances = Array(0...second.count)
    for (row, sound) in first.enumerated() {
        var diagonal = distances[0]
        distances[0] = row + 1
        for (column, other) in second.enumerated() {
            let replaced = diagonal + (sound == other ? 0 : 1)
            diagonal = distances[column + 1]
            distances[column + 1] = min(replaced, diagonal + 1, distances[column] + 1)
        }
    }
    return 1 - Double(distances[second.count]) / Double(max(first.count, second.count))
}

/// Every one to three neighboring words
private func runs(of words: [String]) -> [Range<Int>] {
    words.indices.flatMap { start in
        (1...3).map { start..<(start + $0) }.filter { $0.upperBound <= words.count }
    }
}

// MARK: - Words

/// Splits where the script changes too: "PhoneBox이슈" becomes "phonebox" and "이슈"
private func scriptWords(_ text: String) -> [String] {
    var words: [String] = []
    var last: Bool?
    // Composed, so that a Korean syllable is a single character
    for character in text.lowercased().precomposedStringWithCanonicalMapping {
        guard character.isLetter || character.isNumber else {
            last = nil
            continue
        }
        let latin = isLatin(String(character))
        if latin == last {
            words[words.count - 1].append(character)
        } else {
            words.append(String(character))
        }
        last = latin
    }
    return words
}

private func isLatin(_ text: String) -> Bool {
    text.unicodeScalars.allSatisfy { $0.value < 0x250 }
}

// MARK: - Sound

/// The consonants of a word, with similar ones written the same. Vowels differ too much between languages:
/// "backend", "백엔드" and "バックエンド" are all "pknt"
func consonants(_ word: String) -> String {
    isLatin(word) ? latinSounds(word) : asianSounds(word)
}

private func syllables(_ word: String) -> Int {
    let korean = word.unicodeScalars.filter { (0xAC00...0xD7A3).contains($0.value) }.count
    if korean > 0 { return korean }
    let latin = word.applyingTransform(.toLatin, reverse: false) ?? word
    let plainLatin = latin.folding(options: .diacriticInsensitive, locale: nil)
    // The e at the end of "node" is silent
    let silent = "(?<=[a-z][^aeiouy])e$"
    let heard = plainLatin.replacingOccurrences(of: silent, with: "", options: .regularExpression)
    return heard.split { !"aeiouy".contains($0) }.count
}

/// Sounds of the first and last letters of Korean syllables in Unicode order, _ for a silent one
private let koreanInitials = "k k n t t r m p p s s _ j j j k t p _".split(separator: " ")
private let koreanFinals = "_ k k k n n n t r k m r r r p r m p p t t nk t t k t p _".split(separator: " ")

private func asianSounds(_ word: String) -> String {
    var result = ""
    var endsInVowel = true
    for scalar in word.unicodeScalars {
        switch scalar.value {
        case 0xAC00...0xD7A3:
            let syllable = Int(scalar.value - 0xAC00)
            let initial = koreanInitials[syllable / 588]
            // Without a vowel between them, two of the same are heard as one: "롤러"
            result += !endsInVowel && result.last == initial.last ? "" : initial
            result += koreanFinals[syllable % 28]
            endsInVowel = syllable % 28 == 0
        case 0x3040...0x30FF:
            endsInVowel = true
            result.unicodeScalars.append(scalar)  // kana can only be read together
        default:
            break  // the sound of a Chinese character depends on the language
        }
    }
    result = result.replacingOccurrences(of: "_", with: "")
    guard let latin = result.applyingTransform(.toLatin, reverse: false), latin != result else {
        return result
    }
    return latinSounds(latin.folding(options: .diacriticInsensitive, locale: nil).lowercased())
}

/// Spelling to sound, in this order. An r without a vowel after it is silent, as in "server" and "서버"
private let spellings = [
    ("tion", "sn"), ("dge?", "j"), ("ge\\b", "j"), ("ph", "p"), ("ch", "j"), ("ck", "k"), ("x", "ks"),
    ("q", "k"), ("c(?=[eiy])", "s"), ("c", "k"), ("r(?![aeiouy])", ""),
    ("g", "k"), ("[bfv]", "p"), ("d", "t"), ("l", "r"), ("z", "j"),
    ("(.)\\1+", "$1"), ("[aeiouywh]", ""),
]

private func latinSounds(_ word: String) -> String {
    spellings.reduce(word) { text, rule in
        text.replacingOccurrences(of: rule.0, with: rule.1, options: .regularExpression)
    }
}

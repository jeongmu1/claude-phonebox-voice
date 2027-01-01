// Settings, language text and the files shared with the scripts

import Foundation

// MARK: - Files

private let home = FileManager.default.homeDirectoryForCurrentUser
let base = home.appendingPathComponent("Library/Application Support/PhoneBox")
let wordsFile = script("claude-voice-words.json")
let logFile = script(".claude-voice-log")

/// For tests: --parse <language file> <words file> <speech> [titles of open sessions], see main.swift.
/// Anything after --parse counts, so that a wrong call never starts listening
let parsing = CommandLine.arguments.dropFirst().first == "--parse"

let lang = loadJSON(parsing ? argument(2) : script("claude-lang.json"))
let words = loadJSON(parsing ? argument(3) : wordsFile)

/// A file in the folder that PhoneBox scripts, the pages and this app share
func script(_ name: String) -> URL {
    base.appendingPathComponent("scripts/" + name)
}

/// Tells the sync script to stop the answer it reads aloud, and to drop one that is waiting
func stopReadingAloud() {
    try? Data().write(to: script(".claude-voice-stop"))
}

private func argument(_ index: Int) -> URL {
    URL(fileURLWithPath: CommandLine.arguments[index])
}

/// Returns an empty dictionary if the file is missing or broken
func loadJSON(_ url: URL) -> [String: Any] {
    guard let data = try? Data(contentsOf: url) else { return [:] }
    return (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] ?? [:]
}

/// Whether the user changed the words since the app started. `words` is read only once.
/// The learning switch does not count, because it works without a restart
func wordsChanged(in saved: [String: Any]) -> Bool {
    // Empty means the file could not be read, for example while it is being written
    guard !saved.isEmpty else { return false }
    var before = words
    var now = saved
    before["learn"] = nil
    now["learn"] = nil
    return !NSDictionary(dictionary: now).isEqual(to: before)
}

/// Whether another language was installed since the app started
func languageChanged() -> Bool {
    guard let installed = loadJSON(script("claude-lang.json"))["lang"] as? String else { return false }
    return installed != lang["lang"] as? String
}

// MARK: - Values

/// Text in the user's language. {0}, {1} are replaced by the arguments
func tr(_ key: String, _ arguments: String...) -> String {
    var text = (lang["app"] as? [String: String])?[key] ?? key
    for (index, argument) in arguments.enumerated() {
        text = text.replacingOccurrences(of: "{\(index)}", with: argument)
    }
    return text
}

/// The user's words, or the defaults of the language if there are none
func list(_ key: String) -> [String] {
    // A blank phrase would match everything
    let own = (words[key] as? [String] ?? []).filter { $0.contains { !$0.isWhitespace } }
    return own.isEmpty ? defaultList(key) : own
}

func defaultList(_ key: String) -> [String] {
    (lang["words"] as? [String: Any])?[key] as? [String] ?? []
}

/// Whether a setting in the words file is on. Everything is on unless switched off
func isOn(_ key: String) -> Bool {
    words[key] as? Bool ?? true
}

// MARK: - Log

/// Records when and why listening was interrupted, never what was said
func note(_ event: String) {
    let old = (try? String(contentsOf: logFile, encoding: .utf8)) ?? ""
    let kept = old.split(separator: "\n").suffix(199).joined(separator: "\n")
    let time = ISO8601DateFormatter().string(from: Date())
    let log = "\(kept)\n\(time) \(event)\n"
    try? log.write(to: logFile, atomically: true, encoding: .utf8)
}

// Settings, language text and the files shared with the scripts
import Foundation

let base = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Application Support/PhoneBox")
// For tests: --parse <language file> <words file> <speech>, see main.swift
let parsing = CommandLine.arguments.count == 5 && CommandLine.arguments[1] == "--parse"
func script(_ name: String) -> URL { base.appendingPathComponent("scripts/" + name) }
let wordsFile = script("claude-voice-words.json")
func loadJSON(_ url: URL) -> [String: Any] { ((try? JSONSerialization.jsonObject(with: Data(contentsOf: url))) as? [String: Any]) ?? [:] }
let lang = loadJSON(parsing ? URL(fileURLWithPath: CommandLine.arguments[2]) : script("claude-lang.json"))
let words = loadJSON(parsing ? URL(fileURLWithPath: CommandLine.arguments[3]) : wordsFile)
func tr(_ key: String, _ args: String...) -> String {
    var s = (lang["app"] as? [String: String])?[key] ?? key
    for (i, a) in args.enumerated() { s = s.replacingOccurrences(of: "{\(i)}", with: a) }
    return s
}
func list(_ key: String) -> [String] {
    for l in [words[key], (lang["words"] as? [String: Any])?[key]] {
        let l = (l as? [String] ?? []).filter { !$0.isEmpty }
        if !l.isEmpty { return l }
    }
    return []
}
func isOn(_ key: String) -> Bool { words[key] as? Bool ?? true }

// Records when and why listening was interrupted, never what was said
let logFile = script(".claude-voice-log")
func note(_ event: String) {
    let old = (try? String(contentsOf: logFile, encoding: .utf8))?.split(separator: "\n").suffix(199).joined(separator: "\n") ?? ""
    try? (old + "\n" + ISO8601DateFormatter().string(from: Date()) + " " + event + "\n").write(to: logFile, atomically: true, encoding: .utf8)
}

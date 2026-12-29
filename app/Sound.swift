// Sounds, and lowering the volume while taking dictation

import AppKit

func chime(_ name: String) {
    if isOn("chime") { NSSound(named: name)?.play() }
}

/// Holds "<original volume> <lowered volume>". It is a file so the original survives a crash
private let volumeFile = script(".claude-volume")

private func volume() -> Int? {
    let script = NSAppleScript(source: "output volume of (get volume settings)")
    guard let answer = script?.executeAndReturnError(nil).stringValue else { return nil }
    return Int(answer)
}

private func setVolume(_ level: Int) {
    NSAppleScript(source: "set volume output volume \(level)")?.executeAndReturnError(nil)
}

/// Lowers the volume so music does not drown out the speech
func duck() {
    let alreadyLow = FileManager.default.fileExists(atPath: volumeFile.path)
    guard isOn("lower_music"), !alreadyLow, let original = volume(), original > 3 else { return }
    let lowered = max(1, original / 4)
    try? "\(original) \(lowered)".write(to: volumeFile, atomically: true, encoding: .utf8)
    setVolume(lowered)
}

/// Restores the volume. Does nothing if it was not lowered
func unduck() {
    guard let saved = try? String(contentsOf: volumeFile, encoding: .utf8) else { return }
    try? FileManager.default.removeItem(at: volumeFile)
    let levels = saved.split(separator: " ").compactMap { Int($0) }
    guard levels.count == 2, let now = volume() else { return }
    let original = levels[0]
    let lowered = levels[1]
    // Leave it alone if the user changed it meanwhile
    if abs(now - lowered) <= 2 { setVolume(original) }
}

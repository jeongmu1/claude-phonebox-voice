import AppKit

func chime(_ name: String) { if isOn("chime") { NSSound(named: name)?.play() } }

// Lower the output volume while taking dictation. The original value is kept in a file so it survives a crash
let volumeFile = script(".claude-volume")
func volume() -> Int? { NSAppleScript(source: "output volume of (get volume settings)")?.executeAndReturnError(nil).stringValue.flatMap { Int($0) } }
func setVolume(_ v: Int) { NSAppleScript(source: "set volume output volume \(v)")?.executeAndReturnError(nil) }
func duck() {
    guard isOn("lower_music"), !FileManager.default.fileExists(atPath: volumeFile.path), let v = volume(), v > 3 else { return }
    let low = max(1, v / 4)
    try? "\(v) \(low)".write(to: volumeFile, atomically: true, encoding: .utf8)
    setVolume(low)
}
func unduck() {
    guard let t = try? String(contentsOf: volumeFile, encoding: .utf8) else { return }
    try? FileManager.default.removeItem(at: volumeFile)
    let n = t.split(separator: " ").compactMap { Int($0) }
    if n.count == 2, let now = volume(), abs(now - n[1]) <= 2 { setVolume(n[0]) }  // leave it alone if the user changed it meanwhile
}

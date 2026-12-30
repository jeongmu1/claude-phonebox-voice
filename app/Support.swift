// Small helpers for time and System Settings, and for ending the app without leaving the volume low

import AppKit

/// Runs the action on the main thread after some seconds
func after(_ delay: Double, _ action: @escaping () -> Void) {
    DispatchQueue.main.asyncAfter(deadline: .now() + delay, execute: action)
}

func seconds(since date: Date) -> Double {
    Date().timeIntervalSince(date)
}

/// Pages of System Settings > Privacy & Security
enum PrivacyPage: String {
    case microphone = "Privacy_Microphone"
    case speechRecognition = "Privacy_SpeechRecognition"
}

/// Opens the page where the user can allow what was denied. macOS asks only once by itself
func openPrivacySettings(_ page: PrivacyPage) {
    let address = "x-apple.systempreferences:com.apple.preference.security?" + page.rawValue
    if let url = URL(string: address) { NSWorkspace.shared.open(url) }
}

func quitApp() {
    unduck()
    exit(0)
}

/// Opens the app again a second after this one has quit, because macOS opens only one copy at a time
func restartApp() {
    unduck()
    let process = Process()
    process.executableURL = URL(fileURLWithPath: "/bin/sh")
    process.arguments = ["-c", "sleep 1; exec /usr/bin/open -g \"$0\"", Bundle.main.bundlePath]
    try? process.run()
    exit(0)
}

// Small helpers for time, and for ending the app without leaving the volume low

import Foundation

/// Runs the action on the main thread after some seconds
func after(_ delay: Double, _ action: @escaping () -> Void) {
    DispatchQueue.main.asyncAfter(deadline: .now() + delay, execute: action)
}

func seconds(since date: Date) -> Double {
    Date().timeIntervalSince(date)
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

// The message buttons on the phone. PhoneBox pages can only start scripts, so scripts/claude-button.sh
// passes them on as signals

import Foundation

enum Button {
    case send
    case discard
    case again
}

/// macOS ignores these signals by default, so one that arrives while the app is starting never ends it.
/// Keep them the same as in claude-button.sh
private let buttonSignals: [(signal: Int32, button: Button)] = [
    (SIGINFO, .send),
    (SIGURG, .discard),
    (SIGIO, .again),
]

/// Has to be kept, or the signals are no longer received
private var signalSources: [DispatchSourceSignal] = []

/// Calls `onPress` on the main thread
func listenForButtons(onPress: @escaping (Button) -> Void) {
    for (signal, button) in buttonSignals {
        let source = DispatchSource.makeSignalSource(signal: signal, queue: .main)
        source.setEventHandler { onPress(button) }
        source.resume()
        signalSources.append(source)
    }
}

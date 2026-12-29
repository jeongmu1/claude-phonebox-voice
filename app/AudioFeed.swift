// Hands microphone audio to the current recognition request

import AVFoundation
import Speech

/// Audio arrives on its own thread while requests are replaced on the main thread, so everything is locked
final class AudioFeed {
    private let lock = NSLock()
    private var request: SFSpeechAudioBufferRecognitionRequest?
    private var held: [AVAudioPCMBuffer] = []
    private let maxHeld = 100

    /// Continues with a new request, starting with the audio held since the last one stopped
    func use(_ newRequest: SFSpeechAudioBufferRecognitionRequest) {
        lock.lock()
        defer { lock.unlock() }
        request?.endAudio()
        request = newRequest
        held.forEach(newRequest.append)
        held = []
    }

    /// The recognizer stopped: keep incoming audio for the next request so no words are lost in between
    func hold() {
        lock.lock()
        defer { lock.unlock() }
        request = nil
    }

    func clearHeld() {
        lock.lock()
        defer { lock.unlock() }
        held = []
    }

    func append(_ buffer: AVAudioPCMBuffer) {
        lock.lock()
        defer { lock.unlock() }
        if let request {
            request.append(buffer)
        } else if held.count < maxHeld {
            held.append(buffer)
        }
    }
}

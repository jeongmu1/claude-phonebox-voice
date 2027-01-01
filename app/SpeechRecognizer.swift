// Turns microphone audio into text, on this Mac only. What the text means is decided elsewhere

import AVFoundation
import Speech

/// Use from the main thread only. The callbacks are called there too
final class SpeechRecognizer {
    /// The microphone is running. Call `listen()` to start recognizing
    var onMicrophoneReady: () -> Void = {}
    /// Listening is not possible. The text says why
    var onFailure: (String) -> Void = { _ in }
    /// Everything heard since the last start or pause as a few guesses, best first,
    /// and whether this is the last result before a pause
    var onText: (_ guesses: [String], _ ended: Bool) -> Void = { _, _ in }
    /// Recognition stopped and starts again by itself. The error is nil if it simply finished
    var onInterruption: (Error?) -> Void = { _ in }

    let engine = AVAudioEngine()
    private(set) var requestStarted = Date()
    var hasListened: Bool { task != nil }

    private let microphoneRetryDelay = 0.5
    private let restartDelay = 0.2
    private let maxGuesses = 4  // later ones are too unlikely

    private let expected: ExpectedWords
    private let feed = AudioFeed()
    private let recognizer = SFSpeechRecognizer(
        locale: Locale(identifier: lang["locale"] as? String ?? "en-US")
    )
    private var task: SFSpeechRecognitionTask?
    /// Goes up with every request, so late results of old ones can be ignored
    private var generation = 0
    private var microphoneStart = 0

    init(expected: ExpectedWords) {
        self.expected = expected
    }

    // MARK: - Microphone

    /// Also used to start over when the audio device changes. Retries of an earlier start then end
    func startMicrophone() {
        microphoneStart += 1
        tryMicrophone(tries: 5)
    }

    private func tryMicrophone(tries: Int) {
        guard let recognizer, recognizer.supportsOnDeviceRecognition else {
            return onFailure(tr("no_ondevice"))
        }
        engine.stop()
        let input = engine.inputNode
        input.removeTap(onBus: 0)
        let format = input.outputFormat(forBus: 0)
        guard format.sampleRate > 0 else {
            return retryMicrophone(tries, problem: tr("no_mic"))
        }
        feed.clearHeld()  // it may have the old format
        input.installTap(onBus: 0, bufferSize: 2048, format: format) { [feed] buffer, _ in
            feed.append(buffer)
        }
        do {
            try engine.start()
        } catch {
            return retryMicrophone(tries, problem: tr("mic_fail"))
        }
        onMicrophoneReady()
    }

    /// The microphone can be gone for a moment while audio devices switch
    private func retryMicrophone(_ tries: Int, problem: String) {
        guard tries > 0 else { return onFailure(problem) }
        let mine = microphoneStart
        after(microphoneRetryDelay) {
            if mine == self.microphoneStart { self.tryMicrophone(tries: tries - 1) }
        }
    }

    // MARK: - Recognition

    /// Starts a new request. Results of the previous one are ignored from now on
    func listen() {
        generation += 1
        let mine = generation
        task?.cancel()
        let request = makeRequest()
        feed.use(request)
        requestStarted = Date()
        task = recognizer?.recognitionTask(with: request) { result, error in
            DispatchQueue.main.async {
                self.handle(result, error, generation: mine)
            }
        }
    }

    private func makeRequest() -> SFSpeechAudioBufferRecognitionRequest {
        let request = SFSpeechAudioBufferRecognitionRequest()
        request.shouldReportPartialResults = true
        request.requiresOnDeviceRecognition = true
        request.taskHint = .dictation
        request.contextualStrings = expected.phrases
        return request
    }

    private func handle(_ result: SFSpeechRecognitionResult?, _ error: Error?, generation mine: Int) {
        guard mine == generation else { return }
        if let result {
            // Metadata comes with the last result before a pause
            let ended = result.isFinal || result.speechRecognitionMetadata != nil
            onText(result.transcriptions.prefix(maxGuesses).map { $0.formattedString }, ended)
        }
        // onText may have started a new request already
        guard mine == generation else { return }
        if error != nil || result?.isFinal == true {
            restart(after: error)
        }
    }

    private func restart(after error: Error?) {
        onInterruption(error)
        feed.hold()
        generation += 1
        let next = generation
        after(restartDelay) {
            if next == self.generation { self.listen() }
        }
    }
}

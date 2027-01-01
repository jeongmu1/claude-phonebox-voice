// The app itself: connects the parts, follows the message being dictated and decides when to send it

import AVFoundation
import AppKit
import Speech

/// Everything here runs on the main thread
final class Listener: NSObject, NSApplicationDelegate {
    private let expected = ExpectedWords()
    private let phone: PhoneStatus
    private let recognizer: SpeechRecognizer
    private let sender: MessageSender

    private var said = Dictation()
    private var sending = false
    /// The message being sent
    private var outgoing = ""
    private var unsent = UnsentMessage()
    private var lastHeard = Date()
    /// Goes up whenever the words change
    private var changes = 0
    private var ticks = 0

    private let lowerVolumeDelay = 0.25  // let the start sound play first
    private let silenceAfterCommand = 0.8
    private let quitAfterFailureDelay = 3.0
    private let maxDictationSilence = 60.0  // then drop a message nobody finishes
    private let maxRequestAge = 50.0  // start a new request before it gets slow or stops
    private let quietBeforeRefresh = 2.0  // but not while somebody is talking

    // MARK: - Start

    override init() {
        phone = PhoneStatus(expected: expected)
        recognizer = SpeechRecognizer(expected: expected)
        sender = MessageSender(phone: phone)
        super.init()

        phone.isBusy = { self.said.hasStarted || self.sending || self.unsent.text() != nil }
        phone.canSendAgain = { self.unsent.text() != nil }
        recognizer.onMicrophoneReady = { self.startListening() }
        recognizer.onFailure = { problem in self.fail(problem) }
        recognizer.onText = { guesses, ended in self.hear(guesses, ended: ended) }
        recognizer.onInterruption = { error in self.keepWords(interruptedBy: error) }
        sender.onDone = { message, outcome in self.finishSending(message, outcome) }
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        phone.show(.start, tr("perm_check"))
        expected.learnSessionNames()
        expected.learnWords()
        askPermissions()
        quitWhenScreenLocks()
        Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { _ in self.tick() }
        restartWhenAudioDeviceChanges()
    }

    private func askPermissions() {
        SFSpeechRecognizer.requestAuthorization { speech in
            AVCaptureDevice.requestAccess(for: .audio) { microphone in
                DispatchQueue.main.async {
                    guard speech == .authorized, microphone else {
                        openPrivacySettings(speech == .authorized ? .microphone : .speechRecognition)
                        return self.fail(tr("perm_need"))
                    }
                    self.recognizer.startMicrophone()
                }
            }
        }
    }

    private func quitWhenScreenLocks() {
        DistributedNotificationCenter.default().addObserver(
            forName: Notification.Name("com.apple.screenIsLocked"),
            object: nil,
            queue: .main
        ) { _ in
            quitApp()
        }
    }

    private func restartWhenAudioDeviceChanges() {
        NotificationCenter.default.addObserver(
            forName: .AVAudioEngineConfigurationChange,
            object: recognizer.engine,
            queue: .main
        ) { _ in
            note("audio device changed, capturing=\(self.said.capturing)")
            self.recognizer.startMicrophone()
        }
    }

    private func fail(_ problem: String) {
        unduck()
        phone.show(.error, problem)
        after(quitAfterFailureDelay) { exit(1) }
    }

    // MARK: - Listening

    /// The microphone starts at launch, and again when the audio device changes
    private func startListening() {
        if said.hasStarted {
            // Keep what was already said
            said.commit()
            recognizer.listen()
        } else {
            reset()
            phone.show(.listen, "")
        }
    }

    /// Forgets what was said and waits for the wake word
    private func reset() {
        unduck()
        said = Dictation()
        recognizer.listen()
    }

    private func hear(_ guesses: [String], ended: Bool) {
        if guesses.first?.isEmpty == false {
            let before = said.all
            said.hear(guesses)
            lastHeard = Date()
            if !same(said.all, before) { changes += 1 }
        }
        actOnWhatWasSaid()
        if ended { said.end() }
    }

    private func keepWords(interruptedBy error: Error?) {
        if let error = error as NSError? {
            note("recognizer restarted: \(error.domain) \(error.code), capturing=\(said.capturing)")
        }
        said.commit()
    }

    // MARK: - Acting on what was said

    private func actOnWhatWasSaid() {
        guard !sending else { return }
        let meaning = meaning(of: said.all)
        if meaning == .nothing { return stopCapturing() }
        if !said.capturing { startCapturing() }

        switch meaning {
        case .nothing:
            break
        case .canceling(let body):
            phone.show(.capture, body)
            actAfterSilence()
        case .stoppingReading:
            phone.show(.capture, "")
            actAfterSilence()
        case .dictating(let body):
            phone.show(.capture, body)
        case .ending(let body):
            phone.show(.capture, body)
            actAfterSilence()
        case .finished(let body):
            sendOrDrop(body)
        }
    }

    private func startCapturing() {
        said.capturing = true
        unsent.forget()
        chime("Tink")
        after(lowerVolumeDelay) {
            if self.said.capturing { duck() }
        }
    }

    /// The recognizer changed its mind: it was not the wake word
    private func stopCapturing() {
        guard said.capturing else { return }
        said.capturing = false
        unduck()
        phone.show(.listen, "")
    }

    /// The end and cancel words may also be part of the message, so act only if nothing follows them
    private func actAfterSilence() {
        let changesBefore = changes
        after(silenceAfterCommand) {
            // After a change, also one that was undone, a later call decides
            guard self.said.capturing, !self.sending, self.changes == changesBefore else { return }

            // Look again, because new punctuation alone can change the meaning: "8080、以上" ends the message,
            // "8080 以上" means "8080 or more"
            switch meaning(of: self.said.all) {
            case .canceling:
                self.discard()
            case .stoppingReading:
                stopReadingAloud()
                self.discard()
            case .ending(let body):
                self.sendOrDrop(body)
            case .nothing, .dictating, .finished:
                break
            }
        }
    }

    /// A button on the phone. Send and discard do what the end and cancel words do, but right away
    func press(_ button: Button) {
        guard !sending else { return }
        switch button {
        case .send:
            guard said.capturing else { return }
            if let body = messageToSend(meaning(of: said.all)) {
                sendOrDrop(body)
            } else {
                discard()
            }
        case .discard:
            if said.capturing { discard() }
        case .again:
            if let text = unsent.text() { deliver(text) }
        }
    }

    private func discard() {
        phone.show(.cancel, tr("canceled"))
        reset()
    }

    private func sendOrDrop(_ body: String) {
        if body.isEmpty {
            phone.show(.listen, "")
            reset()
        } else {
            send(body)
        }
    }

    private func send(_ body: String) {
        // Listen again before sending, so the next message can already be said meanwhile
        reset()
        deliver(correct(body))
    }

    private func deliver(_ text: String) {
        sending = true
        outgoing = text
        unsent.forget()
        sender.send(text)
    }

    private func finishSending(_ message: String, _ outcome: Outcome) {
        sending = false
        if outcome == .notTyped { unsent.keep(outgoing) }
        outgoing = ""
        let isDone = outcome == .done || outcome == .switched
        // A switch sounds different, so that the user notices if it was typed as a message instead
        chime(outcome == .switched ? "Glass" : isDone ? "Pop" : "Basso")
        phone.show(isDone ? .sent : .error, message)
        actOnWhatWasSaid()  // a new message may have started meanwhile
    }

    // MARK: - Every second

    private func tick() {
        ticks += 1
        if ticks % 10 == 0 { phone.push() }
        clearOldResult()
        dropUnfinishedMessage()
        refreshRecognizer()
        if ticks % 30 == 0 {
            expected.learnSessionNames()
            phone.quitIfPhoneIsGone()
        }
    }

    private func clearOldResult() {
        if phone.isResultOld, !sending, recognizer.hasListened {
            phone.show(.listen, "")
        }
    }

    private func dropUnfinishedMessage() {
        if said.capturing, seconds(since: lastHeard) > maxDictationSilence {
            phone.show(.cancel, tr("idle_cancel"))
            reset()
        }
    }

    private func refreshRecognizer() {
        guard !said.capturing, !sending, recognizer.hasListened else { return }
        let isOld = seconds(since: recognizer.requestStarted) > maxRequestAge
        if isOld, seconds(since: lastHeard) > quietBeforeRefresh {
            reset()
        }
    }
}

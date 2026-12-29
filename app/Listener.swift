// The microphone loop: recognize, act on the meaning, report the state to the phone
import AppKit
import AVFoundation
import Speech

final class Feed {  // current recognition request, shared with the audio thread
    private let lock = NSLock()
    private var request: SFSpeechAudioBufferRecognitionRequest?
    private var held: [AVAudioPCMBuffer] = []
    func set(_ r: SFSpeechAudioBufferRecognitionRequest) { lock.lock(); request?.endAudio(); request = r; held.forEach(r.append); held = []; lock.unlock() }
    // The recognizer stopped: keep incoming audio for the next request so no words are lost in between
    func hold() { lock.lock(); request = nil; lock.unlock() }
    func clear() { lock.lock(); held = []; lock.unlock() }
    func append(_ b: AVAudioPCMBuffer) { lock.lock(); if let request { request.append(b) } else if held.count < 100 { held.append(b) }; lock.unlock() }
}

final class Listener: NSObject, NSApplicationDelegate {
    let engine = AVAudioEngine(), feed = Feed()
    let recognizer = SFSpeechRecognizer(locale: Locale(identifier: lang["locale"] as? String ?? "en-US"))
    var task: SFSpeechRecognitionTask?
    var generation = 0, started = Date(), heard = Date(), phoneSeen = Date()
    var said = Dictation(), sending = false
    var state = "start", text = "", beat = 0, picked: [String: Any]?

    func applicationDidFinishLaunching(_ n: Notification) {
        show("start", tr("perm_check"))
        learnSessions()
        learnWords()
        SFSpeechRecognizer.requestAuthorization { s in
            AVCaptureDevice.requestAccess(for: .audio) { mic in
                DispatchQueue.main.async {
                    guard s == .authorized, mic else { return self.fail(tr("perm_need")) }
                    self.begin()
                }
            }
        }
        // Stop listening when the screen locks
        DistributedNotificationCenter.default().addObserver(forName: Notification.Name("com.apple.screenIsLocked"), object: nil, queue: .main) { _ in unduck(); exit(0) }
        Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { _ in self.tick() }
        NotificationCenter.default.addObserver(forName: .AVAudioEngineConfigurationChange, object: engine, queue: .main) { _ in note("audio device changed, capturing=\(self.said.capturing)"); self.begin() }
    }

    func begin(tries: Int = 5) {
        guard let recognizer, recognizer.supportsOnDeviceRecognition else { return fail(tr("no_ondevice")) }
        engine.stop()
        let input = engine.inputNode
        input.removeTap(onBus: 0)
        let format = input.outputFormat(forBus: 0)
        guard format.sampleRate > 0 else { return again(tries, tr("no_mic")) }
        feed.clear()  // held audio may have the old format
        input.installTap(onBus: 0, bufferSize: 2048, format: format) { [feed] b, _ in feed.append(b) }
        do { try engine.start() } catch { return again(tries, tr("mic_fail")) }
        if said.capturing { said.commit(); listen() } else { reset(); show("listen", "") }  // keep what was already said
    }

    // The microphone can be gone for a moment while audio devices switch
    func again(_ tries: Int, _ problem: String) {
        guard tries > 0 else { return fail(problem) }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { self.begin(tries: tries - 1) }
    }

    func reset() { unduck(); said = Dictation(); listen() }

    func listen() {
        generation += 1
        let mine = generation
        task?.cancel()
        let r = SFSpeechAudioBufferRecognitionRequest()
        r.shouldReportPartialResults = true
        r.requiresOnDeviceRecognition = true
        r.taskHint = .dictation
        // Apple advises keeping this list to about 100 phrases
        r.contextualStrings = Array((wakeWords + lastWords + finishWords + cancelWords + sessionNames + vocabulary + corrections.map { $0.value } + learned).prefix(100))
        feed.set(r)
        started = Date()
        task = recognizer?.recognitionTask(with: r) { result, error in
            DispatchQueue.main.async {
                guard mine == self.generation else { return }
                if let result { self.heardText(result.bestTranscription.formattedString, ended: result.isFinal || result.speechRecognitionMetadata != nil) }
                guard mine == self.generation else { return }
                if error != nil || result?.isFinal == true {
                    if let e = error as NSError? { note("recognizer restarted: \(e.domain) \(e.code), capturing=\(self.said.capturing)") }
                    self.said.commit()
                    self.feed.hold()
                    self.generation += 1
                    let next = self.generation
                    DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { if next == self.generation { self.listen() } }
                }
            }
        }
    }

    func heardText(_ t: String, ended: Bool) {
        if !t.isEmpty { said.hear(t); heard = Date() }
        judge()
        if ended { said.end() }
    }

    func judge() {
        guard !sending else { return }
        let all = said.all, meaning = meaning(of: all)
        if meaning == .nothing { return }
        if !said.capturing { startCapturing() }
        switch meaning {
        case .nothing: break
        case .canceled: show("cancel", tr("canceled")); reset()
        case .dictating(let body): show("capture", body)
        case .ending(let body): show("capture", body); waitThenSend(body, after: all)
        case .finished(let body): sendOrDrop(body)
        }
    }

    func startCapturing() {
        said.capturing = true
        chime("Tink")
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.25) { if self.said.capturing { duck() } }
    }

    // Send only if nothing follows the end word for 0.8 seconds
    func waitThenSend(_ body: String, after whole: String) {
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.8) {
            if self.said.capturing, !self.sending, same(self.said.all, whole) { self.sendOrDrop(body) }
        }
    }

    func sendOrDrop(_ body: String) {
        if body.isEmpty { show("listen", ""); reset() } else { send(body) }
    }

    func send(_ spoken: String) {
        let body = correct(spoken)
        sending = true
        reset()
        let raw = (try? String(contentsOf: script(".claude-voice-target"), encoding: .utf8)) ?? ""
        let pid = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        guard Int(pid) != nil else { return sent(tr("pick_session"), ok: false) }
        guard body.count <= 1000 else { return sent(tr("too_long"), ok: false) }
        if let name = switchName(body) { return change(to: name, from: Int(pid)) }
        show("sending", body)
        // Type straight into the target session without changing the visible tab
        let file = script(".claude-voice-text")
        guard FileManager.default.createFile(atPath: file.path, contents: Data(body.utf8), attributes: [.posixPermissions: 0o600]) else { return sent(tr("save_fail"), ok: false) }
        api("/run/claude-send", ["value": pid]) { code, _ in
            guard code == 200 else {
                try? FileManager.default.removeItem(at: file)
                return self.sent(tr("send_fail") + " (\(code))", ok: false)
            }
            self.confirm(file, body, tries: 25)
        }
    }

    // PhoneBox returns 200 even if the script fails. The script deletes the file only on success, so check that
    func confirm(_ file: URL, _ body: String, tries: Int) {
        if !FileManager.default.fileExists(atPath: file.path) { return sent(body, ok: true) }
        if tries == 0 {
            try? FileManager.default.removeItem(at: file)
            return sent(tr("send_fail"), ok: false)
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { self.confirm(file, body, tries: tries - 1) }
    }

    func change(to name: String, from pid: Int?) {
        show("sending", tr("searching", name))
        api("/work", method: "GET") { _, data in
            let list = sessions(data)
            guard let s = pick(name, from: list, current: pid) else {
                return self.sent(tr("not_found", name, list.map { $0.title }.joined(separator: ", ")), ok: false)
            }
            api("/run/claude-front", ["value": String(s.pid)]) { code, _ in  // this also stores the pid as the new target
                guard code == 200 else { return self.sent(tr("open_fail"), ok: false) }
                self.picked = ["id": s.id, "at": Int(Date().timeIntervalSince1970)]
                self.sent(tr("switched", s.title), ok: true)
            }
        }
    }

    func sent(_ t: String, ok: Bool) {
        sending = false
        chime(ok ? "Pop" : "Basso")
        show(ok ? "sent" : "error", t)
        judge()  // a new message may have started while the last one was being sent
    }

    func fail(_ t: String) {
        show("error", t)
        DispatchQueue.main.asyncAfter(deadline: .now() + 3) { exit(1) }
    }

    func show(_ s: String, _ t: String) {
        if s == state, t == text { return }
        state = s; text = t; push()
    }

    var learning = true
    func push() {
        beat += 1
        let now = loadJSON(wordsFile), on = now["learn"] as? Bool ?? true
        if !now.isEmpty, !said.capturing, !sending, !sameWords(now, words) { return restart() }
        if on != learning { learning = on; learnWords() }  // switched on the phone or in the file
        api("/push/claude-voice", ["ttl": "25"], json: ["state": state, "text": text, "n": beat, "pick": picked ?? NSNull(), "learn": on])
    }

    // The user changed the words, on the phone or in the file. They are read once, at start
    func sameWords(_ a: [String: Any], _ b: [String: Any]) -> Bool {
        var a = a, b = b
        a["learn"] = nil; b["learn"] = nil
        return NSDictionary(dictionary: a).isEqual(to: b)
    }
    func restart() {
        note("words changed, restarting")
        unduck()
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/bin/sh")
        p.arguments = ["-c", "sleep 1; exec /usr/bin/open -g \"$0\"", Bundle.main.bundlePath]
        try? p.run()
        exit(0)
    }

    // Unusual words found in recent sessions. The script decides what is safe to learn
    var learned: [String] = []
    func learnWords() {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
        p.arguments = [script("claude-learn.py").path]
        p.qualityOfService = .background
        p.terminationHandler = { _ in
            let found = loadJSON(script("claude-voice-learned.json"))["words"] as? [String] ?? []
            DispatchQueue.main.async { self.learned = found }
        }
        try? p.run()
    }

    // Names of open sessions are worth expecting too
    var sessionNames: [String] = []
    func learnSessions() {
        api("/work", method: "GET") { _, data in self.sessionNames = Array(Set(sessions(data).flatMap { [$0.project, $0.title] }.filter { !$0.isEmpty && $0.count <= 40 })).sorted() }
    }

    var ticks = 0
    func tick() {
        ticks += 1
        if ticks % 10 == 0 { push() }
        if ["sent", "error", "cancel"].contains(state), !sending, ticks % 5 == 0, task != nil { show("listen", "") }
        if said.capturing, Date().timeIntervalSince(heard) > 60 { show("cancel", tr("idle_cancel")); reset() }
        if !said.capturing, !sending, Date().timeIntervalSince(started) > 50, Date().timeIntervalSince(heard) > 2, task != nil { reset() }
        if ticks % 30 == 0 {
            learnSessions()
            api("/phones", method: "GET") { code, data in
                let list = (try? JSONSerialization.jsonObject(with: data)) as? [[String: Any]] ?? []
                if let last = list.compactMap({ $0["lastSeen"] as? Double }).max() { self.phoneSeen = max(self.phoneSeen, Date(timeIntervalSince1970: last / 1000)) }
                if Date().timeIntervalSince(self.phoneSeen) > 300 { unduck(); exit(0) }  // stop if the phone has been gone for 5 minutes
            }
        }
    }
}

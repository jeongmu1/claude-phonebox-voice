// Listens to the Mac microphone while the PhoneBox voice button is on.
// Sends what is said between the wake word and the end word to the chosen Claude session. Words and text come from the language file.
// Recognition runs on this Mac only. Speech before the wake word is never stored or sent.
import AppKit
import AVFoundation
import Speech

let base = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Application Support/PhoneBox")
// For tests: --parse <language file> <words file> <speech>
// Speech is split by "|" into recognizer results. A result ending in "#" is the last one before a pause
let parsing = CommandLine.arguments.count == 5 && CommandLine.arguments[1] == "--parse"
func loadJSON(_ url: URL) -> [String: Any] { ((try? JSONSerialization.jsonObject(with: Data(contentsOf: url))) as? [String: Any]) ?? [:] }
let lang = loadJSON(parsing ? URL(fileURLWithPath: CommandLine.arguments[2]) : base.appendingPathComponent("scripts/claude-lang.json"))
let words = loadJSON(parsing ? URL(fileURLWithPath: CommandLine.arguments[3]) : base.appendingPathComponent("scripts/claude-voice-words.json"))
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
// The recognizer may insert spaces, so allow them between letters. Latin words must not match inside longer words
func pattern(_ l: [String]) -> String {
    func latin(_ c: Character?) -> Bool { c.map { $0.isASCII && ($0.isLetter || $0.isNumber) } ?? false }
    return "(?:" + l.map { w in
        let c = w.filter { !$0.isWhitespace }
        return (latin(c.first) ? "(?<![A-Za-z0-9])" : "") + c.map { NSRegularExpression.escapedPattern(for: String($0)) }.joined(separator: "\\s*") + (latin(c.last) ? "(?![A-Za-z0-9])" : "")
    }.joined(separator: "|") + ")"
}
let marks = CharacterSet(charactersIn: " ,.!?。、！？\n")
let wakeWords = list("wake"), lastWords = list("send_after_pause")
let finishWords = list("send_now"), cancelWords = list("cancel")
let wake = pattern(wakeWords) + (lang["wake_suffix"] as? String ?? ""), finish = pattern(finishWords), cancel = pattern(cancelWords)
// Japanese has no spaces between words, so the end word may follow directly
let last = (lang["lang"] as? String == "ja" ? "" : "(?:^|[\\s.,!?])") + pattern(lastWords) + "[\\s.,!?。、！？]*$"

// Words the recognizer should expect, and fixes for words it keeps getting wrong
let vocabulary = list("vocabulary")
let corrections = ((words["corrections"] ?? (lang["words"] as? [String: Any])?["corrections"]) as? [String: String] ?? [:])
    .filter { $0.key.contains { !$0.isWhitespace } }.sorted { ($0.key.count, $0.key) > ($1.key.count, $1.key) }
func correct(_ s: String) -> String {
    corrections.reduce(s) { $0.replacingOccurrences(of: pattern([$1.key]), with: NSRegularExpression.escapedTemplate(for: $1.value), options: [.regularExpression, .caseInsensitive]) }
}

func api(_ path: String, _ query: [String: String] = [:], method: String = "POST", json: [String: Any]? = nil, done: ((Int, Data) -> Void)? = nil) {
    let port = (try? String(contentsOf: base.appendingPathComponent("running-port"), encoding: .utf8))?.trimmingCharacters(in: .whitespacesAndNewlines) ?? "8765"
    var c = URLComponents(string: "http://127.0.0.1:\(port)/api\(path)")!
    if !query.isEmpty { c.queryItems = query.map { URLQueryItem(name: $0.key, value: $0.value) } }
    c.percentEncodedQuery = c.percentEncodedQuery?.replacingOccurrences(of: "+", with: "%2B")
    var r = URLRequest(url: c.url!, timeoutInterval: 30)
    r.httpMethod = method
    if let json { r.httpBody = try? JSONSerialization.data(withJSONObject: json); r.setValue("application/json", forHTTPHeaderField: "Content-Type") }
    URLSession.shared.dataTask(with: r) { data, res, _ in
        DispatchQueue.main.async { done?((res as? HTTPURLResponse)?.statusCode ?? 0, data ?? Data()) }
    }.resume()
}

func chime(_ name: String) { if isOn("chime") { NSSound(named: name)?.play() } }

// ---- Lower the output volume while taking dictation. The original value is kept in a file so it survives a crash
let volumeFile = base.appendingPathComponent("scripts/.claude-volume")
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

// ---- Switch sessions by voice
struct Session { let id: String, pid: Int, title: String, project: String }
func sessions(_ data: Data) -> [Session] {
    let all = ((try? JSONSerialization.jsonObject(with: data)) as? [String: Any])?["sessions"] as? [[String: Any]] ?? []
    return all.compactMap {
        guard $0["tool"] as? String == "claude", let id = $0["id"] as? String, let pid = $0["pid"] as? Int else { return nil }
        return Session(id: id, pid: pid, title: ($0["title"] ?? $0["name"]) as? String ?? "", project: $0["project"] as? String ?? "")
    }
}
/// Returns "backend" for "switch to the backend session", or nil if it is not a switch command
func switchName(_ body: String) -> String? {
    let said = body.trimmingCharacters(in: marks)
    guard said.count <= lang["switch_max"] as? Int ?? 30, let p = lang["switch"] as? String,
          let m = (try? NSRegularExpression(pattern: p, options: .caseInsensitive))?.firstMatch(in: said, range: NSRange(said.startIndex..., in: said)),
          let r = Range(m.range(at: 1), in: said) else { return nil }
    let name = said[r].trimmingCharacters(in: marks)
    return name.isEmpty ? nil : name
}
func plain(_ s: String) -> [Character] { Array(s.lowercased().filter { $0.isLetter || $0.isNumber }) }
func pick(_ name: String, from list: [Session], current: Int?) -> Session? {
    if (lang["next"] as? [String] ?? []).contains(name.lowercased()) {
        guard list.count > 1 else { return nil }
        return list[((list.firstIndex { $0.pid == current } ?? -1) + 1) % list.count]
    }
    let q = plain(name)
    func pairs(_ c: [Character]) -> Set<String> { c.count < 2 ? Set(c.map { String($0) }) : Set((0..<c.count - 1).map { String(c[$0...$0 + 1]) }) }
    let want = pairs(q)
    guard !want.isEmpty else { return nil }
    let scored = list.map { s -> (Session, Double) in
        let have = q.count < 2 ? Set(plain(s.title + s.project).map { String($0) }) : pairs(plain(s.title)).union(pairs(plain(s.project)))
        return (s, Double(want.intersection(have).count) / Double(want.count))
    }.sorted { $0.1 > $1.1 }
    guard let best = scored.first, best.1 >= 0.5, scored.count < 2 || scored[1].1 < best.1 else { return nil }
    return best.0
}

func find(_ p: String, in s: String) -> Range<String.Index>? { s.range(of: p, options: [.regularExpression, .caseInsensitive]) }

// Joins the recognizer's partial results into one text
struct Dictation {
    var committed = "", current = "", capturing = false
    private var finished = "", finishedAt = Date.distantPast
    var all: String { committed + current }

    // After a pause the recognizer drops earlier text and starts over, so keep finished parts separately
    mutating func commit() {
        if capturing || find(wake, in: current) != nil { committed += current + " " } else { committed = "" }
        current = ""
    }
    mutating func hear(_ result: String, at now: Date = Date()) {
        var t = result
        // The recognizer can repeat a part right after finishing it. That part is already in committed
        if !finished.isEmpty, now.timeIntervalSince(finishedAt) < 1.5, t.hasPrefix(finished) { t = String(t.dropFirst(finished.count)).trimmingCharacters(in: marks) }
        guard !t.isEmpty else { return }
        // Same beginning means the recognizer rewrote the text, for example spoken numbers into digits, not a new start
        if t.count * 2 < current.count, !current.hasPrefix(t), t.prefix(2) != current.prefix(2) { commit() }
        current = t
    }
    mutating func end(at now: Date = Date()) {
        if !current.isEmpty { finished = current; finishedAt = now }
        commit()
    }
}
// Punctuation and spacing may still change after the end word, so compare only letters and digits
func same(_ a: String, _ b: String) -> Bool { plain(a) == plain(b) }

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

// Records when and why listening was interrupted, never what was said
let logFile = base.appendingPathComponent("scripts/.claude-voice-log")
func note(_ event: String) {
    let old = (try? String(contentsOf: logFile, encoding: .utf8))?.split(separator: "\n").suffix(199).joined(separator: "\n") ?? ""
    try? (old + "\n" + ISO8601DateFormatter().string(from: Date()) + " " + event + "\n").write(to: logFile, atomically: true, encoding: .utf8)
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
        let all = said.all
        guard let w = find(wake, in: all) else { return }
        if !said.capturing { said.capturing = true; chime("Tink"); DispatchQueue.main.asyncAfter(deadline: .now() + 0.25) { if self.said.capturing { duck() } } }
        var body = String(all[w.upperBound...])
        if find(cancel, in: body) != nil { show("cancel", tr("canceled")); return reset() }
        let end = find(finish, in: body)
        if let end { body = String(body[..<end.lowerBound]) }
        body = body.trimmingCharacters(in: marks)
        if end == nil {
            show("capture", body)
            if let l = find(last, in: body) { waitThenSend(String(body[..<l.lowerBound]), after: all) }
            return
        }
        if body.isEmpty { show("listen", ""); return reset() }
        send(body)
    }

    // Send only if nothing follows the end word for 0.8 seconds
    func waitThenSend(_ body: String, after whole: String) {
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.8) {
            guard self.said.capturing, !self.sending, same(self.said.all, whole) else { return }
            let text = body.trimmingCharacters(in: marks)
            if text.isEmpty { self.show("listen", ""); self.reset() } else { self.send(text) }
        }
    }

    func send(_ spoken: String) {
        let body = correct(spoken)
        sending = true
        reset()
        let raw = (try? String(contentsOf: base.appendingPathComponent("scripts/.claude-voice-target"), encoding: .utf8)) ?? ""
        let pid = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        guard Int(pid) != nil else { return sent(tr("pick_session"), ok: false) }
        guard body.count <= 1000 else { return sent(tr("too_long"), ok: false) }
        if let name = switchName(body) { return change(to: name, from: Int(pid)) }
        show("sending", body)
        // Type straight into the target session without changing the visible tab
        let file = base.appendingPathComponent("scripts/.claude-voice-text")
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
        let on = loadJSON(base.appendingPathComponent("scripts/claude-voice-words.json"))["learn"] as? Bool ?? true
        if on != learning { learning = on; learnWords() }  // switched on the phone or in the file
        api("/push/claude-voice", ["ttl": "25"], json: ["state": state, "text": text, "n": beat, "pick": picked ?? NSNull(), "learn": on])
    }

    // Unusual words found in recent sessions. The script decides what is safe to learn
    var learned: [String] = []
    func learnWords() {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
        p.arguments = [base.appendingPathComponent("scripts/claude-learn.py").path]
        p.qualityOfService = .background
        p.terminationHandler = { _ in
            let found = loadJSON(base.appendingPathComponent("scripts/claude-voice-learned.json"))["words"] as? [String] ?? []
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

if parsing {
    var heard = Dictation()
    for part in CommandLine.arguments[4].split(separator: "|") {
        heard.hear(part.hasSuffix("#") ? String(part.dropLast()) : String(part))
        if find(wake, in: heard.all) != nil { heard.capturing = true }
        if part.hasSuffix("#") { heard.end() }
    }
    let said = heard.all
    guard let w = find(wake, in: said) else { print("none"); exit(0) }
    let rest = String(said[w.upperBound...])
    if find(cancel, in: rest) != nil { print("cancel"); exit(0) }
    let now = find(finish, in: rest), body = rest.trimmingCharacters(in: marks)
    guard let end = now ?? find(last, in: body) else { print("capture|" + body); exit(0) }
    let text = String((now != nil ? rest : body)[..<end.lowerBound]).trimmingCharacters(in: marks)
    print(switchName(correct(text)).map { "switch|" + $0 } ?? "send|" + correct(text)); exit(0)
}
unduck()  // restore the volume if the last run ended abnormally
signal(SIGTERM, SIG_IGN)
let term = DispatchSource.makeSignalSource(signal: SIGTERM, queue: .main)
term.setEventHandler { unduck(); exit(0) }
term.resume()
let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let listener = Listener()
app.delegate = listener
app.run()

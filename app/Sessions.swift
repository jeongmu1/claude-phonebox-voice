// Claude sessions known to PhoneBox, and finding one by a spoken name
import Foundation

struct Session { let id: String, pid: Int, title: String, project: String }
func sessions(_ data: Data) -> [Session] {
    let all = ((try? JSONSerialization.jsonObject(with: data)) as? [String: Any])?["sessions"] as? [[String: Any]] ?? []
    return all.compactMap {
        guard $0["tool"] as? String == "claude", let id = $0["id"] as? String, let pid = $0["pid"] as? Int else { return nil }
        return Session(id: id, pid: pid, title: ($0["title"] ?? $0["name"]) as? String ?? "", project: $0["project"] as? String ?? "")
    }
}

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

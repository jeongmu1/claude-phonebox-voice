// Calls to PhoneBox on this Mac
import Foundation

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

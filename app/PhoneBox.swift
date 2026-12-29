// Calls to PhoneBox on this Mac

import Foundation

/// Calls PhoneBox's local API. `done` gets the status code (0 if there was no answer) and the data,
/// on the main thread
func api(
    _ path: String,
    _ query: [String: String] = [:],
    method: String = "POST",
    json: [String: Any]? = nil,
    done: ((Int, Data) -> Void)? = nil
) {
    var request = URLRequest(url: address(path, query), timeoutInterval: 30)
    request.httpMethod = method
    if let json {
        request.httpBody = try? JSONSerialization.data(withJSONObject: json)
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
    }
    let task = URLSession.shared.dataTask(with: request) { data, response, _ in
        let code = (response as? HTTPURLResponse)?.statusCode ?? 0
        DispatchQueue.main.async { done?(code, data ?? Data()) }
    }
    task.resume()
}

/// PhoneBox writes the port it uses to a file. 8765 is its default
private func address(_ path: String, _ query: [String: String]) -> URL {
    let portFile = base.appendingPathComponent("running-port")
    let saved = try? String(contentsOf: portFile, encoding: .utf8)
    let port = saved?.trimmingCharacters(in: .whitespacesAndNewlines) ?? "8765"

    var parts = URLComponents(string: "http://127.0.0.1:\(port)/api\(path)")!
    if !query.isEmpty {
        parts.queryItems = query.map { URLQueryItem(name: $0.key, value: $0.value) }
    }
    // URLComponents leaves "+" as it is, and servers read that as a space
    parts.percentEncodedQuery = parts.percentEncodedQuery?.replacingOccurrences(of: "+", with: "%2B")
    return parts.url!
}

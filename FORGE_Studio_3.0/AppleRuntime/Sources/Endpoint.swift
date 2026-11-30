import Foundation

// Only the exact FORGE start document is trusted with the bridge. No URL chosen by JS.
struct Endpoint {
    let url: URL
    let server: Bool
    var scope: String { server ? "server:" + url.absoluteString : "bundled:local" }
    static func connected(_ input: String) throws -> Endpoint {
        guard var c = URLComponents(string: input.trimmingCharacters(in: .whitespacesAndNewlines)),
              let scheme = c.scheme?.lowercased(), let host = c.host?.lowercased(), !host.isEmpty,
              c.user == nil, c.password == nil, c.fragment == nil,
              c.path.isEmpty || c.path == "/", c.query == nil || c.query == "mode=sqlite",
              scheme == "https" || (scheme == "http" && ["localhost","127.0.0.1"].contains(host)),
              c.port.map({ (1...65535).contains($0) }) ?? true else {
            throw StoreError("HTTPS-Serveradresse erforderlich; HTTP nur localhost/127.0.0.1. Keine Zugangsdaten in der URL.")
        }
        c.scheme = scheme; c.host = host; c.path = "/"; c.query = "mode=sqlite"
        if c.port == (scheme == "https" ? 443 : 80) { c.port = nil }
        guard let u = c.url else { throw StoreError("Ungültige Serveradresse") }
        return Endpoint(url: u, server: true)
    }
    func permits(_ other: URL?) -> Bool {
        guard let other else { return false }
        if !server { return other.isFileURL && other.standardizedFileURL.path == url.standardizedFileURL.path && other.query == nil }
        guard var c = URLComponents(url: other, resolvingAgainstBaseURL: false) else { return false }
        c.fragment = nil
        return c.url == url && c.user == nil && c.password == nil
    }
}

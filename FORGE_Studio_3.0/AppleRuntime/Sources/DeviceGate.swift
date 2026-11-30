import Foundation
import LocalAuthentication
import Security

// App UI gate, NOT a workspace encryption key. The Keychain item is device-only and user-presence protected.
struct DeviceGate {
    static let service = "local.forge.studio.native.gate.v1"
    static let account = "device-presence"
    static var query: [String: Any] {
        var q: [String: Any] = [kSecClass as String:kSecClassGenericPassword, kSecAttrService as String:service, kSecAttrAccount as String:account]
        #if os(macOS)
        q[kSecUseDataProtectionKeychain as String] = true
        #endif
        return q
    }
    static var enabled: Bool { UserDefaults.standard.bool(forKey: "forge.gate.enabled") }
    static func enable() throws {
        let ctx = LAContext(); var error: NSError?
        guard ctx.canEvaluatePolicy(.deviceOwnerAuthentication, error: &error) else { throw StoreError("Gerätecode oder biometrische Anmeldung nicht verfügbar") }
        // Never silently replace a pre-existing Keychain item.
        var cfError: Unmanaged<CFError>?
        guard let access = SecAccessControlCreateWithFlags(nil, kSecAttrAccessibleWhenUnlockedThisDeviceOnly, .userPresence, &cfError) else { throw StoreError("Keychain-Zugriffsschutz nicht verfügbar") }
        var bytes = Data(count: 32)
        let randomStatus = bytes.withUnsafeMutableBytes { SecRandomCopyBytes(kSecRandomDefault, $0.count, $0.baseAddress!) }
        guard randomStatus == errSecSuccess else { throw StoreError("Zufallsquelle nicht verfügbar") }
        var item = query; item[kSecAttrAccessControl as String] = access; item[kSecValueData as String] = bytes
        let status = SecItemAdd(item as CFDictionary, nil)
        if status == errSecDuplicateItem { try authenticate() }
        else if status != errSecSuccess { throw StoreError("Keychain-Aktivierung fehlgeschlagen (\(status)); keine neue Sperre aktiviert.") }
        UserDefaults.standard.set(true, forKey: "forge.gate.enabled")
    }
    static func authenticate() throws {
        let ctx = LAContext(); ctx.localizedReason = "FORGE-Arbeitsbereich entsperren"
        var q = query; q[kSecUseAuthenticationContext as String] = ctx; q[kSecReturnData as String] = true; q[kSecMatchLimit as String] = kSecMatchLimitOne
        var result: CFTypeRef?; let status = SecItemCopyMatching(q as CFDictionary, &result)
        guard status == errSecSuccess, let data = result as? Data, data.count == 32 else { throw StoreError("Geräteanmeldung abgebrochen oder Keychain nicht verfügbar (\(status))") }
    }
    static func disable() throws {
        try authenticate(); let status = SecItemDelete(query as CFDictionary)
        guard status == errSecSuccess else { throw StoreError("Keychain konnte nicht bereinigt werden") }
        UserDefaults.standard.set(false, forKey: "forge.gate.enabled")
    }
}

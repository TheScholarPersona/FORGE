import Foundation
import SQLite3
import CoreFoundation
#if canImport(CryptoKit)
import CryptoKit
#endif

struct StoreError: LocalizedError {
    let message: String
    init(_ message: String) { self.message = message }
    var errorDescription: String? { message }
}

// One connection, called serially. Rows contain the exact FORGE primary-store wire format.
final class NativeStore {
    static let rowLimit = 32 * 1024 * 1024
    static let chunkSize = 1024 * 1024
    #if canImport(CryptoKit)
    static let logicalRowLimit = 96 * 1024 * 1024
    #else
    // Portable legacy-store tests remain supported without Apple CryptoKit.
    static let logicalRowLimit = rowLimit
    #endif
    static let batchLimit = 256 * 1024 * 1024
    // Invalid UTF-8 makes old binaries fail closed rather than treating a
    // chunked workspace as a missing/empty row and creating replacement data.
    private static let chunkMarker = Data([0xff, 0x46, 0x47, 0x43, 0x01])
    struct Row: Equatable {
        let key: String
        let rev: Int64
        let raw: String?
        static func == (a: Row, b: Row) -> Bool {
            a.key == b.key && a.rev == b.rev && a.raw.map { Data($0.utf8) } == b.raw.map { Data($0.utf8) }
        }
        var wire: [String: Any] { ["key": key, "rev": rev, "raw": raw.map { $0 as Any } ?? NSNull()] }
        init(key: String, rev: Int64, raw: String?) { self.key = key; self.rev = rev; self.raw = raw }
        init(_ value: Any, key: String) throws {
            guard let d = value as? [String: Any], Set(d.keys) == ["key", "rev", "raw"], d["key"] as? String == key,
                  let n = d["rev"] as? NSNumber, CFGetTypeID(n) != CFBooleanGetTypeID(), n.doubleValue.isFinite,
                  n.doubleValue >= 0, n.doubleValue <= 9_007_199_254_740_991, n.doubleValue.rounded() == n.doubleValue else { throw StoreError("Ungültige Speicherzeile") }
            guard d["raw"] is NSNull || d["raw"] is String else { throw StoreError("Ungültige Rohdaten") }
            let raw = d["raw"] as? String
            guard (raw?.utf8.count ?? 0) <= NativeStore.logicalRowLimit else { throw StoreError("Native Arbeitskopie überschreitet das logische Speicherlimit") }
            self.init(key: key, rev: n.int64Value, raw: raw)
        }
    }
    struct Change { let key: String; let expected: Row?; let next: Row? }
    private var db: OpaquePointer?
    private let scope: String
    private let allowed: Set<String>
    init(url: URL, scope: String, server: Bool) throws {
        self.scope = scope
        let root = server ? "forge.shared.offline.v4" : "forge.studio.v1"
        allowed = Set([root, "forge.vault.meta:" + root, "forge.vault.audit:" + root, "forge.vault.archive:" + root] + (server ? [] : ["forge.studio.sqlite.v2"]))
        guard sqlite3_open_v2(url.path, &db, SQLITE_OPEN_READWRITE | SQLITE_OPEN_CREATE | SQLITE_OPEN_FULLMUTEX, nil) == SQLITE_OK else {
            if let db { sqlite3_close(db) }; db = nil; throw StoreError("Native SQLite konnte nicht geöffnet werden")
        }
        do {
            sqlite3_busy_timeout(db, 5000)
            // No WAL sidecar persistence; FULL sync and atomic compare-and-swap.
            try exec("PRAGMA journal_mode=DELETE; PRAGMA synchronous=FULL; PRAGMA secure_delete=ON; PRAGMA foreign_keys=ON;")
            try exec("CREATE TABLE IF NOT EXISTS primary_rows(scope TEXT NOT NULL, key TEXT NOT NULL, rev INTEGER NOT NULL CHECK(rev>=0), raw BLOB, PRIMARY KEY(scope,key)) WITHOUT ROWID;")
            // Additive migration: existing inline rows are not rewritten. Heads,
            // chunks and publication always commit in the same SQLite transaction.
            try exec("BEGIN IMMEDIATE;")
            do {
                try exec("CREATE TABLE IF NOT EXISTS primary_chunk_heads(scope TEXT NOT NULL, key TEXT NOT NULL, generation TEXT NOT NULL, bytes INTEGER NOT NULL, parts INTEGER NOT NULL, digest TEXT NOT NULL, PRIMARY KEY(scope,key), FOREIGN KEY(scope,key) REFERENCES primary_rows(scope,key) ON DELETE CASCADE) WITHOUT ROWID;")
                try exec("CREATE TABLE IF NOT EXISTS primary_chunk_parts(scope TEXT NOT NULL, key TEXT NOT NULL, generation TEXT NOT NULL, part INTEGER NOT NULL CHECK(part>=0), payload BLOB NOT NULL CHECK(length(payload)>0 AND length(payload)<=1048576), PRIMARY KEY(scope,key,generation,part), FOREIGN KEY(scope,key) REFERENCES primary_rows(scope,key) ON DELETE CASCADE) WITHOUT ROWID;")
                try exec("COMMIT;")
            } catch { try? exec("ROLLBACK;"); throw error }
        } catch { sqlite3_close(db); db = nil; throw error }
    }
    deinit { if let db { sqlite3_close(db) } }
    func checkKey(_ key: String) throws { guard allowed.contains(key) else { throw StoreError("Speicherschlüssel nicht freigegeben") } }
    private func exec(_ sql: String) throws { guard sqlite3_exec(db, sql, nil, nil, nil) == SQLITE_OK else { throw StoreError("SQLite-Transaktion fehlgeschlagen") } }
    private func statement<T>(_ sql: String, _ action: (OpaquePointer) throws -> T) throws -> T {
        var st: OpaquePointer?; guard sqlite3_prepare_v2(db, sql, -1, &st, nil) == SQLITE_OK, let st else { throw StoreError("SQLite-Anweisung fehlgeschlagen") }
        defer { sqlite3_finalize(st) }; return try action(st)
    }
    private func bind(_ st: OpaquePointer, _ index: Int32, _ value: String) throws {
        let rc = value.withCString { sqlite3_bind_text(st, index, $0, -1, unsafeBitCast(-1, to: sqlite3_destructor_type.self)) }
        guard rc == SQLITE_OK else { throw StoreError("SQLite-Bindung fehlgeschlagen") }
    }
    private func digest(_ data: Data) throws -> String {
        #if canImport(CryptoKit)
        return SHA256.hash(data:data).map { String(format:"%02x",$0) }.joined()
        #else
        throw StoreError("Dieser Chunk-Speicher benötigt CryptoKit")
        #endif
    }
    func get(_ key: String) throws -> Row? {
        // Direct get(), getMany() and CAS all read a consistent snapshot.
        let ownTransaction = sqlite3_get_autocommit(db) != 0
        if ownTransaction { try exec("BEGIN;") }
        do {
            let row=try readRow(key)
            if ownTransaction { try exec("COMMIT;") }
            return row
        } catch { if ownTransaction { try? exec("ROLLBACK;") }; throw error }
    }
    private func readRow(_ key: String) throws -> Row? {
        try checkKey(key)
        return try statement("SELECT r.rev,r.raw,h.generation,h.bytes,h.parts,h.digest FROM primary_rows r LEFT JOIN primary_chunk_heads h ON h.scope=r.scope AND h.key=r.key WHERE r.scope=? AND r.key=?") { st in
            try bind(st, 1, scope); try bind(st, 2, key)
            let rc = sqlite3_step(st); if rc == SQLITE_DONE { return nil }; guard rc == SQLITE_ROW else { throw StoreError("SQLite-Lesefehler") }
            let rev = sqlite3_column_int64(st, 0); var raw: String?
            if sqlite3_column_type(st, 1) != SQLITE_NULL {
                let count = Int(sqlite3_column_bytes(st, 1)); guard count <= Self.rowLimit else { throw StoreError("SQLite-Zeile zu groß") }
                var data = count == 0 ? Data() : Data(bytes: sqlite3_column_blob(st, 1), count: count)
                if data == Self.chunkMarker {
                    guard sqlite3_column_type(st,2) != SQLITE_NULL,
                          let genPtr=sqlite3_column_text(st,2),let hashPtr=sqlite3_column_text(st,5) else { throw StoreError("Chunk-Metadaten fehlen") }
                    let generation=String(cString:genPtr),hash=String(cString:hashPtr)
                    let size=Int(sqlite3_column_int64(st,3)),parts=Int(sqlite3_column_int64(st,4))
                    guard generation.utf8.count==36,hash.utf8.count==64,size>Self.rowLimit,size<=Self.logicalRowLimit,
                          parts==(size+Self.chunkSize-1)/Self.chunkSize else { throw StoreError("Ungültiger Chunk-Kopf") }
                    data=Data();data.reserveCapacity(size)
                    try statement("SELECT part,payload FROM primary_chunk_parts WHERE scope=? AND key=? AND generation=? ORDER BY part") { chunks in
                        try bind(chunks,1,scope);try bind(chunks,2,key);try bind(chunks,3,generation)
                        var index=0
                        while true {
                            let rc=sqlite3_step(chunks);if rc==SQLITE_DONE { break }
                            guard rc==SQLITE_ROW,index<parts,sqlite3_column_int64(chunks,0)==Int64(index) else { throw StoreError("Chunk-Reihenfolge beschädigt") }
                            let count=Int(sqlite3_column_bytes(chunks,1)),wanted=min(Self.chunkSize,size-index*Self.chunkSize)
                            guard count==wanted,let bytes=sqlite3_column_blob(chunks,1) else { throw StoreError("Chunk fehlt oder ist beschädigt") }
                            data.append(bytes.assumingMemoryBound(to:UInt8.self),count:count);index+=1
                        }
                        guard index==parts else { throw StoreError("Unvollständiger Chunk-Speicherstand") }
                    }
                    guard try digest(data)==hash else { throw StoreError("Chunk-Prüfsumme stimmt nicht") }
                } else if sqlite3_column_type(st,2) != SQLITE_NULL { throw StoreError("Inkonsistenter Chunk-Kopf") }
                guard let text = String(data: data, encoding: .utf8) else { throw StoreError("Beschädigte SQLite-Zeile") }; raw = text
            } else if sqlite3_column_type(st,2) != SQLITE_NULL { throw StoreError("Chunk-Kopf ohne Datenmarkierung") }
            return Row(key: key, rev: rev, raw: raw)
        }
    }
    func getMany(_ keys: [String]) throws -> [Row?] {
        guard keys.count <= 8, Set(keys).count == keys.count else { throw StoreError("Ungültiger Lesebatch") }
        try keys.forEach(checkKey)
        try exec("BEGIN;")
        do {
            // Check aggregate size from heads before reconstructing any large
            // values. The subsequent reads share this same snapshot.
            var total=0
            for key in keys {
                let count=try statement("SELECT CASE WHEN h.key IS NOT NULL THEN h.bytes ELSE COALESCE(length(r.raw),0) END FROM primary_rows r LEFT JOIN primary_chunk_heads h ON h.scope=r.scope AND h.key=r.key WHERE r.scope=? AND r.key=?") { st -> Int in
                    try bind(st,1,scope);try bind(st,2,key)
                    let rc=sqlite3_step(st);if rc==SQLITE_DONE {return 0}
                    guard rc==SQLITE_ROW else {throw StoreError("SQLite-Lesefehler")}
                    return Int(sqlite3_column_int64(st,0))
                }
                guard count>=0,count<=Self.logicalRowLimit else {throw StoreError("Ungültige logische Zeilengröße")}
                total+=count;guard total<=Self.batchLimit else {throw StoreError("Lesebatch zu groß")}
            }
            let rows=try keys.map(get)
            try exec("COMMIT;");return rows
        } catch {try? exec("ROLLBACK;");throw error}
    }
    private func bindBlob(_ st:OpaquePointer,_ index:Int32,_ data:Data) throws {
        let rc=data.isEmpty ? sqlite3_bind_zeroblob(st,index,0) : data.withUnsafeBytes { sqlite3_bind_blob(st,index,$0.baseAddress,Int32($0.count),unsafeBitCast(-1,to:sqlite3_destructor_type.self)) }
        guard rc==SQLITE_OK else { throw StoreError("SQLite-Datenbindung fehlgeschlagen") }
    }
    private func put(_ row: Row) throws {
        let bytes=row.raw.map { Data($0.utf8) },chunked=(bytes?.count ?? 0)>Self.rowLimit
        try statement("INSERT INTO primary_rows(scope,key,rev,raw) VALUES(?,?,?,?) ON CONFLICT(scope,key) DO UPDATE SET rev=excluded.rev,raw=excluded.raw") { st in
            try bind(st, 1, scope); try bind(st, 2, row.key)
            guard sqlite3_bind_int64(st, 3, row.rev) == SQLITE_OK else { throw StoreError("SQLite-Revisionsfehler") }
            let rc: Int32
            if let bytes { try bindBlob(st,4,chunked ? Self.chunkMarker:bytes);rc=SQLITE_OK }
            else { rc = sqlite3_bind_null(st, 4) }
            guard rc == SQLITE_OK, sqlite3_step(st) == SQLITE_DONE else { throw StoreError("SQLite-Schreibfehler") }
        }
        var generation:String?
        if chunked,let bytes {
            let gen=UUID().uuidString,parts=(bytes.count+Self.chunkSize-1)/Self.chunkSize
            for index in 0..<parts {
                let data=bytes.subdata(in:index*Self.chunkSize..<min((index+1)*Self.chunkSize,bytes.count))
                try statement("INSERT INTO primary_chunk_parts(scope,key,generation,part,payload) VALUES(?,?,?,?,?)") { st in
                    try bind(st,1,scope);try bind(st,2,row.key);try bind(st,3,gen)
                    guard sqlite3_bind_int64(st,4,Int64(index))==SQLITE_OK else { throw StoreError("Chunk-Index ungültig") }
                    try bindBlob(st,5,data);guard sqlite3_step(st)==SQLITE_DONE else { throw StoreError("Chunk konnte nicht gespeichert werden") }
                }
            }
            let hash=try digest(bytes)
            try statement("INSERT INTO primary_chunk_heads(scope,key,generation,bytes,parts,digest) VALUES(?,?,?,?,?,?) ON CONFLICT(scope,key) DO UPDATE SET generation=excluded.generation,bytes=excluded.bytes,parts=excluded.parts,digest=excluded.digest") { st in
                try bind(st,1,scope);try bind(st,2,row.key);try bind(st,3,gen);try bind(st,6,hash)
                guard sqlite3_bind_int64(st,4,Int64(bytes.count))==SQLITE_OK,sqlite3_bind_int64(st,5,Int64(parts))==SQLITE_OK,sqlite3_step(st)==SQLITE_DONE else { throw StoreError("Chunk-Kopf konnte nicht gespeichert werden") }
            }
            generation=gen
        } else {
            try statement("DELETE FROM primary_chunk_heads WHERE scope=? AND key=?") { st in
                try bind(st,1,scope);try bind(st,2,row.key);guard sqlite3_step(st)==SQLITE_DONE else { throw StoreError("Chunk-Kopf konnte nicht entfernt werden") }
            }
        }
        try statement("DELETE FROM primary_chunk_parts WHERE scope=? AND key=?"+(generation == nil ? "":" AND generation<>?")) { st in
            try bind(st,1,scope);try bind(st,2,row.key);if let generation { try bind(st,3,generation) }
            guard sqlite3_step(st)==SQLITE_DONE else { throw StoreError("Alte Chunks konnten nicht entfernt werden") }
        }
    }
    func casMany(_ changes: [Change]) throws {
        guard !changes.isEmpty, changes.count <= 8, Set(changes.map(\.key)).count == changes.count else { throw StoreError("Ungültiger Schreibbatch") }
        var bytes = 0
        for c in changes {
            try checkKey(c.key)
            for row in [c.expected,c.next].compactMap({$0}) { guard row.key == c.key, row.rev >= 0, row.rev <= 9_007_199_254_740_991, (row.raw?.utf8.count ?? 0) <= Self.logicalRowLimit else { throw StoreError("Ungültige Speicherzeile") }; bytes += row.raw?.utf8.count ?? 0 }
            if let next = c.next { guard next.rev == (c.expected?.rev ?? -1) + 1 else { throw StoreError("Ungültige Folgerevision") } }
        }
        guard bytes <= Self.batchLimit else { throw StoreError("Schreibbatch überschreitet 256 MiB") }
        try exec("BEGIN IMMEDIATE;")
        do {
            for c in changes { guard try get(c.key) == c.expected else { throw StoreError("Speicherstand geändert. Arbeitsstand sichern und neu laden.") } }
            for c in changes { if let row = c.next { try put(row) } }
            try exec("COMMIT;")
        } catch { try? exec("ROLLBACK;"); throw error }
    }
    func request(_ body: [String: Any]) throws -> Any {
        guard let op = body["op"] as? String else { throw StoreError("Ungültiger Bridge-Aufruf") }
        switch op {
        case "getMany":
            guard Set(body.keys) == ["op","keys"], let keys = body["keys"] as? [String] else { throw StoreError("Ungültiger Lesebatch") }
            return try getMany(keys).map { $0.map { $0.wire as Any } ?? NSNull() }
        case "casMany":
            guard Set(body.keys) == ["op","changes"], let list = body["changes"] as? [[String: Any]], list.count <= 8 else { throw StoreError("Ungültiger Schreibbatch") }
            let changes = try list.map { c -> Change in
                guard Set(c.keys).isSubset(of:["key","expected","next"]), let key = c["key"] as? String else { throw StoreError("Ungültige Änderung") }
                try checkKey(key)
                func row(_ v: Any?) throws -> Row? { guard let v, !(v is NSNull) else { return nil }; return try Row(v,key:key) }
                return try Change(key:key,expected:row(c["expected"]),next:row(c["next"]))
            }
            try casMany(changes); return true
        default: throw StoreError("Operation nicht freigegeben")
        }
    }
}

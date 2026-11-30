import Foundation
import SQLite3
#if canImport(Darwin)
import Darwin
#else
import Glibc
#endif

@main struct NativeStoreTests {
    static func require(_ condition: @autoclosure () throws -> Bool, _ label: String) throws {
        guard try condition() else { throw StoreError("Test fehlgeschlagen: " + label) }
    }
    static func rejects(_ label:String,_ action:() throws -> Void) throws {
        do {try action()} catch {return};throw StoreError("Ablehnung fehlt: " + label)
    }
    static func main() throws {
        #if canImport(CryptoKit)
        if CommandLine.arguments.count==3 && CommandLine.arguments[1]=="--export-rpc" {
            try exportRPC(URL(fileURLWithPath:CommandLine.arguments[2]));return
        }
        #endif
        if CommandLine.arguments.count==3 && CommandLine.arguments[1]=="--crash-chunks" {
            try crashChunks(URL(fileURLWithPath:CommandLine.arguments[2]));return
        }
        if CommandLine.arguments.count==2 && CommandLine.arguments[1]=="--limits" {
            let data=try JSONSerialization.data(withJSONObject:["inline":NativeStore.rowLimit,"logical":NativeStore.logicalRowLimit,"chunk":NativeStore.chunkSize,"batch":NativeStore.batchLimit])
            print(String(decoding:data,as:UTF8.self));return
        }
        if CommandLine.arguments.count==4 && CommandLine.arguments[1]=="--rpc" {
            let server=CommandLine.arguments[3]=="server",store=try NativeStore(url:URL(fileURLWithPath:CommandLine.arguments[2]),scope:server ? "server:test":"bundled:local",server:server)
            while let line=readLine() {
                do {
                    guard let body=try JSONSerialization.jsonObject(with:Data(line.utf8)) as? [String:Any] else { throw StoreError("JSON erwartet") }
                    let result=try store.request(body),data=try JSONSerialization.data(withJSONObject:["result":result]);print(String(decoding:data,as:UTF8.self));fflush(stdout)
                } catch { let d=try JSONSerialization.data(withJSONObject:["error":error.localizedDescription]);print(String(decoding:d,as:UTF8.self));fflush(stdout) }
            };return
        }
        let dir=FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString,isDirectory:true)
        try FileManager.default.createDirectory(at:dir,withIntermediateDirectories:false);defer{try? FileManager.default.removeItem(at:dir)}
        let db=dir.appendingPathComponent("test.sqlite"),k="forge.studio.v1",sql="forge.studio.sqlite.v2",meta="forge.vault.meta:"+k
        let a=try NativeStore(url:db,scope:"local",server:false),b=try NativeStore(url:db,scope:"local",server:false),c=try NativeStore(url:db,scope:"different",server:false),remote=try NativeStore(url:db,scope:"server",server:true)
        let r0=NativeStore.Row(key:k,rev:0,raw:nil),r1=NativeStore.Row(key:k,rev:1,raw:"a\u{0000}é"),r2=NativeStore.Row(key:k,rev:2,raw:""),s0=NativeStore.Row(key:sql,rev:0,raw:"other")
        try require(a.get(k)==nil,"missing")
        try a.casMany([.init(key:k,expected:nil,next:r0),.init(key:sql,expected:nil,next:s0)])
        try require(b.get(k)==r0,"null row != missing")
        try require(c.get(k)==nil,"scope isolation")
        try rejects("foreign key"){_ = try remote.get(k)}
        try a.casMany([.init(key:k,expected:r0,next:r1)])
        try require(b.get(k)==r1,"unicode/NUL roundtrip")
        try rejects("stale CAS"){try b.casMany([.init(key:k,expected:r0,next:r1)])}
        let normalized=NativeStore.Row(key:k,rev:1,raw:"a\u{0000}e\u{0301}")
        try rejects("byte-exact CAS"){try b.casMany([.init(key:k,expected:normalized,next:r2)])}
        let m0=NativeStore.Row(key:meta,rev:0,raw:"metadata")
        try rejects("atomic rollback"){try a.casMany([.init(key:meta,expected:nil,next:m0),.init(key:k,expected:r0,next:r1)])}
        try require(a.get(meta)==nil,"batch unchanged on failure")
        try a.casMany([.init(key:meta,expected:nil,next:m0),.init(key:k,expected:r1,next:r2),.init(key:sql,expected:s0,next:nil)])
        try require(a.get(k)==r2,"empty string not null")
        let reopened=try NativeStore(url:db,scope:"local",server:false)
        try require(reopened.getMany([k,sql,meta]) == [r2,s0,m0],"reopen")
        try rejects("unknown operation"){_ = try a.request(["op":"shell"])}
        try rejects("unknown row"){_ = try a.request(["op":"getMany","keys":["/etc/passwd"]])}
        try rejects("boolean revision"){_ = try NativeStore.Row(["key":k,"rev":true,"raw":NSNull()],key:k)}
        try rejects("revision skip"){try a.casMany([.init(key:k,expected:r2,next:.init(key:k,rev:4,raw:"x"))])}
        try rejects("duplicate key"){try a.casMany([.init(key:k,expected:r2,next:nil),.init(key:k,expected:r2,next:nil)])}
        try rejects("oversized logical row"){try a.casMany([.init(key:k,expected:r2,next:.init(key:k,rev:3,raw:String(repeating:"x",count:NativeStore.logicalRowLimit+1)))])}
        let ep=try Endpoint.connected("https://192.168.1.3:8765")
        try require(ep.permits(URL(string:"https://192.168.1.3:8765/?mode=sqlite#security")),"same origin route")
        try require(!ep.permits(URL(string:"https://192.168.1.4:8765/?mode=sqlite")),"other host")
        try require(!ep.permits(URL(string:"https://192.168.1.3:8765/?mode=sqlite&evil=1")),"other query")
        try require(!ep.permits(URL(string:"https://192.168.1.3:8765/api/workspace")),"other path")
        try rejects("HTTP LAN"){_ = try Endpoint.connected("http://192.168.1.3:8765")}
        try rejects("credentials"){_ = try Endpoint.connected("https://user:pw@localhost:8765")}
        try require(Endpoint.connected("http://127.0.0.1:8765").server,"loopback allowed")
        print("PASS real Swift/SQLite: transactions, atomic CAS, stale writer, byte-exact Unicode/NUL, revision/row limits, reopen, isolated scopes and route allowlist")
        #if canImport(CryptoKit)
        try chunkTests(dir)
        try exportTests(dir)
        #endif
    }

    static func rawSQL(_ url:URL,_ sql:String) throws {
        var db:OpaquePointer?;guard sqlite3_open(url.path,&db)==SQLITE_OK else {throw StoreError("Test DB")}
        defer{sqlite3_close(db)}
        guard sqlite3_exec(db,sql,nil,nil,nil)==SQLITE_OK else {throw StoreError("Test SQL: "+String(cString:sqlite3_errmsg(db)))}
    }
    static func scalar(_ url:URL,_ sql:String) throws -> Int {
        var db:OpaquePointer?;guard sqlite3_open(url.path,&db)==SQLITE_OK else {throw StoreError("Test DB")}
        defer{sqlite3_close(db)};var st:OpaquePointer?
        guard sqlite3_prepare_v2(db,sql,-1,&st,nil)==SQLITE_OK else {throw StoreError("Test query")}
        defer{sqlite3_finalize(st)};guard sqlite3_step(st)==SQLITE_ROW else {throw StoreError("Test row")}
        return Int(sqlite3_column_int64(st,0))
    }
    static func chunkTests(_ dir:URL) throws {
        let file=dir.appendingPathComponent("chunks.sqlite"),key="forge.studio.v1",mk="forge.vault.meta:"+key
        // A real legacy schema/row, with no heads or parts tables yet.
        try rawSQL(file,"CREATE TABLE primary_rows(scope TEXT NOT NULL,key TEXT NOT NULL,rev INTEGER NOT NULL,raw BLOB,PRIMARY KEY(scope,key)) WITHOUT ROWID; INSERT INTO primary_rows VALUES('chunks','forge.studio.v1',0,X'6f6c64');")
        let a=try NativeStore(url:file,scope:"chunks",server:false),b=try NativeStore(url:file,scope:"chunks",server:false)
        let old=NativeStore.Row(key:key,rev:0,raw:"old"),meta=NativeStore.Row(key:mk,rev:0,raw:"meta")
        try require(a.get(key)==old,"legacy inline migration unchanged")
        // Split a multi-byte character at a physical chunk boundary.
        let text=String(repeating:"x",count:NativeStore.rowLimit-1)+"😀é"
        let big=NativeStore.Row(key:key,rev:1,raw:text)
        try rawSQL(file,"CREATE TRIGGER fail_chunk BEFORE INSERT ON primary_chunk_parts WHEN NEW.part=1 BEGIN SELECT RAISE(ABORT,'chunk failure'); END;")
        try rejects("partial chunks and prior batch row roll back"){try a.casMany([.init(key:mk,expected:nil,next:meta),.init(key:key,expected:old,next:big)])}
        try require(a.get(key)==old && a.get(mk)==nil,"failed chunk migration preserves legacy state")
        try require(scalar(file,"SELECT count(*) FROM primary_chunk_parts")==0,"no partially published parts")
        try rawSQL(file,"DROP TRIGGER fail_chunk;")
        try a.casMany([.init(key:mk,expected:nil,next:meta),.init(key:key,expected:old,next:big)])
        try require(a.get(key)==big,"chunk Unicode reconstruction")
        try require(scalar(file,"SELECT max(length(payload)) FROM primary_chunk_parts")==NativeStore.chunkSize,"bounded physical chunks")
        try require(scalar(file,"SELECT count(*) FROM primary_rows WHERE key='forge.studio.v1' AND hex(raw)='FF46474301'")==1,"legacy reader gets invalid UTF8, never an empty seed")
        try rejects("stale chunk CAS"){try b.casMany([.init(key:key,expected:old,next:big)])}
        let reopened=try NativeStore(url:file,scope:"chunks",server:false)
        try require(reopened.get(key)==big,"chunk reopen")
        let other=try NativeStore(url:file,scope:"other",server:false)
        try require(other.get(key)==nil,"chunk scope isolation")
        let newer=NativeStore.Row(key:key,rev:2,raw:text+"new"),metaNext=NativeStore.Row(key:mk,rev:1,raw:"changed")
        try rawSQL(file,"CREATE TRIGGER fail_head BEFORE UPDATE ON primary_chunk_heads BEGIN SELECT RAISE(ABORT,'head failure'); END;")
        try rejects("head publication rollback"){try a.casMany([.init(key:mk,expected:meta,next:metaNext),.init(key:key,expected:big,next:newer)])}
        try require(a.get(key)==big && a.get(mk)==meta,"failed head update restores complete batch")
        try require(scalar(file,"SELECT count(DISTINCT generation) FROM primary_chunk_parts")==1,"no orphan generation after rollback")
        try rawSQL(file,"DROP TRIGGER fail_head;")
        try rawSQL(file,"CREATE TRIGGER fail_cleanup BEFORE DELETE ON primary_chunk_parts BEGIN SELECT RAISE(ABORT,'cleanup failure'); END;")
        try rejects("generation cleanup rolls back publication"){try a.casMany([.init(key:key,expected:big,next:newer)])}
        try require(a.get(key)==big && scalar(file,"SELECT count(DISTINCT generation) FROM primary_chunk_parts")==1,"cleanup failure preserves old complete generation")
        try rawSQL(file,"DROP TRIGGER fail_cleanup;")
        try a.casMany([.init(key:key,expected:big,next:newer)])
        try require(a.get(key)==newer,"replace chunk generation")
        try require(scalar(file,"SELECT count(DISTINCT generation) FROM primary_chunk_parts")==1,"old parts removed atomically")
        try rawSQL(file,"UPDATE primary_chunk_parts SET payload=zeroblob(length(payload)) WHERE part=0;")
        try rejects("same-size corruption rejected by SHA256"){_ = try a.get(key)}
        // Restore the first full ASCII chunk, then test a missing final part.
        try rawSQL(file,"UPDATE primary_chunk_parts SET payload=CAST(replace(hex(zeroblob(524288)),'00','xx') AS BLOB) WHERE part=0;")
        try require(a.get(key)==newer,"correct digest after restoring bytes")
        try rawSQL(file,"DELETE FROM primary_chunk_parts WHERE part=(SELECT max(part) FROM primary_chunk_parts);")
        try rejects("missing part does not return partial data"){_ = try a.get(key)}
        // A separate complete store verifies shrinking and cleanup.
        let shrinkFile=dir.appendingPathComponent("shrink.sqlite"),shrink=try NativeStore(url:shrinkFile,scope:"chunks",server:false)
        let first=NativeStore.Row(key:key,rev:0,raw:text),small=NativeStore.Row(key:key,rev:1,raw:"")
        try shrink.casMany([.init(key:key,expected:nil,next:first)])
        try shrink.casMany([.init(key:key,expected:first,next:small)])
        try require(shrink.get(key)==small,"chunk to inline empty string")
        try require(scalar(shrinkFile,"SELECT count(*) FROM primary_chunk_parts")==0 && scalar(shrinkFile,"SELECT count(*) FROM primary_chunk_heads")==0,"shrink cleanup")
        let quotaFile=dir.appendingPathComponent("quota.sqlite"),quota=try NativeStore(url:quotaFile,scope:"quota",server:false)
        let maximum=String(repeating:"q",count:NativeStore.logicalRowLimit)
        let quotaKeys=[key,"forge.studio.sqlite.v2","forge.vault.archive:"+key]
        try rejects("aggregate batch limit before writes"){try quota.casMany(quotaKeys.map {.init(key:$0,expected:nil,next:.init(key:$0,rev:0,raw:maximum))})}
        try require(scalar(quotaFile,"SELECT count(*) FROM primary_rows")==0 && scalar(quotaFile,"SELECT count(*) FROM primary_chunk_parts")==0,"over-budget batch leaves no rows")
        let crashFile=dir.appendingPathComponent("crash.sqlite"),process=Process()
        process.executableURL=URL(fileURLWithPath:CommandLine.arguments[0]);process.arguments=["--crash-chunks",crashFile.path]
        let ready=Pipe();process.standardOutput=ready;process.standardError=FileHandle.nullDevice
        try process.run()
        let signal=try ready.fileHandleForReading.read(upToCount:6)
        try require(signal==Data("READY\n".utf8),"child ready before real chunk write")
        let deadline=Date().addingTimeInterval(20);var killed=false
        while process.isRunning && Date()<deadline {
            let size=(try? FileManager.default.attributesOfItem(atPath:crashFile.path)[.size] as? NSNumber)?.intValue ?? 0
            // The old database is tiny. Growth proves actual chunk pages have
            // reached SQLite, while a much larger multi-row batch is in flight.
            if size>4*NativeStore.chunkSize { kill(process.processIdentifier,SIGKILL);killed=true;break }
            Thread.sleep(forTimeInterval:0.001)
        }
        if !killed && process.isRunning { process.terminate() }
        process.waitUntilExit()
        try require(killed && process.terminationReason == .uncaughtSignal && process.terminationStatus==SIGKILL,"process killed during real chunk write")
        let recovered=try NativeStore(url:crashFile,scope:"crash",server:false)
        try require(recovered.get(key)==NativeStore.Row(key:key,rev:0,raw:"before crash") && recovered.get(mk)==nil,"hot-journal recovery restores prior batch")
        try require(scalar(crashFile,"SELECT count(*) FROM primary_chunk_heads")==0 && scalar(crashFile,"SELECT count(*) FROM primary_chunk_parts")==0,"no partial generation after process death")
        print("PASS native chunks: legacy promotion, Unicode boundaries, physical limits, SHA256, stale CAS, rollback at chunk/head publication, generation cleanup, reopen and scope isolation")
        print("PASS native chunks: actual process termination mid-write and SQLite hot-journal recovery")
    }
    static func crashChunks(_ file:URL) throws {
        // The parent terminates this process after observing file growth.
        // Production storage code has no fault-injection hooks or flags.
        let store=try NativeStore(url:file,scope:"crash",server:false),key="forge.studio.v1"
        let old=NativeStore.Row(key:key,rev:0,raw:"before crash"),mk="forge.vault.meta:"+key
        try store.casMany([.init(key:key,expected:nil,next:old)])
        print("READY");fflush(stdout)
        let text=String(repeating:"x",count:NativeStore.rowLimit+1)
        try store.casMany([.init(key:mk,expected:nil,next:.init(key:mk,rev:0,raw:"uncommitted")),.init(key:key,expected:old,next:.init(key:key,rev:1,raw:text)),.init(key:"forge.studio.sqlite.v2",expected:nil,next:.init(key:"forge.studio.sqlite.v2",rev:0,raw:text)),.init(key:"forge.vault.archive:"+key,expected:nil,next:.init(key:"forge.vault.archive:"+key,rev:0,raw:text))])
        throw StoreError("Crash failpoint not reached")
    }
}

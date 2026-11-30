import Foundation
import CoreFoundation
#if canImport(CryptoKit)
import CryptoKit
#if canImport(Darwin)
import Darwin
#else
import Glibc
#endif

// Only complete, verified files acquire a lease visible to the native export UI.
final class NativeExportFile {
    let id: String
    let name: String
    let url: URL
    let size: Int
    let sha256: String
    private let directory: URL
    init(id:String,name:String,url:URL,size:Int,sha256:String,directory:URL) {
        self.id=id;self.name=name;self.url=url;self.size=size;self.sha256=sha256;self.directory=directory
    }
    deinit { try? FileManager.default.removeItem(at:directory) }
    static func hash(_ url:URL) throws -> String {
        let handle=try FileHandle(forReadingFrom:url);defer{try? handle.close()}
        var digest=SHA256()
        while let bytes=try handle.read(upToCount:NativeExport.chunkSize),!bytes.isEmpty {digest.update(data:bytes)}
        return digest.finalize().map{String(format:"%02x",$0)}.joined()
    }
    // Save a copy, preserving the private verified source for retry/share. Never
    // remove an existing destination before the complete replacement is ready.
    func saveCopy(to target:URL) throws {
        let coordinator=NSFileCoordinator();var coordinationError:NSError?;var failure:Error?
        coordinator.coordinate(writingItemAt:target,options:.forReplacing,error:&coordinationError) { destination in
            var replacementDirectory:URL?
            defer{if let replacementDirectory {try? FileManager.default.removeItem(at:replacementDirectory)}}
            do {
                // Foundation chooses an authorized temporary location on the
                // destination volume; selecting a file does not grant its parent.
                let directory=try FileManager.default.url(for:.itemReplacementDirectory,in:.userDomainMask,appropriateFor:destination,create:true)
                replacementDirectory=directory
                try FileManager.default.setAttributes([.posixPermissions:0o700],ofItemAtPath:directory.path)
                let staged=directory.appendingPathComponent(name)
                guard (try FileManager.default.attributesOfItem(atPath:url.path)[.size] as? NSNumber)?.intValue==size else {throw StoreError("Exportgröße stimmt nicht")}
                try FileManager.default.copyItem(at:url,to:staged)
                try FileManager.default.setAttributes([.posixPermissions:0o600],ofItemAtPath:staged.path)
                guard (try FileManager.default.attributesOfItem(atPath:staged.path)[.size] as? NSNumber)?.intValue==size,
                      try Self.hash(staged)==sha256 else {throw StoreError("Export-Prüfsumme stimmt nicht")}
                let handle=try FileHandle(forWritingTo:staged)
                do {try handle.synchronize();try handle.close()} catch {try? handle.close();throw error}
                if FileManager.default.fileExists(atPath:destination.path) {
                    _ = try FileManager.default.replaceItemAt(destination,withItemAt:staged,backupItemName:nil,options:.usingNewMetadataOnly)
                } else {try FileManager.default.moveItem(at:staged,to:destination)}
            } catch {failure=error}
        }
        if let failure {throw failure};if let coordinationError {throw coordinationError}
    }
}

final class NativeExport {
    static let chunkSize=1024*1024
    static let maxBytes=256*1024*1024
    private final class Transfer {
        let id:String,name:String,size:Int,directory:URL,partial:URL,handle:FileHandle
        var received=0,hash=SHA256(),partHashes=Data()
        init(id:String,name:String,size:Int,directory:URL,partial:URL,handle:FileHandle) {
            self.id=id;self.name=name;self.size=size;self.directory=directory;self.partial=partial;self.handle=handle
        }
    }
    struct Outcome {let wire:[String:Any];let file:NativeExportFile?}
    private let root:URL
    private var active:Transfer?
    var progress:(received:Int,total:Int)? {active.map{($0.received,$0.size)}}
    init(root:URL=FileManager.default.temporaryDirectory.appendingPathComponent("FORGE-Export-v1",isDirectory:true)) throws {
        self.root=root
        try FileManager.default.createDirectory(at:root,withIntermediateDirectories:true,attributes:[.posixPermissions:0o700])
        let values=try root.resourceValues(forKeys:[.isDirectoryKey,.isSymbolicLinkKey])
        guard values.isDirectory==true,values.isSymbolicLink != true else {throw StoreError("Ungültiger Exportordner")}
        // Remove only our own namespace, only when its owning process no longer
        // exists. Another coordinator's active/pending files remain untouched.
        for directory in try FileManager.default.contentsOfDirectory(at:root,includingPropertiesForKeys:[.isDirectoryKey,.isSymbolicLinkKey]) {
            let parts=directory.lastPathComponent.split(separator:"-",maxSplits:2)
            guard parts.count==3,parts[0]=="FORGE",let pid=Int32(parts[1]),pid>0,UUID(uuidString:String(parts[2])) != nil else {continue}
            let v=try directory.resourceValues(forKeys:[.isDirectoryKey,.isSymbolicLinkKey])
            if v.isDirectory==true,v.isSymbolicLink != true,kill(pid,0) != 0,errno==ESRCH {try FileManager.default.removeItem(at:directory)}
        }
    }
    deinit {cancel()}
    static func safeName(_ name:String)->String? {
        guard !name.isEmpty,name.utf8.count<=240,name != ".",name != "..",!name.hasPrefix("."),!name.contains("/"),!name.contains("\\"),name.unicodeScalars.allSatisfy({!CharacterSet.controlCharacters.contains($0)}) else {return nil};return name
    }
    private func integer(_ value:Any?,max:Int) throws -> Int {
        guard let n=value as? NSNumber,CFGetTypeID(n) != CFBooleanGetTypeID(),n.doubleValue.isFinite,n.doubleValue>=0,n.doubleValue<=Double(max),n.doubleValue.rounded()==n.doubleValue else {throw StoreError("Ungültige Exportgröße oder Position")}
        return n.intValue
    }
    func cancel(){if let active {try? active.handle.close();try? FileManager.default.removeItem(at:active.directory)};active=nil}
    private func begin(name:String,size:Int) throws -> String {
        guard active==nil else {throw StoreError("Ein Export wird bereits übertragen")}
        guard let name=Self.safeName(name),size>=0,size<=Self.maxBytes else {throw StoreError("Exportname oder Größe ungültig")}
        let id=UUID().uuidString,directory=root.appendingPathComponent("FORGE-\(ProcessInfo.processInfo.processIdentifier)-\(id)",isDirectory:true)
        try FileManager.default.createDirectory(at:directory,withIntermediateDirectories:false,attributes:[.posixPermissions:0o700])
        do {
            #if os(iOS)
            try FileManager.default.setAttributes([.protectionKey:FileProtectionType.complete],ofItemAtPath:directory.path)
            #endif
            let partial=directory.appendingPathComponent(".partial")
            guard FileManager.default.createFile(atPath:partial.path,contents:nil,attributes:[.posixPermissions:0o600]) else {throw StoreError("Exportdatei konnte nicht angelegt werden")}
            let handle=try FileHandle(forWritingTo:partial)
            active=Transfer(id:id,name:name,size:size,directory:directory,partial:partial,handle:handle);return id
        } catch {try? FileManager.default.removeItem(at:directory);throw error}
    }
    private func part(id:String,offset:Int,data:Data,sha256:String) throws {
        guard let transfer=active,transfer.id==id else {throw StoreError("Unbekannter Export")}
        do {
            let digest=SHA256.hash(data:data),hex=digest.map{String(format:"%02x",$0)}.joined()
            guard offset==transfer.received,!data.isEmpty,data.count<=Self.chunkSize,data.count<=transfer.size-transfer.received,hex==sha256 else {throw StoreError("Exportblock oder Prüfsumme ungültig")}
            try transfer.handle.write(contentsOf:data)
            transfer.hash.update(data:data);transfer.partHashes.append(contentsOf:digest);transfer.received+=data.count
        } catch {cancel();throw error}
    }
    private func finish(id:String,partsDigest:String) throws -> NativeExportFile {
        guard let transfer=active,transfer.id==id else {throw StoreError("Unbekannter Export")}
        do {
            let manifest=SHA256.hash(data:transfer.partHashes).map{String(format:"%02x",$0)}.joined()
            guard transfer.received==transfer.size,manifest==partsDigest else {throw StoreError("Export ist unvollständig oder beschädigt")}
            try transfer.handle.synchronize();try transfer.handle.close()
            let hash=transfer.hash.finalize().map{String(format:"%02x",$0)}.joined()
            guard (try FileManager.default.attributesOfItem(atPath:transfer.partial.path)[.size] as? NSNumber)?.intValue==transfer.size,
                  try NativeExportFile.hash(transfer.partial)==hash else {throw StoreError("Exportdatei stimmt nicht mit der Übertragung überein")}
            let destination=transfer.directory.appendingPathComponent(transfer.name)
            try FileManager.default.moveItem(at:transfer.partial,to:destination)
            let file=NativeExportFile(id:id,name:transfer.name,url:destination,size:transfer.size,sha256:hash,directory:transfer.directory)
            active=nil;return file
        } catch {cancel();throw error}
    }
    func request(_ body:[String:Any]) throws -> Outcome {
        guard let op=body["op"] as? String else {throw StoreError("Ungültige Exportoperation")}
        do {
        switch op {
        case "exportInfo":
            guard Set(body.keys)==["op"] else {throw StoreError("Ungültige Exportabfrage")}
            return .init(wire:["protocol":1,"chunkBytes":Self.chunkSize,"maxBytes":Self.maxBytes],file:nil)
        case "exportBegin":
            guard Set(body.keys)==["op","name","size"],let name=body["name"] as? String else {throw StoreError("Ungültiger Exportbeginn")}
            let id=try begin(name:name,size:integer(body["size"],max:Self.maxBytes));return .init(wire:["id":id],file:nil)
        case "exportPart":
            guard Set(body.keys)==["op","id","offset","data","sha256"],let id=body["id"] as? String,
                  let encoded=body["data"] as? String,encoded.utf8.count<=((Self.chunkSize+2)/3)*4,let data=Data(base64Encoded:encoded),
                  let hash=body["sha256"] as? String,hash.utf8.count==64 else {throw StoreError("Ungültiger Exportblock")}
            try part(id:id,offset:integer(body["offset"],max:Self.maxBytes),data:data,sha256:hash)
            return .init(wire:["received":active!.received,"total":active!.size],file:nil)
        case "exportFinish":
            guard Set(body.keys)==["op","id","partsDigest"],let id=body["id"] as? String,let hash=body["partsDigest"] as? String,hash.utf8.count==64 else {throw StoreError("Ungültiger Exportabschluss")}
            let file=try finish(id:id,partsDigest:hash);return .init(wire:["size":file.size,"sha256":file.sha256],file:file)
        case "exportCancel":
            guard Set(body.keys)==["op","id"],let id=body["id"] as? String,active?.id==id else {throw StoreError("Unbekannter Export")}
            cancel();return .init(wire:["cancelled":true],file:nil)
        case "export":
            // Compatibility with older web runtimes; never accept a giant
            // unbounded single message through this legacy operation.
            guard Set(body.keys)==["op","name","data"],let name=body["name"] as? String,let encoded=body["data"] as? String,
                  encoded.utf8.count<=((32*1024*1024+2)/3)*4,let data=Data(base64Encoded:encoded),data.count<=32*1024*1024 else {throw StoreError("Ungültiger alter Export")}
            let id=try begin(name:name,size:data.count)
            for offset in stride(from:0,to:data.count,by:Self.chunkSize) {
                let block=data.subdata(in:offset..<min(offset+Self.chunkSize,data.count)),hash=SHA256.hash(data:block).map{String(format:"%02x",$0)}.joined()
                try part(id:id,offset:offset,data:block,sha256:hash)
            }
            let manifest=SHA256.hash(data:active!.partHashes).map{String(format:"%02x",$0)}.joined()
            let file=try finish(id:id,partsDigest:manifest);return .init(wire:["size":file.size,"sha256":file.sha256],file:file)
        default:throw StoreError("Exportoperation nicht freigegeben")
        }
        } catch {
            if let id=body["id"] as? String,active?.id==id {cancel()}
            throw error
        }
    }
}
#endif

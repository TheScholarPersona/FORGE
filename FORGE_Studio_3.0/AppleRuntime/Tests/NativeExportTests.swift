import Foundation
#if canImport(CryptoKit)
import CryptoKit

extension NativeStoreTests {
    static func exportRPC(_ root:URL) throws {
        let exporter=try NativeExport(root:root);var ready=[String:NativeExportFile]()
        while let line=readLine() {
            let reply:[String:Any]
            do {
                guard let body=try JSONSerialization.jsonObject(with:Data(line.utf8)) as? [String:Any] else {throw StoreError("JSON erwartet")}
                if body["op"] as? String=="testRelease",let id=body["id"] as? String {
                    ready.removeValue(forKey:id);reply=["result":true]
                } else if body["op"] as? String=="testCopy",let id=body["id"] as? String,let destination=body["destination"] as? String,let file=ready[id] {
                    try file.saveCopy(to:URL(fileURLWithPath:destination));reply=["result":true]
                } else {
                    let result=try exporter.request(body);var wire=result.wire
                    if let file=result.file {ready[file.id]=file;wire["testPath"]=file.url.path;wire["testID"]=file.id}
                    reply=["result":wire]
                }
            } catch {reply=["error":error.localizedDescription]}
            let encoded=try JSONSerialization.data(withJSONObject:reply)
            print(String(decoding:encoded,as:UTF8.self));fflush(stdout)
        }
    }
    static func exportTests(_ parent:URL) throws {
        let root=parent.appendingPathComponent("exports"),exporter=try NativeExport(root:root)
        func begin(_ size:Int,_ name:String="test.bin") throws -> String {
            try exporter.request(["op":"exportBegin","name":name,"size":size]).wire["id"] as! String
        }
        func part(_ id:String,_ offset:Int,_ data:Data) throws {
            let hash=SHA256.hash(data:data).map{String(format:"%02x",$0)}.joined()
            _ = try exporter.request(["op":"exportPart","id":id,"offset":offset,"data":data.base64EncodedString(),"sha256":hash])
        }
        func finish(_ id:String,_ chunks:[Data]) throws -> NativeExportFile {
            var hashes=Data();for chunk in chunks {hashes.append(contentsOf:SHA256.hash(data:chunk))}
            let digest=SHA256.hash(data:hashes).map{String(format:"%02x",$0)}.joined()
            return try exporter.request(["op":"exportFinish","id":id,"partsDigest":digest]).file!
        }
        func empty() throws {try require(FileManager.default.contentsOfDirectory(atPath:root.path).isEmpty,"no unfinished export files")}
        for name in ["../bad",".hidden","bad/name","bad\\name","bad\u{0000}name"] {try rejects("unsafe export name"){_ = try begin(0,name)}}
        try rejects("Boolean export size"){_ = try exporter.request(["op":"exportBegin","name":"x","size":true])}
        try rejects("oversized export"){_ = try begin(NativeExport.maxBytes+1)}
        try rejects("fractional size"){_ = try exporter.request(["op":"exportBegin","name":"x","size":1.5])}
        try empty()
        var id=try begin(2);try rejects("only one transfer"){_ = try begin(1)}
        try rejects("wrong offset"){try part(id,1,Data([1]))};try empty()
        id=try begin(2);try part(id,0,Data([1]));try rejects("truncated export"){_ = try finish(id,[Data([1])])};try empty()
        id=try begin(1);try rejects("bad block hash"){_ = try exporter.request(["op":"exportPart","id":id,"offset":0,"data":"AQ==","sha256":String(repeating:"0",count:64)])};try empty()
        id=try begin(1);try part(id,0,Data([1]));try rejects("bad manifest hash"){_ = try exporter.request(["op":"exportFinish","id":id,"partsDigest":String(repeating:"0",count:64)])};try empty()
        id=try begin(2);try part(id,0,Data([1]));try rejects("duplicate block"){try part(id,0,Data([1]))};try empty()
        id=try begin(NativeExport.chunkSize+1)
        try rejects("oversized block"){try part(id,0,Data(repeating:1,count:NativeExport.chunkSize+1))};try empty()
        id=try begin(1)
        try rejects("invalid encoded block"){_ = try exporter.request(["op":"exportPart","id":id,"offset":0,"data":"?!","sha256":String(repeating:"0",count:64)])};try empty()
        id=try begin(1);try rejects("foreign token"){try part(UUID().uuidString,0,Data([1]))}
        try part(id,0,Data([1]));var file:NativeExportFile?=try finish(id,[Data([1])]);let published=file!.url
        try require(try Data(contentsOf:published)==Data([1]),"verified file content")
        let fresh=parent.appendingPathComponent("new-save.bin")
        try file!.saveCopy(to:fresh);try require(try Data(contentsOf:fresh)==Data([1]),"new destination save")
        let target=parent.appendingPathComponent("saved.bin");try Data("old".utf8).write(to:target)
        try file!.saveCopy(to:target);try require(try Data(contentsOf:target)==Data([1]),"atomic destination replacement")
        // Tampering after publication must not overwrite an existing destination.
        try Data([2]).write(to:published)
        try rejects("copy checksum"){try file!.saveCopy(to:target)}
        try require(try Data(contentsOf:target)==Data([1]),"failed copy preserves previous destination")
        file=nil;try require(!FileManager.default.fileExists(atPath:published.path),"closing export cleans source")
        id=try begin(0);file=try finish(id,[]);try require(file!.size==0,"empty export");file=nil;try empty()
        id=try begin(1);_ = try exporter.request(["op":"exportCancel","id":id]);try empty()
        id=try begin(1);try part(id,0,Data([1]))
        let directory=try FileManager.default.contentsOfDirectory(at:root,includingPropertiesForKeys:nil).first!
        try Data([2]).write(to:directory.appendingPathComponent(".partial"))
        try rejects("disk content hash"){_ = try finish(id,[Data([1])])};try empty()
        // Coordinator recreation in the same process must preserve its peer.
        id=try begin(1);let peer=try NativeExport(root:root);_ = peer
        try require(exporter.progress?.total==1,"other coordinator keeps live transfer")
        exporter.cancel();try empty()
        let legacy=try exporter.request(["op":"export","name":"legacy.json","data":Data("{}".utf8).base64EncodedString()])
        try require(legacy.file?.size==2,"legacy small-export compatibility")
        print("PASS native export: strict limits/names, sequential verified chunks, truncation/tamper rejection, abort cleanup, atomic save/replace, source lifetime and legacy compatibility")
    }
}
#endif

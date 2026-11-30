import SwiftUI
import Foundation
import WebKit
#if os(macOS)
import AppKit
#else
import UIKit
#endif

@main
struct FORGEApp: App {
    var body: some Scene {
        #if os(macOS)
        Window("FORGE Studio 3.0", id:"forge-main") { RuntimeRoot() }.defaultSize(width:1200,height:850)
        #else
        WindowGroup { RuntimeRoot() }
        #endif
    }
}


struct RuntimeRoot: View {
    @StateObject private var model=HostModel()
    @State private var coordinator: WebCoordinator?
    @State private var confirmGate=false
    @Environment(\.scenePhase) private var scenePhase
    var body: some View {
        VStack(spacing:0) {
            if let coordinator {
                HStack {
                    Text("FORGE 3.0").font(.headline)
                    if let progress=model.exportProgress {
                        Text("Export \(Int(Double(progress.received)/Double(max(1,progress.total))*100)) %").font(.caption)
                        Button("Export abbrechen") {coordinator.cancelNativeExport()}
                    }
                    Spacer()
                    if !model.locked {
                        Text(coordinator.endpoint.server ? "Server" : "Einzelplatz").font(.caption)
                        Button("Neu laden") { reload() }.disabled(!model.ready && model.web == nil)
                        Button("Modus wechseln") { leave() }
                        if model.gateEnabled { Button("Sperren") { model.lock() } }
                    }
                }.padding(10)
                Divider()
                ZStack {
                    NativeWebView(coordinator:coordinator)
                        .opacity(model.ready && !model.locked ? 1:0)
                        .allowsHitTesting(model.ready && !model.locked)
                        .accessibilityHidden(!model.ready || model.locked)
                    if !model.ready && !model.locked {
                        VStack(spacing:10) { ProgressView();Text("FORGE wird geöffnet …");Text("Beim Servermodus ist eine erreichbare FORGE-3.0-Seite erforderlich.").font(.caption) }.padding()
                    }
                    if model.locked { lockScreen }
                }
            } else if model.locked { lockScreen }
            else { launcher }
        }
        .onChange(of:scenePhase) { phase in if phase == .background { model.lock() } }
        .sheet(item:$model.exportRequest) { req in ExportView(request:req) }
        .sheet(item:$model.authRequest) { req in AuthView(request:req) { model.authRequest=nil } .interactiveDismissDisabled() }
        .sheet(item:$model.prompt) { req in PromptView(request:req) { model.prompt=nil }.interactiveDismissDisabled() }
        .alert("FORGE",isPresented:Binding(get:{model.error != nil},set:{if !$0 {model.error=nil}})) { Button("OK",role:.cancel){model.error=nil} } message:{Text(model.error ?? "")}
    }
    private var lockScreen: some View {
        VStack(spacing:18) {
            Image(systemName:"lock.shield").font(.system(size:52))
            Text("FORGE gesperrt").font(.title2.bold())
            Text("Geräteanmeldung erforderlich. Der separate FORGE-Datentresor benötigt weiterhin sein eigenes Passwort.").multilineTextAlignment(.center).foregroundStyle(.secondary)
            Button("Mit Geräteanmeldung entsperren") { model.gate("unlock") }.buttonStyle(.borderedProminent).disabled(model.gateBusy)
            if model.gateBusy { ProgressView() }
        }.padding(28).frame(maxWidth:.infinity,maxHeight:.infinity).background(.regularMaterial)
    }
    private var launcher: some View {
        ScrollView {
            VStack(alignment:.leading,spacing:20) {
                Label("FORGE Studio 3.0",systemImage:"square.stack.3d.up").font(.largeTitle.bold())
                Text("Apple Native Runtime · Entwicklungsfassung").foregroundStyle(.secondary)
                GroupBox("Einzelplatz") {
                    VStack(alignment:.leading,spacing:10) {
                        Text("Gebündelte HTML-Anwendung. Eigene native SQLite-Arbeitskopie, keine Serversynchronisation.")
                        Button("Lokal öffnen") { start(false) }.buttonStyle(.borderedProminent)
                    }.frame(maxWidth:.infinity,alignment:.leading)
                }
                GroupBox("Eigener FORGE-Server") {
                    VStack(alignment:.leading,spacing:10) {
                        Text("Nur eigener, vertrauenswürdiger FORGE-3.0-Server. HTTPS im LAN; HTTP ausschließlich auf diesem Gerät.")
                        TextField("https://192.168.178.25:8765",text:$model.connectionText).textFieldStyle(.roundedBorder)
                        #if os(iOS)
                            .keyboardType(.URL).textInputAutocapitalization(.never).autocorrectionDisabled()
                        #endif
                        Button("Verbinden") { start(true) }.buttonStyle(.borderedProminent)
                        Text("Erststart und Neustart im Servermodus benötigen eine erreichbare HTML-Seite. Lokale und servergebundene Kopien sind getrennt.").font(.caption).foregroundStyle(.secondary)
                    }.frame(maxWidth:.infinity,alignment:.leading)
                }
                GroupBox("Gerätesperre / Keychain") {
                    VStack(alignment:.leading,spacing:10) {
                        Text(model.gateEnabled ? "Geräteanmeldung aktiviert" : "Geräteanmeldung nicht aktiviert")
                        Text("Optionaler Sichtschutz der App. Keine Datenbankverschlüsselung. FORGE-Tresor separat aktivieren und sichern.").font(.caption)
                        Button(model.gateEnabled ? "Gerätesperre deaktivieren" : "Gerätesperre aktivieren") { confirmGate=true }.disabled(model.gateBusy)
                    }.frame(maxWidth:.infinity,alignment:.leading)
                }
                Text("Import und Export: vorhandene FORGE-Dateiauswahl, native Speichern-/Teilen-Dialoge. Keine automatische Übernahme von Safari-Daten.").font(.caption).foregroundStyle(.secondary)
            }.padding(24).frame(maxWidth:640)
        }.confirmationDialog("Gerätesperre ändern?",isPresented:$confirmGate,titleVisibility:.visible) {
            Button(model.gateEnabled ? "Deaktivieren":"Aktivieren") { model.gate(model.gateEnabled ? "disable":"enable") }
            Button("Abbrechen",role:.cancel){}
        } message:{Text("Nur nach überprüftem Backup aktivieren. Bei nicht verfügbarer Keychain kann die App gesperrt bleiben.")}
    }
    private func start(_ server:Bool) {
        model.endpoint=nil;model.choose(server)
        guard let ep=model.endpoint else {return}
        do { coordinator=try WebCoordinator(model:model,endpoint:ep) } catch { model.error=error.localizedDescription;model.endpoint=nil }
    }
    private func checkedTransition(_ action:@escaping ()->Void) {
        guard let web=model.web else { action();return }
        if !model.ready { action();return }
        web.callAsyncJavaScript("if (typeof forgeStore !== 'undefined' && forgeStore.primary) { await forgeStore.flush(); } if (typeof ForgeNative !== 'undefined' && typeof ForgeNative.exporting === 'function' && ForgeNative.exporting()) throw new Error('Export wird übertragen'); if ((typeof documentBusy !== 'undefined' && documentBusy) || (typeof refreshing !== 'undefined' && refreshing) || (typeof securityBusy !== 'undefined' && securityBusy) || (typeof leadStatus === 'function' && leadStatus().dirty)) throw new Error('Offene Operation oder Leadership-Entwurf'); return true;",arguments:[:],in:nil,in:.page) { result in
            switch result { case .success: action();case .failure(let error):model.error="Speicherung nicht bestätigt: \(error.localizedDescription). Arbeitsstand sichern und offene Operationen abschließen." }
        }
    }
    private func reload() { checkedTransition { model.ready=false; model.web?.reload() } }
    private func leave() { checkedTransition { coordinator=nil; model.web=nil;model.endpoint=nil;model.ready=false } }
}

struct AuthView: View {
    let request:AuthRequest; let close:()->Void
    @State private var user=""; @State private var password=""
    var body: some View {
        VStack(alignment:.leading,spacing:14) {
            Text("FORGE-Serveranmeldung").font(.headline)
            Text(request.realm).font(.caption)
            TextField("Benutzer",text:$user).textFieldStyle(.roundedBorder)
            SecureField("Passwort",text:$password).textFieldStyle(.roundedBorder)
            HStack { Button("Abbrechen") { request.completion(.cancelAuthenticationChallenge,nil);close() }; Spacer(); Button("Anmelden") { request.completion(.useCredential,URLCredential(user:user,password:password,persistence:.forSession));password="";close() }.buttonStyle(.borderedProminent) }
        }.padding(24).frame(minWidth:280,idealWidth:400)
    }
}
struct PromptView: View {
    let request:WebPrompt; let close:()->Void
    @State private var text=""
    var body: some View {
        VStack(alignment:.leading,spacing:14) {
            Text("FORGE-Anwendung").font(.headline)
            ScrollView { Text(request.message).frame(maxWidth:.infinity,alignment:.leading) }.frame(maxHeight:300)
            if request.kind=="input" { TextField("Eingabe",text:$text).textFieldStyle(.roundedBorder) }
            HStack { if request.kind != "alert" { Button("Abbrechen") {request.complete(nil);close()} };Spacer();Button("OK") {request.complete(request.kind=="input" ? text:"");close()}.buttonStyle(.borderedProminent) }
        }.padding(24).frame(minWidth:280,idealWidth:440).onAppear { text=request.initial }
    }
}
struct ExportView: View {
    let request:ExportRequest
    @Environment(\.dismiss) private var dismiss
    @State private var saving=false
    @State private var working=false
    @State private var saved=false
    @State private var shareURL:URL?
    @State private var error:String?
    var body: some View {
        VStack(alignment:.leading,spacing:15) {
            Text("Dateiexport freigeben").font(.headline)
            Text(request.name).font(.body.bold())
            Text("\(request.file.size) Bytes. Datei kann vertrauliche Klartextdaten enthalten. Wähle bewusst Ziel und Empfänger.").foregroundStyle(.secondary)
            Button("In Dateien sichern …") {save()}.buttonStyle(.borderedProminent).disabled(working)
            if let shareURL {ShareLink(item:shareURL) {Label("Teilen …",systemImage:"square.and.arrow.up")}}
            else {Button("Für Teilen vorbereiten") {prepareShare()}.disabled(working)}
            if working {ProgressView("Datei wird vorbereitet …")}
            if saved {Text("Datei gespeichert.").foregroundStyle(.secondary)}
            if let error {Text(error).foregroundStyle(.red)}
            Button("Schließen") {dismiss()}.disabled(working)
        }.padding(24).frame(minWidth:280,idealWidth:440)
        #if os(iOS)
        .sheet(isPresented:$saving,onDismiss:{working=false}) {
            NativeExportPicker(url:request.file.url) {result in
                saving=false;working=false
                switch result {case .success(let url):if url != nil {saved=true};case .failure(let problem):error=problem.localizedDescription}
            }
        }
        #endif
    }
    private func save() {
        error=nil;working=true
        #if os(macOS)
        let panel=NSSavePanel();panel.nameFieldStringValue=request.name;panel.canCreateDirectories=true
        panel.begin {response in
            guard response == .OK,let destination=panel.url else {working=false;return}
            let file=request.file
            DispatchQueue.global(qos:.userInitiated).async {
                let access=destination.startAccessingSecurityScopedResource()
                defer{if access {destination.stopAccessingSecurityScopedResource()}}
                do {try file.saveCopy(to:destination);DispatchQueue.main.async {saved=true;working=false}}
                catch {DispatchQueue.main.async {self.error=error.localizedDescription;working=false}}
            }
        }
        #else
        saving=true
        #endif
    }
    private func prepareShare() {
        working=true;error=nil;let file=request.file
        DispatchQueue.global(qos:.userInitiated).async {
            var created:URL?
            do {
                let root=FileManager.default.temporaryDirectory.appendingPathComponent("FORGE-Share",isDirectory:true)
                try FileManager.default.createDirectory(at:root,withIntermediateDirectories:true,attributes:[.posixPermissions:0o700])
                for old in (try? FileManager.default.contentsOfDirectory(at:root,includingPropertiesForKeys:[.creationDateKey])) ?? [] {
                    if let stamp=try? old.resourceValues(forKeys:[.creationDateKey]).creationDate,Date().timeIntervalSince(stamp)>86400 {try? FileManager.default.removeItem(at:old)}
                }
                let folder=root.appendingPathComponent(UUID().uuidString,isDirectory:true);created=folder
                try FileManager.default.createDirectory(at:folder,withIntermediateDirectories:false,attributes:[.posixPermissions:0o700])
                let target=folder.appendingPathComponent(file.name)
                try FileManager.default.copyItem(at:file.url,to:target)
                try FileManager.default.setAttributes([.posixPermissions:0o600],ofItemAtPath:target.path)
                guard try NativeExportFile.hash(target)==file.sha256 else {throw StoreError("Export-Prüfsumme stimmt nicht")}
                #if os(iOS)
                try FileManager.default.setAttributes([.protectionKey:FileProtectionType.complete],ofItemAtPath:target.path)
                #endif
                DispatchQueue.main.async {shareURL=target;working=false}
            } catch {
                if let created {try? FileManager.default.removeItem(at:created)}
                DispatchQueue.main.async {self.error=error.localizedDescription;working=false}
            }
        }
    }
}
#if os(iOS)
struct NativeExportPicker:UIViewControllerRepresentable {
    let url:URL
    let complete:(Result<URL?,Error>)->Void
    func makeCoordinator()->Coordinator {Coordinator(complete)}
    func makeUIViewController(context:Context)->UIDocumentPickerViewController {
        let picker=UIDocumentPickerViewController(forExporting:[url],asCopy:true);picker.delegate=context.coordinator;return picker
    }
    func updateUIViewController(_ controller:UIDocumentPickerViewController,context:Context) {}
    final class Coordinator:NSObject,UIDocumentPickerDelegate {
        let complete:(Result<URL?,Error>)->Void
        init(_ complete:@escaping(Result<URL?,Error>)->Void){self.complete=complete}
        func documentPicker(_ controller:UIDocumentPickerViewController,didPickDocumentsAt urls:[URL]) {complete(.success(urls.first))}
        func documentPickerWasCancelled(_ controller:UIDocumentPickerViewController) {complete(.success(nil))}
    }
}
#endif

import Foundation
import WebKit
import SwiftUI

struct ExportRequest: Identifiable { let id = UUID(); let file:NativeExportFile; var name:String {file.name} }
struct ExportProgress {let received:Int;let total:Int}
struct AuthRequest: Identifiable { let id = UUID(); let realm: String; let completion: (URLSession.AuthChallengeDisposition, URLCredential?) -> Void }
struct WebPrompt: Identifiable { let id = UUID(); let message: String; let kind: String; let initial: String; let complete: (String?) -> Void }

final class HostModel: ObservableObject {
    @Published var locked = DeviceGate.enabled
    @Published var gateEnabled = DeviceGate.enabled
    @Published var gateBusy = false
    @Published var error: String?
    @Published var exportRequest: ExportRequest?
    @Published var exportProgress: ExportProgress?
    weak var exportOwner:WebCoordinator?
    @Published var authRequest: AuthRequest?
    @Published var prompt: WebPrompt?
    @Published var ready = false
    @Published var connectionText = UserDefaults.standard.string(forKey: "forge.endpoint") ?? ""
    @Published var endpoint: Endpoint?
    var web: WKWebView?
    func choose(_ connected: Bool) {
        do {
            let ep: Endpoint
            if connected { ep = try Endpoint.connected(connectionText) }
            else { guard let url = Bundle.main.url(forResource:"FORGE",withExtension:"html") else { throw StoreError("HTML-Ressource fehlt") }; ep = Endpoint(url:url,server:false) }
            ready = false; endpoint = ep
            if connected { UserDefaults.standard.set(connectionText,forKey:"forge.endpoint") }
        } catch { self.error = error.localizedDescription }
    }
    func gate(_ operation: String) {
        guard !gateBusy else { return }; gateBusy = true
        DispatchQueue.global(qos:.userInitiated).async { [weak self] in
            var problem: String?
            do { switch operation { case "enable":try DeviceGate.enable();try DeviceGate.authenticate();case "disable":try DeviceGate.disable();default:try DeviceGate.authenticate() } } catch { problem=error.localizedDescription }
            DispatchQueue.main.async {
                guard let self else { return }; self.gateEnabled=DeviceGate.enabled;self.gateBusy=false
                if let problem { self.error=problem;if self.gateEnabled { self.locked=true } } else { self.locked=false }
            }
        }
    }
    func lock() {
        guard gateEnabled else { return }; locked=true
        exportOwner?.cancelNativeExport()
        exportRequest=nil
        if let authRequest { authRequest.completion(.cancelAuthenticationChallenge,nil); self.authRequest=nil }
        if let prompt { prompt.complete(nil); self.prompt=nil }
    }
}

final class WebCoordinator: NSObject, WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandlerWithReply {
    weak var model: HostModel?
    let endpoint: Endpoint
    let queue = DispatchQueue(label:"local.forge.native.sqlite")
    private var store: NativeStore?
    private var exporter:NativeExport?
    private var exportEpoch=UUID()
    private var exportCallBusy=false
    private var exportSession:String?
    private let dbURL: URL
    init(model: HostModel, endpoint: Endpoint) throws {
        self.model=model; self.endpoint=endpoint
        let dir=try FileManager.default.url(for:.applicationSupportDirectory,in:.userDomainMask,appropriateFor:nil,create:true).appendingPathComponent("FORGE-Native",isDirectory:true)
        try FileManager.default.createDirectory(at:dir,withIntermediateDirectories:true,attributes:[.posixPermissions:0o700])
        #if os(iOS)
        try FileManager.default.setAttributes([.protectionKey: FileProtectionType.completeUntilFirstUserAuthentication],ofItemAtPath:dir.path)
        #endif
        dbURL=dir.appendingPathComponent("primary.sqlite")
        super.init()
        model.exportOwner=self
    }
    func makeView() -> WKWebView {
        let c=WKWebViewConfiguration(); c.websiteDataStore = .default()
        c.preferences.javaScriptCanOpenWindowsAutomatically=false
        let uc=c.userContentController
        uc.addScriptMessageHandler(self,contentWorld:.page,name:"forgeNative")
        uc.addUserScript(WKUserScript(source:"Object.defineProperty(window,'FORGE_NATIVE_HOST',{value:1,writable:false,configurable:false});",injectionTime:.atDocumentStart,forMainFrameOnly:true))
        let w=WKWebView(frame:.zero,configuration:c); w.navigationDelegate=self; w.uiDelegate=self
        #if os(iOS)
        w.allowsBackForwardNavigationGestures=false
        #endif
        if endpoint.server { w.load(URLRequest(url:endpoint.url,cachePolicy:.reloadRevalidatingCacheData)) }
        else { w.loadFileURL(endpoint.url,allowingReadAccessTo:endpoint.url.deletingLastPathComponent()) }
        model?.web=w; return w
    }
    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage, replyHandler: @escaping (Any?, String?) -> Void) {
        guard message.name=="forgeNative", message.frameInfo.isMainFrame, endpoint.permits(message.frameInfo.request.url),
              let body=message.body as? [String:Any], let op=body["op"] as? String else { replyHandler(nil,"Native Bridge: Herkunft oder Anfrage nicht erlaubt");return }
        if op=="hello" { guard Set(body.keys)==["op"] else { replyHandler(nil,"Ungültiger Handshake");return };replyHandler(1,nil);return }
        if ["export","exportInfo","exportBegin","exportPart","exportFinish","exportCancel"].contains(op) {
            guard model?.locked==false,model?.exportOwner===self else {replyHandler(nil,"Export gesperrt");return}
            if op=="exportCancel" {
                guard Set(body.keys)==["op","id"],let id=body["id"] as? String,id==exportSession else {replyHandler(nil,"Unbekannter Export");return}
                cancelNativeExport();replyHandler(["cancelled":true],nil);return
            }
            guard model?.exportRequest==nil,!exportCallBusy else {replyHandler(nil,"Ein Export ist bereits geöffnet oder beschäftigt");return}
            if (op=="exportBegin" || op=="export"),model?.exportProgress==nil {exportSession=nil}
            exportCallBusy=true
            let epoch=exportEpoch
            queue.async { [self] in
                do {
                    if exporter==nil {exporter=try NativeExport()}
                    let result=try exporter!.request(body),progress=exporter!.progress
                    DispatchQueue.main.async { [self] in
                        guard epoch==exportEpoch,model?.locked==false,model?.exportOwner===self else {replyHandler(nil,"Export abgebrochen");return}
                        exportCallBusy=false
                        model?.exportProgress=progress.map{ExportProgress(received:$0.received,total:$0.total)}
                        if op=="exportBegin" {exportSession=result.wire["id"] as? String}
                        if let file=result.file {exportSession=file.id;model?.exportRequest=ExportRequest(file:file)}
                        replyHandler(op=="export" ? true:result.wire,nil)
                    }
                } catch {
                    let progress=exporter?.progress
                    DispatchQueue.main.async { [self] in
                        if epoch==exportEpoch,model?.exportOwner===self {exportCallBusy=false;if progress==nil {exportSession=nil};model?.exportProgress=progress.map{ExportProgress(received:$0.received,total:$0.total)}}
                        replyHandler(nil,error.localizedDescription)
                    }
                }
            };return
        }
        guard ["getMany","casMany"].contains(op) else { replyHandler(nil,"Operation nicht freigegeben");return }
        queue.async { [self] in
            do {
                if store==nil { store=try NativeStore(url:dbURL,scope:endpoint.scope,server:endpoint.server) }
                let result=try store!.request(body)
                DispatchQueue.main.async { replyHandler(result,nil) }
            } catch { DispatchQueue.main.async { replyHandler(nil,error.localizedDescription) } }
        }
    }
    static func safeName(_ name:String)->String? {
        NativeExport.safeName(name)
    }
    func cancelNativeExport() {
        exportEpoch=UUID()
        exportCallBusy=false;exportSession=nil
        if model?.exportOwner===self {model?.exportProgress=nil;model?.exportRequest=nil}
        queue.async { [self] in exporter?.cancel() }
    }
    func webView(_ webView:WKWebView,didStartProvisionalNavigation navigation:WKNavigation!) {cancelNativeExport();model?.ready=false}
    func webView(_ webView:WKWebView,decidePolicyFor navigationAction:WKNavigationAction,decisionHandler:@escaping (WKNavigationActionPolicy)->Void) {
        guard let target=navigationAction.targetFrame else { decisionHandler(.cancel);return }
        if target.isMainFrame { decisionHandler(endpoint.permits(navigationAction.request.url) ? .allow:.cancel) }
        else { let u=navigationAction.request.url?.absoluteString ?? "";decisionHandler((u=="about:blank"||u=="about:srcdoc") ? .allow:.cancel) }
    }
    func webView(_ webView:WKWebView,decidePolicyFor navigationResponse:WKNavigationResponse,decisionHandler:@escaping (WKNavigationResponsePolicy)->Void) {
        if navigationResponse.isForMainFrame { decisionHandler(endpoint.permits(navigationResponse.response.url) && navigationResponse.canShowMIMEType ? .allow:.cancel) }
        else { decisionHandler(.allow) }
    }
    func webView(_ webView:WKWebView,didFinish navigation:WKNavigation!) {
        guard endpoint.permits(webView.url) else { return }
        webView.evaluateJavaScript("window.FORGE_NATIVE_RUNTIME_VERSION === 1") { [weak self] result,error in
            if (result as? Bool)==true { self?.model?.ready=true }
            else { self?.model?.ready=false;self?.model?.error="Server liefert keine FORGE-3.0-Runtime. Bitte richtigen Server starten." }
        }
    }
    func webView(_ webView:WKWebView,didFailProvisionalNavigation navigation:WKNavigation!,withError error:Error) { model?.ready=false;model?.error=error.localizedDescription }
    func webView(_ webView:WKWebView,didFail navigation:WKNavigation!,withError error:Error) { model?.ready=false;model?.error=error.localizedDescription }
    func webViewWebContentProcessDidTerminate(_ webView:WKWebView) {cancelNativeExport();model?.ready=false;model?.error="WebKit-Prozess beendet. Neu laden; nur bestätigte Speicherstände sind dauerhaft." }
    func webView(_ webView:WKWebView,didReceive challenge:URLAuthenticationChallenge,completionHandler:@escaping (URLSession.AuthChallengeDisposition,URLCredential?)->Void) {
        let space=challenge.protectionSpace
        if space.authenticationMethod==NSURLAuthenticationMethodServerTrust { completionHandler(.performDefaultHandling,nil);return }
        guard endpoint.server,space.authenticationMethod==NSURLAuthenticationMethodHTTPBasic,space.host.lowercased()==endpoint.url.host?.lowercased(),space.port==(endpoint.url.port ?? (endpoint.url.scheme=="https" ? 443:80)),space.protocol==endpoint.url.scheme,
              challenge.previousFailureCount<3,let model,model.authRequest==nil,!model.locked else { completionHandler(.cancelAuthenticationChallenge,nil);return }
        var called=false
        model.authRequest=AuthRequest(realm:space.realm ?? space.host,completion:{ disposition,credential in
            guard !called else { return };called=true;completionHandler(disposition,credential)
        })
    }
    // Existing FORGE prompts/confirmations require WKUIDelegate. Subframes can use dialogs, but never the native bridge directly.
    func webView(_ webView:WKWebView,runJavaScriptAlertPanelWithMessage message:String,initiatedByFrame frame:WKFrameInfo,completionHandler:@escaping ()->Void) { showPrompt(message,"alert","",{_ in completionHandler()}) }
    func webView(_ webView:WKWebView,runJavaScriptConfirmPanelWithMessage message:String,initiatedByFrame frame:WKFrameInfo,completionHandler:@escaping (Bool)->Void) { showPrompt(message,"confirm","",{ completionHandler($0 != nil) }) }
    func webView(_ webView:WKWebView,runJavaScriptTextInputPanelWithPrompt prompt:String,defaultText:String?,initiatedByFrame frame:WKFrameInfo,completionHandler:@escaping (String?)->Void) { showPrompt(prompt,"input",defaultText ?? "",completionHandler) }
    private func showPrompt(_ message:String,_ kind:String,_ initial:String,_ completion:@escaping (String?)->Void) {
        guard let model,!model.locked,model.prompt==nil else { completion(nil);return };var called=false
        model.prompt=WebPrompt(message:String(message.prefix(8000)),kind:kind,initial:String(initial.prefix(8000)),complete:{ value in
            guard !called else { return };called=true;completion(value)
        })
    }
    #if os(macOS)
    func webView(_ webView:WKWebView,runOpenPanelWith parameters:WKOpenPanelParameters,initiatedByFrame frame:WKFrameInfo,completionHandler:@escaping ([URL]?)->Void) {
        guard model?.locked==false else { completionHandler(nil);return }
        let panel=NSOpenPanel();panel.allowsMultipleSelection=parameters.allowsMultipleSelection;panel.canChooseDirectories=false;panel.canChooseFiles=true
        panel.begin { result in completionHandler(result == .OK ? panel.urls:nil) }
    }
    #endif
}

#if os(macOS)
import AppKit
struct NativeWebView:NSViewRepresentable {
    let coordinator: WebCoordinator
    func makeCoordinator()->WebCoordinator { coordinator }
    func makeNSView(context:Context)->WKWebView { coordinator.makeView() }
    func updateNSView(_ nsView:WKWebView,context:Context) {}
    static func dismantleNSView(_ view:WKWebView,coordinator:WebCoordinator) {coordinator.cancelNativeExport();view.configuration.userContentController.removeScriptMessageHandler(forName:"forgeNative",contentWorld:.page);view.stopLoading();view.navigationDelegate=nil;view.uiDelegate=nil }
}
#else
import UIKit
struct NativeWebView:UIViewRepresentable {
    let coordinator:WebCoordinator
    func makeCoordinator()->WebCoordinator { coordinator }
    func makeUIView(context:Context)->WKWebView { coordinator.makeView() }
    func updateUIView(_ uiView:WKWebView,context:Context) {}
    static func dismantleUIView(_ view:WKWebView,coordinator:WebCoordinator) {coordinator.cancelNativeExport();view.configuration.userContentController.removeScriptMessageHandler(forName:"forgeNative",contentWorld:.page);view.stopLoading();view.navigationDelegate=nil;view.uiDelegate=nil }
}
#endif

# FORGE Studio 2.8 — Apple Native Runtime

Historische Anleitung zu 2.8. Für den aktuellen Entwicklungsstand gelten die
Apple-Ergebnisse und Grenzen in `README.md` und `AppleRuntime/Tests/APPLE_ACCEPTANCE.md`:
96 MiB je nativer Speicherzeile mit Chunk-Aufteilung, 256 MiB je Speicherbatch
und 256 MiB je Dateiexport mit 1-MiB-Transferblöcken. Geräte-/Signierungsabnahme bleibt offen.

**Entwicklungsrelease / Source Preview. Kein geprüfter Apple-Build.** Das Paket enthält das vollständige FORGE 2.7-System mit einer optionalen SwiftUI-/WKWebView-Hülle, einer nativen SQLite-Primärschnittstelle und Geräteanmeldung. Die Apple-Quellen sind in dieser Umgebung nur syntaktisch geprüft; der plattformneutrale Swift-SQLite-Kern ist unter Linux tatsächlich kompiliert und getestet worden. Keine .app, .ipa, Signatur oder App-Store-Freigabe enthalten. Nicht mit produktiven oder vertraulichen Daten beginnen.

## 1. Schnellstart

### Browser / vorhandener Server (unverändert nutzbar)

- `FORGE_Studio_1.0.html` ist intern die aktuelle portable 2.8-HTML; der alte Name wird von Server und Regressionstests erwartet. Ohne Native-Host bleibt IndexedDB der Primärspeicher, sofern verfügbar. Die separat ausgelieferte HTML-Datei ist identisch.
- `python3 FORGE_NodeRED.py --auth` startet den Server auf dem Mac. Standardadresse `http://127.0.0.1:8765/?mode=sqlite`.
- Im privaten WLAN `python3 FORGE_NodeRED.py --lan <private IPv4 des Mac>` verwenden. HTTPS und Authentifizierung sind erforderlich; die vom Server erzeugte CA nach den bisherigen Anleitungen auf den Geräten vertrauenswürdig installieren. Nicht öffentlich exponieren. In iOS gegebenenfalls lokales Netzwerk und Zertifikatsvertrauen freigeben. Die Native-Hülle akzeptiert keine ungültigen TLS-Zertifikate und hat keinen Bypass.
- Node-RED und Ollama bleiben eigene Dienste auf dem Mac (siehe START_2.6.md / START_2.7.md und NODERED_START_HIER.md). Die Freigaben und optionalen Agenten- und KI-Gateways bleiben unverändert; keine Inferenz auf iPhone/iPad eingebaut.

### Apple-Quellprojekt öffnen

1. Auf einem Mac mit vollständigem Xcode (empfohlen Xcode 15 oder neuer mit passenden SDKs) ZIP entpacken. `AppleRuntime/FORGE.xcodeproj` öffnen. Das Projekt enthält zwei gemeinsame Schemes: `FORGE-macOS` und `FORGE-iOS` (für iPhone **und** iPad).
2. Für macOS Ziel „My Mac“, für iOS ein installiertes Simulatorziel auswählen. Für ein echtes iPhone/iPad unter Signing & Capabilities ein eigenes Team auswählen und bei Bedarf die Bundle Identifier `local.forge.studio.macos` / `local.forge.studio.ios` durch eigene eindeutige IDs ersetzen. Entwickler-/Gerätesignierung, ggf. Developer Mode und Provisioning sind erforderlich. Eine Änderung des Bundle Identifier schafft einen anderen App-Sandbox-/Keychain-Kontext.
3. Build und Run (⌘R). Mindestziele im Projekt: macOS 13 und iOS/iPadOS 16. Das sind **gewählte Deployment Targets**, keine bestätigte Kompatibilitätsmatrix. Es gibt keine externen Swift-Package-Abhängigkeiten, SQLite3 wird aus dem Apple-SDK gelinkt. Die Web-Module sind vollständig als Resource `FORGE.html` gebündelt. Die optionale bisherige SQL.js-Aktivierung im Browser kann zusätzliche Downloads benötigen.
4. Zuerst „Lokal öffnen“ mit Testdaten wählen. Danach Export, Wiederöffnung, Tresor und Dokumententresor prüfen. Erst danach „Verbinden“ mit dem eigenen Server. Die App verbindet sich nur mit der explizit eingegebenen Adresse; lokale und servergebundene Arbeitskopien sind getrennt.
5. Die Gerätesperre erst nach erfolgreich geprüften Backups aktivieren. Apple Keychain und LocalAuthentication benötigen eine geeignete signierte App und Gerätekonfiguration; Simulator und unsignierte Builds können anders reagieren.

Auf dem Mac kann `AppleRuntime/Tests/check_apple_build.sh` einen Compile-Check für beide Targets durchführen (ohne Signierung). Das Skript ist enthalten, aber hier **nicht ausgeführt**. Anschließend die Checkliste `AppleRuntime/Tests/APPLE_ACCEPTANCE.md` abarbeiten.

## 2. Architektur und Betriebsarten

| Ebene | Browserbetrieb | Native Runtime |
|---|---|---|
| Oberfläche | Portable HTML/JS | Dieselbe HTML in WKWebView; SwiftUI-Launcher, native Dialoge |
| Primärspeicher | IndexedDB (oder bisheriger expliziter Kompatibilitätsmodus) | SQLite `primary_rows` mit CAS, transaktional |
| Verschlüsselung | Optionaler FORGE-Tresor (AES-256-GCM) | Dieselbe JS-Tresorschicht vor SQLite; kein SQLCipher |
| Dokumentdateien | Separater verschlüsselter IndexedDB-Dateitresor | Unverändert separater WebKit-IndexedDB-Tresor |
| Sync | Advanced Sync / Delta / Outbox | Identische Web-Logik, im Servermodus native Speicherung der Outbox |
| KI / Agenten | Server-Gateway | Derselbe Server, keine native KI-Inferenz |
| Node-RED | Server-Gateway | Derselbe Server |

Der native Einzelplatzmodus lädt die gebündelte Datei aus der App und arbeitet ohne FORGE-Server. Der Servermodus lädt das startfähige HTML von der expliziten eigenen Serveradresse `/?mode=sqlite`. Er benutzt die vorhandenen relativen HTTP-API-Endpunkte und keine neue API. Ersteinrichtung und ein Kaltstart im Servermodus benötigen eine erreichbare Seite; die vorhandene PWA-Cache-Logik ist keine Garantie für einen WebKit-Offline-Neustart. Ist die Seite bereits geöffnet, kann die bestehende Offline-Outbox bei Netzverlust weiterarbeiten; dies wurde nur mit Chromium/Testtransport, nicht mit WebKit geprüft. Kein iOS-Hintergrunddienst, keine CloudKit-Synchronisation.

Die beiden Modi sind getrennte Kontexte. `Lokal öffnen` ist keine Offline-Ansicht des zuletzt verbundenen Servers. Auch verschiedene Server-URLs (IP, Hostname, Port, HTTPS/HTTP) ergeben getrennte native Kontexte. Ein Serverwechsel darf nicht als Datenmigration betrachtet werden.

Die bestehenden Projekte, Datenmodell-/Formel-/Dashboard-Designer, Application Factory, Knowledge Center, Document Vault, Mind, Intelligence und Agents bleiben derselbe HTML-Code. Platform-specific Einschränkungen siehe Abschnitt 8.

## 3. Native Speicherung und kontrollierte Bridge

`AppleRuntime/Sources/NativeStore.swift` verwendet die systemeigene SQLite-C-API. Die native Arbeitskopie liegt im App-Application-Support-Verzeichnis `FORGE-Native/primary.sqlite`, im Sandbox-Kontext der App. Sie ist **nicht** die relationale Serverdatei `FORGE.sqlite`. Das Schema ist bewusst ein Snapshot-Repository, keine native Neuschreibung der FORGE-Fachlogik:

```sql
CREATE TABLE IF NOT EXISTS primary_rows (
  scope TEXT NOT NULL, key TEXT NOT NULL,
  rev INTEGER NOT NULL CHECK(rev>=0), raw BLOB,
  PRIMARY KEY(scope,key)
) WITHOUT ROWID;
```

Jede Zeile bewahrt Schlüssel, Revision und den exakten UTF-8-Rohstand. `null`, leere Zeichenkette und nicht vorhandene Zeile sind unterschiedlich. `BEGIN IMMEDIATE` + CAS prüft alle erwarteten Zeilen vor atomarem Schreiben. Parameterbindung statt dynamischem SQL, `synchronous=FULL`, DELETE-Journal, `secure_delete=ON`, Busy-Timeout. Diese Einstellungen sind keine vollständige Verschlüsselung oder forensische Löschgarantie. SQLite-Fehler werden zurückgegeben; der bestehende FORGE-Primärspeicher sperrt weitere Änderungen bei Fehlern und bietet Rohstandexport an. Eine nicht bestätigte RAM-Änderung kann bei App-Absturz verloren gehen.

`native-bridge.js` verwendet `WKScriptMessageHandlerWithReply`. Der Wrapper injiziert einen Hostmarker zur Laufzeit; außerhalb der App wird die normale IndexedDB-Implementierung verwendet. Ein fehlender nativer Handler im Native-Modus führt zu Fehler statt automatischem LocalStorage-Fallback. Keine Übernahme früherer Safari- oder WKWebView-Altbestände. Die Native-Bridge erlaubt folgende JSON-Operationen:

| Operation | Felder | Ergebnis |
|---|---|---|
| `hello` | `op` | Protokollversion 1 |
| `getMany` | `op`, `keys` | Zeilen oder `null` für fehlende Zeilen |
| `casMany` | `op`, `changes[{key,expected,next}]` | atomare Erfolgsbestätigung oder Fehler; `next:null` = nur prüfen |
| `export` | `op`, `name`, `data` (Base64) | Exportentwurf im nativen Dialog, keine automatische Speicherung |

Erlaubt sind nur die Primärschlüssel `forge.studio.v1`, `forge.studio.sqlite.v2` (lokal) bzw. `forge.shared.offline.v4` (Server) sowie Meta-, Audit- und Archive-Zeilen des passenden FORGE-Tresors. Je höchstens 8 Zeilen/Schlüssel pro Batch, max. 32 MiB pro Rohdatenzeile und 128 MiB erwartete plus neue Rohdaten pro Schreibbatch. Bestehende Browsergrenzen bleiben zusätzlich bestehen. Große Recovery-Archive können die native Grenze früher erreichen; Fehler wird gemeldet, keine Daten werden still abgeschnitten. Revisionsnummern müssen nichtnegativ und JS-sicher sein, neue Zeile Revision 0, bestehende Zeile Revision +1.

Die native Hülle akzeptiert nur die eigene gebündelte Startdatei oder den exakt normalisierten, durch den Benutzer konfigurierten Start-URL (HTTPS; HTTP nur 127.0.0.1/localhost). Hauptframe und Dokument-URL werden bei Bridge-Aufrufen geprüft; fremde Hauptnavigation und neue Fenster werden blockiert. Das Leadership-srcdoc darf weiterhin über die bestehende Elternschnittstelle arbeiten; sein Export wird im Native-Modus an den zentralen Export weitergeleitet. Kein beliebiges SQL, Shell, Dateipfade oder native Netzwerkoperationen werden der JS-Bridge angeboten. HTTP Basic Auth wird für den eigenen Host/Port abgefragt und nur als Sitzungscredential übergeben; TLS-Trust verwendet die Systementscheidung.

**Vertrauensgrenze:** Der Servermodus vertraut dem JavaScript des eigenen FORGE-Servers einschließlich gleicher Herkunft und bestehender Skripte; diese können native Primärzeilen lesen oder ändern. Main-frame-Prüfung ist kein Schutz gegen XSS oder same-origin-Code. Navigationseinschränkung ist keine Netzwerk-Firewall für Web-Ressourcen. Nur eigene, unveränderte vertrauenswürdige FORGE-Seite betreiben; kein fremdes Webseiten-Browsing. Der Marker und die Protokollversion sind keine Authentifizierung. Die Apple-Bridge selbst wurde nicht auf WebKit ausgeführt.

## 4. Keychain und optionale Geräteanmeldung

`DeviceGate.swift` legt ein zufälliges 32-Byte-Token in Apple Keychain ab; Zugriffskontrolle `.userPresence`, `kSecAttrAccessibleWhenUnlockedThisDeviceOnly`, unter macOS Data Protection Keychain. Das Token wird beim Entsperren über einen `LAContext` abgefragt; Face ID, Touch ID oder Geräteanmeldung/-code, sofern unterstützt, können benutzt werden. Die Aktivierungsmarkierung liegt in UserDefaults. Die App fordert bei aktivierter Funktion beim Start und nach Hintergrundwechsel bzw. manuellem Sperren eine neue Geräteanmeldung an. Es wird kein FORGE-Tresorpasswort und kein Serverpasswort von dieser Funktion im Keychain gespeichert. Das Token ist **kein** Datenbankschlüssel.

Die Gerätesperre ist eine UI-/Zugriffshürde, keine kryptografische Workspace-Sperre: bei laufendem WebView bleibt dessen Inhalt im RAM, bestehende Speicher-/Sync-Operationen können weiterlaufen. Mehrfenster-/App-Switcher-Datenschutz, biometrische Fallbacks, Keychain-Entitlements und Sperrverhalten sind ungetestet. Die bestehende FORGE-Workspace-Sperre mit Passwort bleibt separat. Aktivierung der beiden Funktionen ist optional. Ohne FORGE-Tresor liegen Primärdaten im nativen SQLite im Klartext. Alte Klartextseiten, Backups und temporäre Dateien können trotz Löschmechanismen verbleiben. Server-SQLite einschließlich Journal, Binärdateien und Agentenaufträge bleibt unverschlüsselt. Nutze OS-Geräteverschlüsselung/FileVault zusätzlich, ohne dies mit SQLCipher oder E2E zu verwechseln.

Bei nicht verfügbarer Keychain wird keine neue Sperre erfolgreich aktiviert. Bei einem bereits aktivierten Gate und nicht verfügbarer Authentifizierung bleibt die UI gesperrt. Vor Aktivierung separate geprüfte Backups erstellen. Kein automatisches Zurücksetzen, keine Löschung der Daten. Bei Aussperrung aus einem vorhandenen gesicherten FORGE-Datenbestand auf Server/Backup zurückgreifen; vor Entfernen oder Neuinstallation der App sämtliche erreichbaren Daten sichern. Das Ändern der Bundle-ID/Neuinstallation kann Sandbox und Keychain-Zugriff verändern.

## 5. Dateisystem, Exporte und Share Sheet

Die bestehende HTML-Dateiauswahl wird beibehalten. Unter macOS wird WKWebView an ein `NSOpenPanel` angebunden (user-selected read/write entitlement); unter iOS/iPadOS soll der WebKit-System-Dateiauswahldialog verwendet werden. Diese Apple-UI-Pfade sind nicht praktisch getestet.

FORGE-Exporte laufen im Native-Modus über die native Bridge, maximal 32 MiB je Export. Ein nativer Dialog zeigt Dateiname und Größe, und du entscheidest zwischen SwiftUI `fileExporter` und `ShareLink`. Die Share-Datei wird erst auf explizite Vorbereitung in einem zufälligen temporären Unterordner erzeugt; eine spätere Exportvorbereitung räumt Dateien älter als 24 Stunden nach Möglichkeit auf. OS und Empfänger können Kopien behalten. Kein automatischer Upload und keine garantierte sofortige Löschung. Vertrauliche Klartext-Exporte vermeiden. Beliebige Pfade, Downloads externer Webseiten und automatische Freigabe sind nicht erlaubt. Das integrierte Leadership-Modul nutzt den zentralen Export auch für seine JSON/Markdown/PPTX-Dateien; Apple-spezifische Dateioperationen müssen praktisch geprüft werden.

Das separate Datei-Backup kann größer als 32 MiB werden. Dann im vertrauenswürdigen Browser-/Serverkontext sichern (bei rein lokalen nativen Dateien zunächst kleinere Testbestände verwenden; kein stiller Export-Fallback). Die native SQLite-Arbeitskopie ist nicht als importierbare Server-SQLite-Datei gedacht. Alte HTML-Funktionalität und portable Exporte werden im Browser weiter genutzt.

## 6. Migration / Recovery

1. Vor Upgrade aus 2.7 alle Geräte synchronisieren und unbestätigte Offline-Änderungen exportieren. Separates verschlüsseltes Workspace- und Dateitresor-Backup erzeugen und Rücklesbarkeit prüfen. Serverseitig konsistenten vollständigen SQLite-Snapshot erstellen (enthält Agentenjobs, Dokumente, Journal); Konfigurationen/Token/Zertifikate separat sicher aufbewahren. Stoppe den alten Server, installiere 2.8 in neuen Ordner, übernimm konsistenten Datenbestand gemäß START_2.7.md und Vorgängerhandbüchern. Nicht gleichzeitig JSON importieren und SQLite ersetzen. Alte Tabs schließen.
2. Serverseitig keine neue Schema-Migration durch 2.8: die bisherigen 2.7-APIs und SQLite-Daten bleiben unverändert. Native SQLite legt eine zusätzliche lokale Datenbank im App-Container an. Erster Serverstart der Native-App lädt den Serverstand, wenn keine native Kopie existiert. Der Server muss die aktuelle 2.8-HTML liefern.
3. Für rein lokale Browser-Daten: Browser-JSON-Backup (vorzugsweise verschlüsselt) in die Native-App über die vorhandene geprüfte Importfunktion importieren. Der Import ersetzt den Workspace und muss bestätigt werden. Dokumentdateien zusätzlich über das separate verschlüsselte Dateibackup übertragen; Wiki-/Dokumentenmetadaten allein enthalten keine Dateien. Kein automatischer Safari-Speicherzugriff. Browser-/App-Kontexte bleiben getrennt, bis du sie ausdrücklich über den Server verbindest.
4. Vor Moduswechsel/Reload versucht die native Hülle, die FORGE-Schreibwarteschlange zu leeren und offene Sync-/Dateioperationen/Leadership-Entwürfe zu erkennen. Keine Garantie für nicht eingereichte Formularentwürfe oder OS-Abbruch. Erst nach sichtbarer Bestätigung schließen und Backup prüfen. Bei CAS-Konflikt ist Rohstandexport verfügbar; anschließend gespeicherten Stand bewusst erneut öffnen. Keine automatische Übernahme veralteter Daten.
5. Native Datei `primary.sqlite` nur bei gestoppter App als zusätzliche Kopie sichern; sie enthält keine separaten WebKit-Dateidaten. Verschlüsselter Tresor-Rohstand kann weiterhin über vorhandenes `recover_vault.py` (Python/Node) entschlüsselt werden. Passwörter nicht im selben Ordner speichern. Server-Restore, Audit/Change Journal und Wiederholschutz sind wie zuvor; ggf. externe Agenten-/Node-RED-Wirkung manuell abgleichen.

## 7. Quellcode und Tests

```
AppleRuntime/
  FORGE.xcodeproj/                 Zwei Xcode-Targets und Shared Schemes
  Info.plist, macOS.entitlements   Berechtigungen, LAN, Face ID, Sandbox
  Sources/FORGEApp.swift           SwiftUI-Launcher, Dialoge, Dateiexport, ShareLink
  Sources/WebHost.swift            WKWebView, JS-Bridge, Navigation, Basic Auth
  Sources/Endpoint.swift           Validierte Start-URLs und Scope
  Sources/NativeStore.swift        Native SQLite-CAS-Schnittstelle
  Sources/DeviceGate.swift         Keychain / LocalAuthentication
  Resources/FORGE.html             Byte-identische Haupt-HTML
  Tests/NativeStoreTests.swift     Kompilierter SQLite-Kern / Test-RPC
  Tests/test_native_vault.js        Node WebCrypto + echtes Swift-SQLite
  Tests/test_native_ui.py           Chromium + echtes Swift-SQLite, WK/HTTP simuliert
  Tests/run_native_tests.py         Drei reproduzierbare Testsuiten
  Tests/check_apple_build.sh        Unausgeführter Apple-Compile-Check
  Tests/APPLE_ACCEPTANCE.md         Offene Akzeptanztests
  generate_project.py              Reproduzierbarer Projektgenerator
```

`python3 run_tests.py`: 42 bestehende Web-/Server-Testsuiten. `python3 AppleRuntime/Tests/run_native_tests.py`: drei zusätzliche Testsuiten; Swift, libsqlite3, Node.js, Python, Playwright/Chromium nötig. Unter Linux wird das mitgelieferte Modul-Mapping für `/usr/include/sqlite3.h` verwendet; auf macOS das SDK-Modul. Die Browser-Tests benötigen Playwright und Chromium (`FORGE_CHROMIUM` optional setzen). Testdaten in temporären Verzeichnissen; keine echten Produktivdaten verwenden.

Getestet: tatsächliches Swift/SQLite unter Linux, CAS-Batches, konkurrierende Schreibzugriffe, Wiederöffnung, Byte-Genauigkeit, Scope-Trennung, verbotene Operationen und URL-Allowlist; WebCrypto unter Node.js mit nativem SQLite-Backend inklusive Passwortrotation und verschlüsselter Outbox; Chromium-HTML via simuliertem WK-Reply-Transport zu echtem Swift/SQLite mit Export, Reopen, Konfliktbehandlung und simuliertem HTTP-Abgleich. Zusätzlich Syntaxparser für alle Swift-Quellen und plist/pbxproj-Lint. Siehe `TESTERGEBNISSE_2.8.txt`.

## 8. Was noch nicht nachgewiesen oder nicht umgesetzt ist

- **Kein Apple-SDK, Xcode-Build, Link, Signierung, Simulator oder Apple-Gerät in dieser Umgebung.** SwiftUI, WebKit-Delegate-Signaturen, Keychain, Face ID/Touch ID, NSOpenPanel, Files, ShareLink, Plattform-Entitlements, Basic Auth, ATS, LAN/TLS, App-Lifecycle und echte WKWebView-Speicherung sind deshalb nicht praktisch verifiziert. Selbst ein erfolgreicher Swift-Syntaxcheck ersetzt keinen Apple-Compiler-Build.
- Native Primär-DB speichert Workspace-Snapshots, keine neue relationale Fachmodell-Datenbank. Nicht alle Inhalte liegen nativ in SQLite: Dokumentbinärdaten bleiben im verschlüsselten WebKit-IndexedDB-Tresor, KI-/Agentenjobs am Server. Lokale SQL.js-Funktionen sind weiter optional.
- Offline-Kaltstart im verbundenen Servermodus nicht garantiert; kein native Hintergrund-Sync oder CloudKit; keine automatische Migration von Safari, keine automatische iCloud-Dateifreigabe, kein systemweiter Share-Sheet-Import (ShareLink ist Export). Externe Navigation im Wrapper ist eingeschränkt.
- Maximal 32 MiB pro nativer Export/Zeile, 128 MiB pro Batch. Dateitresor-Backup kann die Exportgrenze überschreiten. Große, rein lokale native Dokumentarchive erst nach geeigneten Exporttests verwenden.
- Echte IndexedDB-, Safari/PWA-, Ollama- und Node-RED-Tests sowie ein unabhängiges Sicherheits-/Datenschutz-Audit bleiben offen. Apple UI-Sperre ist kein cryptographic gate; sichere Datenhaltung separat aktivieren. Keine vollständige Ende-zu-Ende-Verschlüsselung und keine Produktionsfreigabe.

## 9. API-Referenzen für den Apple-Teil

Apple WebKit `WKScriptMessageHandlerWithReply`: https://developer.apple.com/documentation/webkit/wkscriptmessagehandlerwithreply
Apple `WKUserContentController`: https://developer.apple.com/documentation/webkit/wkusercontentcontroller
Apple `callAsyncJavaScript`: https://developer.apple.com/documentation/webkit/wkwebview/callasyncjavascript(_:arguments:in:contentworld:)

Die Dokumentation beschreibt die verwendeten Schnittstellen; sie ersetzt keinen Build auf macOS. Vor produktivem Einsatz sämtliche Akzeptanztests ausführen und eine Sicherheitsprüfung durchführen.

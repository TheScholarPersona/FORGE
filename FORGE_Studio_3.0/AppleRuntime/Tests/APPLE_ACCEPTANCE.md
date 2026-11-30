# Apple-Akzeptanztest — automatisierte Teilabnahme

Stand 29.11.2026: `APPLE_ACCEPTANCE_RESULT.json`, `NATIVE_CAPACITY_RESULT.json`
und `NATIVE_EXPORT_RESULT.json`
dokumentieren die automatisierten Ergebnisse. Dies ist keine Geräte-/Signierungsfreigabe.

| Prüfung | Ergebnis |
| --- | --- |
| macOS Debug kompilieren, Signierung deaktiviert | PASS, Xcode 27.2 |
| iOS-Simulator Debug kompilieren, Signierung deaktiviert | PASS, Xcode 27.2 |
| Swift/SQLite, atomare CAS-Transaktionen und Scope-/Pfadprüfung | PASS |
| Node-WebCrypto mit echter Swift-/SQLite-Bridge, Tresor/Rekey/Recovery | PASS |
| Großer Bestand, tatsächliche native Zeilengrenze und Fehler-Neustart | PASS, Chunk-Migration/Rekey/Neustart/Recovery |
| Großer Dateiexport, echter Swift-Dateipfad, unabhängige Recovery | PASS, ca. 75,4 MiB in 76 Blöcken; WK-Transport simuliert |
| Chromium-Oberfläche mit echter Swift-/SQLite-Bridge | PASS; simulierte WK-Bridge und simuliertes Server-HTTP |
| Tatsächliches WKWebView-/App-Laufzeitverhalten | NICHT AUSGEFÜHRT |
| Signierung, Keychain-/Biometrie-Verhalten, physische Geräte | NICHT AUSGEFÜHRT |

Kompilierfehler behoben: Der Callback-Aufruf von `callAsyncJavaScript` in
`FORGEApp.swift` benötigt das Parameterlabel `in:` für die Content World;
`contentWorld:` wählte die Async-Überladung und führte zu einem Compilerfehler.

Kapazität: 25.000 Datensätze mit zehn Feldern und 1.000 Notizen. Die frühere
Ablehnung großer Serverwerte ist in `NATIVE_CAPACITY_BEFORE_CHUNKS.json` erhalten.
Der aktuelle Test speichert das verschlüsselte Server-Envelope (39.513.281 Bytes)
und die vollständige verschlüsselte Outbox (79.027.117 Bytes) erfolgreich. Die
Outbox belegt 76 Blöcke mit jeweils höchstens 1.048.576 Bytes. Passwortwechsel,
Neustart, unveränderte Änderungs-ID und unabhängige Recovery des vollständigen
Envelopes bestehen; SQLite-Integrität und Fremdschlüsselprüfung sind fehlerfrei.

Physisches Format: Inline-Zeilen bis 32 MiB bleiben unverändert, größere Werte
werden mit Kopfdatensatz, Generation und SHA-256 atomar in 1-MiB-Blöcken abgelegt.
Alle Änderungen eines CAS-Batches einschließlich Bereinigung alter Blöcke liegen
in derselben Transaktion. Die logische Grenze beträgt jetzt 96 MiB pro Wert und
256 MiB je Batch (erwartete plus neue Werte); es werden keine größeren Einzel-BLOBs
statt der Aufteilung verwendet. Chunk-Lesen und Mehrfachlesen sind konsistent.
Alte Binärdateien brechen an der Markierung ab, statt Ersatzdaten anzulegen.

Zusätzliche Swift-Tests prüfen echte Legacy-Inline-Daten, Unicode über Blockgrenzen,
SHA-256 bei gleich großer Beschädigung, fehlende Blöcke, veraltetes CAS, Fehler bei
Teilblock- und Kopf-Schreiben, Bereinigung nach Generationstausch und Verkleinerung.
Ein Kindprozess wird während eines echten Schreibvorgangs mit SIGKILL beendet;
SQLite stellt beim erneuten Öffnen den alten Stand ohne Teilgeneration wieder her.
Es gibt dafür keine Fault-Injection-Optionen im Produktionscode.

Die vollständigen logischen Werte gehen weiterhin durch die WK-Bridge und liegen
im Speicher. Die Speichergrenzen sind deshalb keine Garantie für die reale App
auf iPhone/iPad. Der Dateiexport hat jetzt ein separates Blockprotokoll: maximal
256 MiB pro Datei, 1 MiB Nutzdaten je Aufruf. Native SHA-256-Prüfung je Block,
Blockmanifest, Gesamtgröße und erneutes Lesen der fertigen Datei gehen der
Veröffentlichung an die Oberfläche voraus. Die native Seite hält eine geprüfte
temporäre Datei statt eines vollständigen Export-Data-Objekts. Mac-Speicherung
bereitet eine Kopie im Foundation-Ersatzverzeichnis auf dem Zielvolume vor und
ersetzt das Ziel koordiniert; iOS nutzt den systemeigenen Export-Picker. ShareLink
erhält eine geprüfte Dateikopie. JavaScript-Ausgangsdaten/Blob bleiben im Speicher.

Der Exporttest überträgt einen verschlüsselten großen Outbox-Bestand mit 25.000
Datensätzen und 1.000 Notizen durch den tatsächlichen Swift-Dateipfad, ersetzt
eine vorhandene Testdatei und vergleicht Größe und SHA-256. Unabhängige Recovery
der gespeicherten Datei liefert das vollständige Envelope und die Arbeitskopie.
76 Blöcke, höchstens 1.048.576 Nutzdatenbytes und 1.398.271 JSON-Bytes pro Aufruf.
Der konkrete Backupumfang und dessen Prüfsumme stehen in `NATIVE_EXPORT_RESULT.json`.

Abbruch vor und während der Übertragung, falsche Bestätigung, Parallelstart,
Unicode/Leerdatei, ungültige Größen/Namen, beschädigte, doppelte und fehlende
Blöcke sowie manipulierte temporäre Dateien werden geprüft. Ein SIGKILL während
eines echten Exports wird beim nächsten Prozessstart bereinigt, ohne fremde Ordner
anzutasten; die alte Transferkennung ist ungültig. Lebende Prozesse behalten ihre
Dateien. Kleine Exporte bleiben mit alten Runtimes kompatibel, dort gilt weiter
32 MiB. Sperre/Navigation/WebKit-Ende verwerfen den laufenden Transfer; diese
Host-Anbindung ist kompiliert, noch nicht im tatsächlichen WKWebView ausgeführt.
Native Speichern-/Teilen-Dialoge, signierte Sandbox, Biometrie und Geräte bleiben offen.

Reproduktion:

```sh
bash AppleRuntime/Tests/check_apple_build.sh
python3 AppleRuntime/Tests/run_native_tests.py --capacity-report AppleRuntime/Tests/NATIVE_CAPACITY_RESULT.json --export-report AppleRuntime/Tests/NATIVE_EXPORT_RESULT.json
```

Erforderlich: vollständiges Xcode mit den SDKs, Swift, Node, Python-Playwright und
ein Chromium-Testbrowser. Bei separaten Abhängigkeiten `PYTHONPATH`,
`FORGE_CHROMIUM` und `FORGE_PYTHON` setzen. Keine der fünf Suiten ist ein echter
WebKit-Laufzeittest. Alle Datenbanken und Build-Dateien sind temporär.

Die nachstehenden vollständigen Geräte-Abnahmepunkte bleiben offen:

Nur mit Testdaten. Ergebnis je Punkt mit Gerät, Betriebssystem, Xcode-Version und Build-ID dokumentieren.

- [ ] Xcode-Projekt öffnen, beide Schemes sichtbar. `check_apple_build.sh` erfolgreich. Signing & Entitlements auf Mac und iPhone/iPad korrekt. Native App startet; portable HTML läuft weiterhin im Browser.
- [ ] macOS/iPadOS/iOS: lokale gebündelte HTML lädt offline, WebCrypto verfügbar. Native SQLite-Status sichtbar. Datensatz erstellen, Speicherung bestätigt, App vollständig beenden, neu öffnen, Datensatz vorhanden. Keine stille LocalStorage-Rückfallkopie.
- [ ] Datenmodell, Formel, Dashboard, Views, Factory und Leadership öffnen und bearbeiten; PPTX/CSV/JSON/HTML aus FORGE exportieren; originalen Export öffnen. iPhone-/iPad-Layout, Rotation, Tastatur und Dialoge.
- [ ] Workspace-Tresor aktivieren; falsches Passwort ablehnen, korrekt öffnen, Passwort wechseln, Rohbackup exportieren und unabhängig wiederherstellen. Testdaten vorher sichern. Browser- und native Speicherung getrennt bestätigen. Prüfen, ob WebCrypto auf gebündeltem file-Ursprung funktioniert.
- [ ] Keychain-Gate signiert aktivieren; Face ID/Touch ID oder Gerätecode, Abbruch, erneutes Starten, Hintergrund/Vordergrund, manuelle Sperre, Deaktivierung; Ausfall Keychain darf keine Daten löschen. App-Switcher-Vorschau und Mehrfenster testen. Keine echte Verschlüsselung durch UI-Gate unterstellen.
- [ ] Datei über NSOpenPanel bzw. iOS Files auswählen; Dokument hinzufügen, versionieren, mit Datensatz verknüpfen, Dateitresor neu öffnen; verschlüsseltes Dateibackup wiederherstellen. Datei exportieren, Speichern abbrechen, ShareLink mit Testempfänger verwenden; Byte-/SHA-256 prüfen. Große Exporte >32 MiB sowie Ablehnung >256 MiB, Fortschritt/Abbruch, Sperre während Transfer und signierte Dateizugriffe prüfen.
- [ ] Eigenen Mac-Server starten (`--auth` oder `--lan`); gültiges TLS-Zertifikat und Basic-Auth, falsche Zugangsdaten, ungültiges Zertifikat, abgesagte LAN-Erlaubnis. HTTPS auf physischem iPhone/iPad, keine TLS-Ausnahme. 2.7-Server nicht als 2.8 nutzen.
- [ ] Servermodus: Änderung lokal speichern, Netzwerk trennen, weiterarbeiten, wieder verbinden, Delta-Revisionen prüfen. Zwei Geräte mit konkurrierenden Feldänderungen und Outbox-Wiederholung. App im Offlinezustand beenden und Neustart testen: erwartete Grenze dokumentieren (Serverseite ggf. nicht erreichbar). Lokale Einzelplatzkopie ist kein Fallback des Servers.
- [ ] Dateiabgleich und Node-RED/Ollama-Verbindung über Server mit autorisierten Flows/Modellen; Agentenfreigaben und Jobs nicht automatisch starten. Keine externen Aktionen ohne explizite Freigabe.
- [ ] Native-Bridge von fremdem Frame / fremder URL / falschem Key / unerlaubtem op / Pfad oder oversized Export abweisen. Same-origin-XSS als eigene Vertrauensgrenze prüfen. Navigation und Subressourcen separat auditieren.
- [ ] Fehlerfall: Speicher voll, DB gesperrt, unterbrochene native Transaktion, App-/WebKit-Prozessabbruch, nicht bestätigter Arbeitsstand, Reopen, Export, Recovery. Backups auf einem getrennten Gerät einspielen; Server- und Dateibackup zusammen prüfen.
- [ ] Datenschutz und Apple-Platform Security Review, Signierung und Distribution, Lizenz-/Provisioningfragen. Vor produktiver Nutzung Sicherheitsreview durchführen.

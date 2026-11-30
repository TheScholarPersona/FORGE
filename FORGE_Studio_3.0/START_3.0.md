# FORGE Studio 3.0 – Intelligent Personal Operating System

**Integrations- und Entwicklungsrelease. Keine Produktions- oder Sicherheitsfreigabe.** Basis ist das vollständige Release 2.9. FORGE ist eine persönliche Informations- und Anwendungsplattform, kein Ersatz für ein Computer-Betriebssystem. Alle bisherigen Webmodule, Server, Node-RED-Beispielflows und das Apple-Quellprojekt sind enthalten.

## Schnellstart

- **Einzelplatz:** `FORGE_Studio_1.0.html` öffnen. Der historische interne Dateiname bleibt absichtlich unverändert; Inhalt ist 3.0. Der Browser kann einen eigenen Speicherursprung verwenden. Verfügbarkeit von IndexedDB, WebCrypto und Downloads hängt vom Browser/Ursprung ab. Testdaten verwenden.
- **Server:** Im entpackten Ordner `python3 FORGE_Hardened.py --auth` ausführen. Im Browser http://127.0.0.1:8765 öffnen. Benutzer `forge`, Passwort in `FORGE_Passwort.txt`. Python 3.11+ empfohlen. Die gehärtete Variante erzwingt Anmeldung. Für das private LAN `python3 FORGE_Hardened.py --lan DEINE_PRIVATE_IP` (HTTPS, bisheriges CA-Vertrauensverfahren). Niemals direkt ins öffentliche Internet stellen.
- **Apple:** `AppleRuntime/FORGE.xcodeproj` in Xcode öffnen. macOS- und iOS-Schemes wie bisher. Auf dem Mac kompilieren, Team/Signierung wählen und die Apple-Abnahme durchführen. Der identische 3.0-HTML-Kern liegt in `AppleRuntime/Resources/FORGE.html`. Bundle-IDs und Native-Bridge-Protokoll 1 bleiben gleich; Quellcode, keine installierbare signierte App. Lokaler und Servermodus verwenden unterschiedliche Speicherbereiche.

Aktuelle Apple-Teilabnahme: Beide Ziele kompilieren unter Xcode 27.2 ohne Signierung;
fünf native Kern-/Bridge-Suiten bestehen. SQLite speichert große logische Werte in
1-MiB-Blöcken (96 MiB je Wert, 256 MiB je Batch einschließlich Vergleichswerten).
Dateiexporte verwenden separat 1-MiB-Transferblöcke bis 256 MiB; ein verschlüsseltes
Backup mit rund 75,4 MiB wurde über die echte Swift-Dateiimplementierung exportiert
und unabhängig wiederhergestellt. Die WK-Nachrichtenübertragung im Test ist simuliert.
Native Dateidialoge, signierte Sandbox, Keychain/Biometrie und reale Geräte bleiben
offen. Maßgeblich sind `README.md` und `AppleRuntime/Tests/APPLE_ACCEPTANCE.md`;
ältere Testeinschränkungen weiter unten beschreiben den ursprünglichen 3.0-Prüfstand.

## Upgrade von 2.9

1. Auf jedem Gerät ausstehende Änderungen bestätigen/synchronisieren; ungesicherte Offline-Stände separat exportieren. Workspace **und** Dateitresor sichern. Agenten und Node-RED-Flows abschließen bzw. ihre externe Wirkung klären.
2. Alten Server beenden und seinen vollständigen Ordner inklusive konsistentem SQLite-Stand, Sicherungen, Konfiguration, TLS-Material und Tokens getrennt sichern. Schlüssel gesondert schützen. Bei laufender Datenbank SQLite-Backup-API statt einfacher Dateikopie verwenden; niemals WAL-Dateien aus unterschiedlichen Ständen mischen.
3. Neues Paket in separaten Ordner entpacken. `python3 platform_hardening.py release-check` vor Übernahme eigener Dateien ausführen. Alternativ ZIP mit separat erhaltener SHA-256-Prüfsumme über `release-stage` (siehe START_2.9.md) prüfen und in neues Verzeichnis bereitstellen. Manifest ist nicht digital signiert.
4. Konsistente SQLite-Datei als `FORGE.sqlite` sowie benötigte Konfiguration/TLS/Secrets bewusst übernehmen. Keine Parallelzugriffe alter und neuer Server. Wenn altes SQLCipher bereits verifiziert in Betrieb ist, bisherigen Schlüssel und Treiber beibehalten; keine automatische Konvertierung. **SQLite-Schemaversion bleibt 29**, Workspace-Format bleibt 1, kein neues Datenbankschema erforderlich. Auch das AES-Backupformat `FORGE29-SQLITE-AESGCM` bleibt kompatibel. Releaseversion 3.0 ist nicht identisch mit dem SQLite-Schemastand.
5. Alle alten Browserfenster/Clients schließen und aktualisieren; neuer Service Worker Cache `forge-shell-v30-nexus5`. Bei unverändertem Ursprung und App-ID bleibt das bestehende Speicherverfahren erhalten. Kein automatischer Transfer zwischen Safari, lokaler Datei und Apple-App garantiert. Alte Stände nicht löschen, bevor Daten, Anhänge und Wiederherstellung auf Testkopie geprüft sind.
6. Nach dem Start Nexus → System Health öffnen und Serverdiagnose ausdrücklich starten. Prüfe Revision, fehlende Dokumente, Integrität, Speicher und Worker. Alte Version samt Sicherung als Rückfall behalten. Kein ungeprüftes Zurückkopieren von Datenbanken mit neueren Änderungen.

## Nexus: Bedienung

Nexus ist die neue Startseite, die klassische Studio-Übersicht ist weiterhin über die Schaltfläche Studio-Übersicht erreichbar. Sidebar und die bestehenden Module bleiben verfügbar. Der neue Bereich verwendet die vorhandenen Theme-Tokens (Hell/Dunkel), responsive Karten, Tastaturfokus und die vorhandene mobile Navigation. In schmalen Viewports wird die Nexus-Toolbar umgebrochen.

### Universal Search

Suchfeld auf Nexus oder Universal Search in der Sidebar. Suchbegriff eingeben, optional Quelltyp wählen, Enter oder Suchen. Mehrere normalisierte Suchbegriffe müssen in Titel/Text vorkommen; Titel werden höher gewichtet. Die Treffer sind begrenzt auf 60. Der bestehende Mind-Index umfasst im aktuellen Entwicklungsstand bis zu 25.000 Datensätze und vorhandene Dokument-Metadaten, Indextexte der Versionen und Wiki. Zusätzlich werden Modulnamen, eigene Apps, Tabellen/Feldnamen, gespeicherte Ansichten und Dashboards durchsucht. Keine vollständige Datei- oder OCR-Analyse; keine semantische Abfrage in diesem Einstieg (diese bleibt in Mind/Intelligence verfügbar). Kein externer Request durch die Suche. Kein Suchprotokoll oder zusätzlicher persistenter Index. Der Wissensindex wird für die aktuelle Workspace-Objektreferenz zwischengespeichert; bei neuer Repository-Version neu aufgebaut. Suche kann bei großen Textbeständen spürbare CPU/RAM-Kosten verursachen.

Treffer öffnen bestehende Module, Tabellen, Views, Dashboards oder die vorhandene Mind-Quellenansicht. Quellenansicht ermöglicht Backlinks und Graph-Fokus. Bei geschützten Leadership-Datensätzen erfolgt die eigentliche Bearbeitung ausschließlich im Fachmodul. Keine neuen Datenrechte und keine serverseitige globale Such-API. Die lokale Suche sieht denselben entsperrten Workspace wie die übrige UI; sie ist keine rollenbasierte Zugriffsschicht.

### Executive Cockpit

Die Übersichtskennzahlen stammen direkt aus dem kanonischen Project Leadership OS (kein neuer Datenbestand). Aktiv = Phase nicht Abgeschlossen. Rot/Gelb = aktive Projekte mit entsprechendem Health-Status. Überfällig = Aufgabe mit Fälligkeitsdatum vor dem lokalen Kalendertag, Status weder Erledigt noch Geschlossen. Offene Risiken = nicht Erledigt/Geschlossen. Offene Entscheidungen = Status nicht Entschieden. Management Attention = nicht Erledigt/Geschlossen. Bis zu zwölf Hinweise werden angezeigt, in Kategorien (Rot/Gelb-Projekte, überfällige Aufgaben, Attention, Entscheidungen) und Register-Reihenfolge, nicht als KI-Ranking. Ein Klick führt zur Quelle. Die vollständigen Berichte und Governance-Funktionen bleiben im Leadership OS. Generische Apps werden nicht automatisch als Projekte/Aufgaben klassifiziert.

### Personal Intelligence, Knowledge Network, Agents, Digital Vault und Flow

Die Arbeitsbereichskarten öffnen die bestehenden Module. Keine automatischen Modellaufrufe, neuen Agentenaufträge, Flow-Starts oder Datenänderungen beim Anzeigen von Nexus. Für lokale Modelle siehe START_2.6.md; für Agenten START_2.7.md und Worker START_2.9.md. Für Node-RED gibt es im Servermodus die vorhandene `/nodered`-Seite. Im Einzelplatzbetrieb wird die notwendige Serveranbindung angezeigt. Die KI- und Agentenfreigaben bleiben unverändert. Node-RED ist ein eigenständig zu installierender Dienst, ebenso Ollama. Empfohlen sind ausschließlich lokale Modelle und deaktivierte Ollama-Cloud-Funktionen; externe Flows bleiben eine eigene Vertrauensgrenze.

### Application Marketplace

Rein lokaler Katalog, kein öffentlicher Marktplatz, kein Account, keine externen App-Downloads. Vier integrierte Vorlagen: Projektstudio, Immobilien, Inventar, Kontakte. Vorschau zeigt Tabellen/Felder und Anzahl Beispieldatensätze. Erst Installieren fügt eine neue App mit neuen IDs und bei Namenskonflikt eindeutigem Namen hinzu; bestehende Daten bleiben erhalten. Vertragsverwaltung als validierbarer Blueprint über die vorhandene Factory. Modul/Blueprint-Import nutzt die bisherigen Prüfungen, neue IDs für generische Module, deaktivierte importierte Workflows und Bestätigung. Export: App auswählen, dann Modul/Vorlage/HTML-App auswählen und Vorschau bestätigen. HTML-Apps sind eigenständige Kopien; Dokumentbinärdateien und Mind-Metadaten gehören nicht automatisch zum App-Export. Siehe START_2.4.md, START_2.5.md und HANDBUCH_BIS_0.9.md. Importierte statische Texte können vertrauliche Daten enthalten; keine automatische Ausführung fremden Codes.

### Onboarding & System Health

Sieben geführte Schritte: Betriebsart, lokale Speicherung, Workspace-Schutz, erste App, Dateitresor/Backup, optionale KI, Recovery-Übung. Status wird aus dem aktuellen Betriebszustand abgeleitet, nicht als abgeschlossene Prüfung behauptet. Links öffnen die bestehenden Einstellungen. System Health zeigt lokalen Speicherstatus und den freiwillig gestarteten authentifizierten Servercheck von 2.9. Keine automatische Reparatur oder Hintergrunddiagnose. Ein verschlüsselter Workspace-Export allein sichert nicht sämtliche Dokumente, unsynchronisierten Daten, Jobs, Konfigurationen oder externe Aktionen.

## Recovery und Betriebsschutz

Die bereits implementierten 2.9-Werkzeuge bleiben vollständig verfügbar. Für die genaue Bedienung, AES-GCM-Schlüsselverwaltung, verschlüsselte Server-Backups, Restore, Freigabe-Worker, Release Manager und SQLCipher-Bedingungen siehe **START_2.9.md**. Der empfohlene Start ist FORGE_Hardened.py; die alten Launcher sind Kompatibilitätsvarianten und bieten nicht alle Hardening-Funktionen. Beispiel für einen vollständigen, separat geprüften Server-Restore bei Standard-SQLite (cryptography installiert, Schlüssel bereits erzeugt):

```sh
python3 platform_hardening.py snapshot FORGE.sqlite /sicherer/Pfad/Backup.forgebackup --key /sicherer/Pfad/backup.key
python3 platform_hardening.py verify /sicherer/Pfad/Backup.forgebackup --key /sicherer/Pfad/backup.key
python3 platform_hardening.py restore /sicherer/Pfad/Backup.forgebackup /sicherer/Pfad/Restored.sqlite --key /sicherer/Pfad/backup.key
python3 platform_hardening.py inspect /sicherer/Pfad/Restored.sqlite
```

Ausgabe muss neu sein; wiederhergestelltes Standard-SQLite ist Klartext. Restore auf geschütztem Volume, isoliert und ohne laufende externe Automatisierungen prüfen. Restore erneuert Sync-/Event-Identitäten und bricht alte unvollständige Agentenjobs ab. Externe Wirkungen werden nicht rückgängig gemacht. Konfigurationen, TLS, Tokens, externe Dienste und ungesyncte Gerätedaten separat sichern. Ohne Schlüssel ist kein Zugriff auf AES-Backup möglich. Lokale Wiederherstellung: Workspace-Backup und verschlüsseltes Dateibackup plus Rohdaten bei Speicherfehler. Die Server-Live-Datei bleibt standardmäßig unverschlüsselt; SQLCipher-Modus ist vorhanden, aber nicht mit echter SQLCipher-Laufzeit verifiziert. Keine Ende-zu-Ende-Verschlüsselung oder umfassende Mehrbenutzerrollen.

## Technische Integration

- `nexus-engine.js`: reine Projektionen (`catalog`, `search`, `executive`), keine Netzwerk- oder Schreiboperation.
- `nexus-ui.js`: Nexus-Seiten, Aktionen, lokaler Katalog, bestehende validierte Factory- und Mind-Operationen. Navigation über vorhandene Dispatcher, keine separaten Berechtigungen oder HTTP-Endpunkte. Die einzige neue Schreiboperation ist die ausdrücklich bestätigte Vorlageninstanz über `change(..., false)`.
- `nexus.css`: responsive Oberflächen auf Basis bestehender CSS-Variablen. Die drei Dateien sind im portablen HTML inline enthalten; Referenzquellen separat im Paket. Native Ressourcen sind byteidentisch zur Webdatei. Alte Module sind weiterhin im HTML enthalten, einschließlich des eingebetteten Original-Leadership-Moduls.
- `FORGE_Hardened.py` meldet Release 3.0; unverändertes API-/DB-Schema. `platform_hardening.py` erzeugt und erwartet Manifest 3.0 beim Release-Staging. Die alte 2.9-Schemaversion ist weiterhin bewusst 29; keine Schlüsselrotation durch Update. Service Worker Cache-Version erhöht.
- `test_nexus.js` prüft Filter, Titelranking, Quellen, keine Mutation, Cockpit-Zählregeln. `test_nexus_ui.py` prüft Desktop-/Mobilansicht, sichere Textdarstellung, Quellenöffnung/Graph, Vorschau/Installation/Export, Setup/Health, keine Netzwerkübertragung bei lokaler Suche. Chromium verwendet simulierten Browserspeicher. Kein neu integrierter nativer Apple-Build.

## Tests und offene Abnahme

`python3 run_acceptance.py --report ACCEPTANCE_RESULT.json` führt die bisherigen Web-/Server-, Hardening- und nativen Kern-/Bridge-Suiten sowie die beiden Nexus-Suiten aus. Testabhängigkeiten: Python/Playwright, Chromium, Node.js, cryptography und optional Swift/SQLite (siehe AppleRuntime/Tests). Der Runner markiert nicht angeforderte/nicht verfügbare optionale Prüfungen als NOT RUN. Reale Browserprüfung: `--real-browser`, Apple-Build: `--apple-build`, SQLCipher: `--sqlcipher`, Ollama: `--ollama`; Voraussetzungen und isolierte Testkonfiguration beachten. Echte Browserprüfung in der Entwicklungsumgebung durch `ERR_BLOCKED_BY_ADMINISTRATOR` verhindert. Apple SDK, Keychain, Face/Touch ID, Share Sheet, Safari/PWA, echte Node-RED-/Ollama-Laufzeiten und SQLCipher weiterhin nicht praktisch verifiziert. Unabhängige Sicherheitsprüfung und Produktionslasttest ausstehend. Keine vertraulichen Echtbestände verwenden, bevor die für deinen Betrieb nötigen Abnahmetests bestanden sind.

Siehe `TESTERGEBNISSE_3.0.txt`, `ACCEPTANCE_3.0.md`, `ACCEPTANCE_RESULT_3.0.json` und die bisherigen Handbücher START_2.0.md bis START_2.9.md. Die Ergebnisse dokumentieren den konkret geprüften Testaufbau, keine Zertifizierung.

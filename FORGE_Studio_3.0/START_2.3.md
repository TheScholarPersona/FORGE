# FORGE Studio 2.3 — Advanced Sync Engine

**Development Preview — keine Produktionsfreigabe.** Dieses Release erweitert FORGE 2.2 um inkrementellen Datenaustausch, ein transaktionales Änderungsjournal, stabile Upload-IDs, eine lokale Outbox, individuelle Konfliktentscheidungen und Geräteverwaltung. Project Leadership OS, Formula Engine, Dashboard Designer, Application Factory, Knowledge Center, Security Center, SQLite, Node-RED und Event Bus bleiben Bestandteil des Pakets. Die bisherigen Handbücher liegen weiterhin bei; diese Anleitung ist für das Upgrade und den neuen Abgleich maßgeblich.

## 1. Vor dem Upgrade

1. Auf jedem Gerät alle Eingaben speichern, die lokale Transaktionsbestätigung abwarten, vorhandene Synchronisationskonflikte auflösen. Unabhängig vom Server eine Sicherung jedes noch nicht abgeglichenen lokalen Arbeitsstands erstellen. Bei aktiviertem Tresor verschlüsselte Workspace-Sicherung **und** verschlüsselte Tresor-Rohdaten exportieren und die Wiederherstellung an einer Kopie überprüfen. Die Workspace-Sicherung allein enthält nicht den vollständigen Sync-Kontext.
2. Auf dem Server SQLite- und JSON-Backup erstellen. Server vollständig beenden. Neuen ZIP-Ordner separat entpacken; die geschlossene `FORGE.sqlite` in den neuen Ordner kopieren, niemals alte Sicherungen ersetzen. Bei laufendem Server keine SQLite-Dateien kopieren/ersetzen. Keine zwei FORGE-Server gegen dieselbe Datei betreiben. `FORGE_NodeRED_API.token`, `FORGE_NodeRED_FLOW.token`, `FORGE_Passwort.txt`, `nodered-config.json` und gegebenenfalls den privaten `TLS`-Ordner geschützt übernehmen (nur auf dem Server). Alte Backups getrennt aufbewahren. Bei neuen Tokens/Zertifikaten Node-RED bzw. die Clients neu konfigurieren.
3. Alle Clients auf 2.3 aktualisieren, Altfenster schließen. Gleichen Browser-Ursprung beibehalten (Protokoll, Host, Port, Browserprofil). Ein anderer Ursprung besitzt einen anderen Speicher. Datei-URLs sind browserabhängig. Alte Clients unterstützen weder Cursor noch Outbox und dürfen nicht parallel denselben lokalen Speicher verwenden. Ein Downgrade mit ausstehenden Batches ist nicht unterstützt.
4. Zunächst mit Testdaten arbeiten. Auf den Apple-Geräten die Akzeptanztests unter Abschnitt 9 durchführen. Browser können lokale Daten trotz bestätigter Transaktionen löschen. Externe Backups bleiben notwendig.

## 2. Start und Bedienung

Empfohlener Start auf dem Mac im entpackten Ordner:

```bash
python3 FORGE_NodeRED.py --auth
```

Standard-Port 8765, Benutzer `forge`, Passwort in `FORGE_Passwort.txt`. Ohne Node-RED ist `python3 FORGE_Server.py --auth` möglich. Für iPhone/iPad im eigenen WLAN:

```bash
python3 FORGE_NodeRED.py --lan 192.168.178.25
```

Beispiel-IP ersetzen. HTTPS und Login sind im LAN-Modus obligatorisch. Nur das öffentliche CA-Zertifikat (`TLS/FORGE_CA.crt`), niemals dessen privaten Schlüssel auf Geräte übertragen. Siehe `START_2.2.md` und `NODERED_START_HIER.md`. Keine öffentliche Portweiterleitung. Bei anderem Port/Host entsteht ein neuer Browserspeicher. Ein Laptop im Ruhezustand ist nicht erreichbar.

Die eigenständige HTML-Datei läuft wie zuvor im Einzelplatzmodus; sie ist **kein eigenständiger Sync-Server**. Für Delta-Sync, Geräteverwaltung und Event Bus das ZIP verwenden. Intern heißt die HTML-Datei aus Kompatibilitätsgründen weiterhin `FORGE_Studio_1.0.html`; der angezeigte Versionsstand ist 2.3. Kein separates JavaScript muss geladen werden. Browser-SQLite-WebAssembly bleibt optional und unverändert.

Unter **Daten & Einstellungen → Sync Control Center** findest du:

- bestätigte Serverrevision und lokale Arbeitsrevision (die lokale Nummer ist kein Server-Beleg);
- Verbindungs-/Speicherstatus, Outbox-Zähler (0 oder 1), ausstehende Änderungs-ID;
- zuletzt empfangene und gesendete JSON-Nutzlast in Bytes, ohne HTTP-/TLS-Header; diese Diagnosewerte sind sitzungsbezogen, nicht kumulativ;
- Gerätekennung, Anzeigename und Cursor; Geräte benennen, Registry/Journal anzeigen, fremde Diagnoseeinträge entfernen;
- manuellen Abgleich, Konfliktauflösung und bewusstes erneutes Vorbereiten eines fehlerhaften Batches.

Die automatische Prüfung läuft etwa alle fünf Sekunden bei geöffneter sichtbarer App, ohne offene Eingabeformulare, nicht während Tresorsperre/Schlüsselwechsel oder laufender Speicherung. Kein dauerhaft laufender Hintergrundprozess auf iOS. „Synchronisiert“ bedeutet, dass die zu diesem Zeitpunkt bekannte Serverrevision und der lokale Bestand abgeglichen sind, nicht eine Garantie gegen spätere Änderungen. Geräteliste: maximal 200 zuletzt registrierte Kontexte, Anzeigename, UTC-Zeit und letzte erfolgreiche Delta-Schreibrevision. Ein Gerät ist ein Browser-Workspace-Kontext, keine Hardware- oder Benutzeridentität. Entfernen aus der Liste widerruft **keine** Berechtigung und aktive Geräte können sich erneut registrieren. Die eigentliche Zugriffskontrolle bleibt die Serveranmeldung und getrennte Node-RED-Token-Verwaltung.

## 3. Architektur und Datenfluss

```
Client (Mac / iPhone / iPad)
  Repository + Validierung + Formula Engine
  Offline-Envelope: base + local + cursor + device + outbox
  IndexedDB / optional AES-256-GCM-Tresor (2.2)
     | GET /api/sync?stream=...&token=...&revision=...
     | POST /api/sync  [stabile changeId, Basisrevision, Patch]
     v
  Python HTTP(S) Server / SQLite
     Revision + Head-Token prüfen / Patch anwenden / validieren
     BEGIN -> relationaler Workspace + Event Bus + Audit + Journal + Beleg -> COMMIT
     |
     +-- Node-RED über bestehende autorisierte API / Event Bus
```

Die bisherige lokale Offline-Kopie enthält den letzten bestätigten Stand (`base`) und den bearbeitbaren Stand (`local`). 2.3 erweitert dieses **gleiche** Envelope-Format (Version 1) optional um `cursor`, `device` und `outbox`; der Schlüssel `forge.shared.offline.v4` bleibt gleich. Die 2.2-Migration benötigt keine Entschlüsselung außerhalb der bestehenden Tresorlogik. Beim ersten 2.3-Abgleich wird ein vollständiger Snapshot angefordert; vorhandene Offline-Änderungen werden mit dem bestätigten früheren Stand verglichen. Ist die tatsächliche Historie der alten Basis nicht nachweisbar, gelten die bisherigen Konfliktregeln; vor dem Upgrade deshalb Backup und Abgleich.

Lokale Änderungen bleiben in `local` erhalten, auch ohne Server. Sobald ein Upload möglich ist, berechnet der Client nach dem Drei-Wege-Abgleich ein **konsolidiertes Delta** vom tatsächlich empfangenen Serverstand zum gewünschten Stand. Vor dem HTTP-POST wird eine UUID als `changeId` erzeugt und die Outbox zusammen mit dem lokalen Stand dauerhaft geschrieben. Der Client wartet auf `forgeStore.flush()`; bei Speicherfehler wird nicht gesendet. Die Outbox enthält den unveränderten Request, den ursprünglichen Serverstand (`remoteAtSend`) und den lokalen Stand zum Sendezeitpunkt (`localAtSend`). Der Cursor kann zusätzlich die nicht normalisierte Basis enthalten, wenn das alte Serverformat und die im Browser normalisierte Darstellung voneinander abweichen. Diese Zusatzkopien erhöhen den lokalen Platzbedarf.

Nach erfolgreicher Antwort prüft der Client Änderungs-ID, Stream, Revision und Token; der akzeptierte Stand wird aus dem gespeicherten Delta rekonstruiert. Neue lokale Änderungen nach einem Verbindungsabbruch werden auf den bestätigten Stand neu abgeglichen und bleiben als weiterer lokaler Änderungsstand erhalten. Bei widersprüchlichen späteren Änderungen wird die Bestätigung nicht stillschweigend verworfen; sie muss über die Konfliktansicht aufgelöst werden. Ein verlorener HTTP-Response wird mit **derselben** `changeId` und demselben gespeicherten Body erneut versucht. HTTP 409 bei veralteter Basis führt zum erneuten Abruf; andere Fehler halten die Outbox zur Wiederholung bzw. manuellen Prüfung fest. „Batch neu vorbereiten“ verwirft ausdrücklich nur den ausstehenden Upload-Beleg, nicht die lokale Arbeitskopie. Wenn der Server vorher doch gespeichert hat, wird die nächste Zusammenführung den neuen Serverstand überprüfen; Backup vorher erstellen.

Die SQL-Tabellen werden serverseitig wie bisher pro Commit neu aufgebaut; **inkrementell ist der Netzwerkdatenaustausch**, nicht die physische SQLite-Schreibweise. Das System ist noch kein CRDT, keine Operation pro Tastendruck und keine Multi-Master-Datenbank. Ein offener Batch pro Client wird als Ganzes bestätigt. Feld-Deltas sind an exakt eine Serverrevision gebunden; es gibt keine unkontrollierte Patch-Anwendung auf andere Stände.

## 4. Konflikte und Journal-Lücken

- Unabhängige Änderungen an Datensätzen oder Feldern werden mit dem bisherigen Drei-Wege-Verfahren automatisch zusammengeführt. Bei gleichzeitiger Änderung desselben Werts zeigt der Dialog die lokale und serverseitige Version sowie den gemeinsamen Ausgangswert. Pro Konfliktstelle kann unabhängig „Dieses Gerät“ oder „Server“ gewählt werden (bis zu 200 Stellen; längere Inhalte in den exportierten Originaldaten). IDs werden im Pfad mit angezeigt. Auswahl wird nur auf den erneut verifizierten gleichen lokalen/Serverstand angewandt; bei inzwischen geänderten Daten muss neu entschieden werden.
- Struktur-/Schemaänderungen, Löschen gegen Bearbeiten, nicht ID-basierte Arrays oder Reihenfolgekonflikte können absichtlich als **Block** statt als Einzelfelder erscheinen. Bei ungültiger kombinierten Struktur oder mehr als 200 Konflikten stehen die bisherigen Sammel-/Exportoptionen zur Verfügung. Nur nach Backup bewusst einen vollständigen Stand übernehmen. Bestehende Leadership-Validierungsregeln, Formeln und generische Referenzprüfungen bleiben aktiv. Es wird keine automatische fachliche Entscheidung getroffen.
- Jeder bestätigte Serverstand hat einen zufälligen Head-Token. Der Server liefert nur eine lückenlose Kette ab dem bestätigten Cursor. Wird die Historie gekürzt, ein Backup zurückgespielt, ein Cursor unbekannt oder ein Delta nicht anwendbar, wird ein vollständiger Snapshot abgerufen. Bei abweichendem Stand verlangt FORGE eine ausdrückliche Entscheidung. Nach Backup kann „Drei-Wege-Abgleich mit vollständigem Snapshot versuchen“ gewählt werden, sofern die gemeinsame Basis sinnvoll ist; bei Rücksetzung/strukturellen Konflikten weiterhin manuell entscheiden. Alternativ ausdrücklich den vollständigen lokalen oder Serverstand übernehmen. Der Serverstand darf nicht ungeprüft überschrieben werden.
- Konfliktexport/Arbeitsstand & Sync-Basis sichern enthält Basis, lokale Version, Serverversion und gegebenenfalls Outbox. Diese Exporte können **Klartext** enthalten, auch wenn der Tresor aktiv ist. Verschlüsselten Export bzw. Tresor-Rohdaten bevorzugen. Kein Passwort oder Schlüssel in Sync-Nutzlasten eingeben.

## 5. SQLite-Änderungsjournal und Migration

Additive Tabellen, keine Umbenennung bestehender `forge_*`-Tabellen:

| Tabelle | Inhalt |
|---|---|
| `forge_sync_meta` | Zufällige Stream-ID und Head-Token des aktuellen Serverstandes |
| `forge_sync_journal` | Revision (PK), Vorgänger-Token, neuer Token, JSON-Patch, optionale eindeutige `change_id`, Geräte-ID, SHA-256-Digest des Requests |
| `forge_sync_devices` | UUID, Anzeigename, letzter Kontakt, letzte bestätigte Delta-Schreibrevision |

Die Tabellen werden beim ersten Sync-Zugriff bzw. beim Schreiben additiv angelegt. Bestehende Workspace-, Event- und Audit-Daten bleiben unverändert. Kein rückwirkendes Journal für alte Revisionen. Auch Legacy-Workspace-POST und erfolgreiche Node-RED-API-Schreiboperationen erzeugen über `FORGE_Server.write()` einen neuen Journal-Eintrag, selbst wenn sie keine Client-`changeId` besitzen. Head-Token, Patch, optionale Upload-Quittung, Workspace-Daten, bestehende `forge_events` und `forge_audit` werden in **derselben SQLite-Transaktion** gespeichert. Ein Fehler beim Journal-Insert rollt die gesamte Workspace-Transaktion zurück; vorgeschaltete Backup-/Gerätemetadaten dürfen separat bestehen bleiben. Ein einzelner HTTPServer serialisiert Requests. Direkte SQL-Schreibzugriffe oder mehrere Serverprozesse werden nicht unterstützt.

Das Journal hält maximal 200 Revisionen bzw. ungefähr 25 MB Patch-Nutzlast (der jüngste Eintrag darf größer sein). Ältere Revisionen werden entfernt. Daraus folgt: Replay-Belege sind nur innerhalb der Aufbewahrung garantiert; ein alter Retry wird außerhalb der Historie durch Basis-/Token-Prüfung abgelehnt, nicht erneut blind angewandt. Nach vollständigem Restore kann der Cursor-Stream gleich bleiben, die Token-Kette prüft den tatsächlichen Verlauf; unbekannte Historie erfordert Bestätigung. Vorhandene Backup-Mechanik: 20 SQLite-Stände, vor Workspace-Änderungen. Backups enthalten die Journal-Historie zum Sicherungszeitpunkt. Ein über `/api/inspect` importierter SQLite-Snapshot übernimmt den validierten Workspace, nicht automatisch dessen alte Journal-ID/History.

## 6. API — nur für autorisierte FORGE-Clients

Alle neuen Endpunkte verwenden die bestehende `Handler.safe()`-Prüfung (Host, Origin, ggf. Basic-Auth; POST zusätzlich `X-Forge-Write: 1` und `Content-Type: application/json`). Im LAN ausschließlich HTTPS. Node-RED-Bearer ist **kein** FORGE-Client-Login. Kein externer Zugriff ohne den regulären Serverlogin im Auth-Modus. Kein offener CORS-Endpunkt.

| Methode / Route | Zweck |
|---|---|
| GET `/api/sync` | Vollständiger Snapshot mit `protocol:1`, `stream`, `token`, `revision`, `kind:"snapshot"`, `workspace`, ggf. `reset` |
| GET `/api/sync?stream=…&token=…&revision=…` | Delta-Kette (`kind:"delta"`, `changes` mit `revision`, `previous`, `token`, `patch`), leere Liste am Head; Snapshot-Fallback bei Lücke |
| POST `/api/sync` | Revisionsgebundenes Delta schreiben oder gespeicherten Beleg wiederholen |
| POST `/api/sync/device` | `{ "device": "<UUID>", "name": "<Anzeigename>" }`, Registrierung/Umbenennung |
| GET `/api/sync/devices` | Anzahl Journalrevisionen, Stream und Geräteliste |
| POST `/api/sync/device/remove` | `{ "device": "<UUID>" }`, aus Diagnoseliste entfernen (kein Zugriffsentzug) |

Beispiel-Request (nur zur technischen Illustration, UUIDs/Cursor/Feldpfad aus dem echten Workspace verwenden):

```json
{
  "device": "be219d36-f100-4a5b-8c76-7945af660ee1",
  "name": "MacBook",
  "changeId": "a3ac1d28-46d8-4589-bf07-55ed6d03c1fd",
  "stream": "<vom Server>",
  "token": "<Head-Token>",
  "baseRevision": 87,
  "patch": [
    {"op":"set","path":["apps",0,"tables",0,"records",0,"values","field-id"],"value":"Erledigt"}
  ]
}
```

Antwort: `revision`, `token`, `stream`, `changeId`, `replayed`. Bei gleicher Änderungs-ID ist der Request-Digest an Gerät und Inhalt gebunden. Andere Nutzlast unter gleicher ID oder falsche Basis liefern 409. Ungültige Nutzlast liefert 400, übergroße Requests 413; keine Änderung. Initialer Serverstand kann `null` sein; für die Ersteinrichtung root-`set` mit `baseRevision:null`. `set` setzt/ersetzt ein Objektfeld oder Arrayelement; `del` entfernt ein vorhandenes Objektfeld; `splice` ändert einen Arrayabschnitt mit `index`, `count`, `items`. Objekte und Arrays werden strikt unterschieden; `__proto__`, `constructor`, `prototype` als Pfadsegmente sind gesperrt. Maximal 100.000 Operationen pro Patch, 40 Pfadsegmente, 50 MiB pro HTTP-POST; größerer Workspace kann deshalb einen Vollabgleich/Import erschweren. Server revalidiert den rekonstruierten Workspace einschließlich der vorhandenen Formel- und Factory-Validatoren. Keine Ausführung von JavaScript aus dem Protokoll.

`delta_sync.py` enthält Python-Diff/Patch/Journal; `delta-sync.js` die entsprechende Browser-Diff/Patch-Logik; `advanced-sync.js` Client-Transport, Outbox und UI. Diese JS-Module sind auch in der HTML eingebettet. `sync-core.js` enthält die aktualisierte Merge-Logik. Die alte `sync-client.js`-Datei im Paket ist eine historische Referenz für den ursprünglichen Vollabgleich; maßgeblich für diese Version ist die tatsächlich eingebettete `refreshServer`-/Adapter-Implementierung in der HTML zusammen mit `advanced-sync.js`. Kein CDN oder zusätzlicher JS-Build erforderlich.

## 7. Node-RED, Verschlüsselung und Schutzumfang

Die Node-RED-Schnittstelle bleibt unverändert (`/api/nodered/catalog`, `/records`, `/record`, `/events`, `/trigger` usw.; Details in `NODERED_START_HIER.md` und `START_2.0.md`). Bestätigte Record-Ereignisse werden weiterhin separat protokolliert, ohne Feldinhalte und unter Tabellenfreigaben. Der Delta-Journal-Abruf ist davon getrennt und nicht über das Maschinen-Token verfügbar. Ein erfolgreicher Upload erzeugt nicht durch HTTP-Replay zusätzliche Events. Der Event Bus bleibt Pull/Cursor-basiert, Node-RED muss laufen. Kein Hintergrund-Sync bei gesperrtem Client, kein nativer iOS-Push. Node-RED selbst ist separat abzusichern.

**Bei aktiviertem 2.2-Tresor** liegen `base`, `local`, `cursor` (inkl. ggf. Wire-Basis), `outbox` und Geräteinformationen in derselben verschlüsselten IndexedDB-Primärzeile. AES-256-GCM/PBKDF2 und Recovery-/Audit-Funktionen bleiben unverändert. Die Offline-Warteschlange nutzt vorhandene Transaktionen, nicht zusätzliches unverschlüsseltes LocalStorage. Der alte Kompatibilitätsmodus verwendet weiterhin Klartextspeicherung; echte Persistenz erfordert einen geeigneten Browser-Ursprung. Alte Klartextkopien bleiben bis zur bewusst überprüften Bereinigung vorhanden. Unverschlüsselte JSON/SQLite-Exporte und HTML mit Seed-Daten bleiben Klartext. Tresor-Recovery enthält das Roh-Envelope; das CLI kann die Daten entschlüsseln, aber keinen vollständigen alten Browser-Sync-Kontext automatisch in eine neue Instanz übertragen. Bei manueller Recovery lokale und Server-Basis vergleichen und bewusst importieren.

**Neu und besonders wichtig:** `forge_sync_journal` enthält auch tatsächliche Feldwerte und kann frühere inzwischen gelöschte oder ersetzte Informationen bewahren. Es ist kein inhaltsarmes Audit-Log. Die zentrale SQLite-Datei, Journal, Server-Backups, Geräteinformationen und Node-RED-Konfiguration sind weiterhin nicht intern verschlüsselt. SQLite-Backups/freie Seiten können historische Inhalte enthalten; Retention ist keine sichere physische Löschung. Den vollständigen FORGE-Ordner inklusive Sicherungsziel auf einem geschützten/verschlüsselten Volume speichern und Zugriffsrechte beschränken. FileVault oder verschlüsselte APFS-Volumes sind zusätzliche OS-Maßnahmen, nicht Bestandteil des getesteten FORGE-Codes. Keine Ende-zu-Ende-Verschlüsselung, kein SQLCipher, kein Multi-User-Rollensystem, keine manipulationssichere Audit-/Journal-Historie und keine unabhängige Sicherheitszertifizierung. Die 2.2-Sicherheitsgrenzen gelten weiterhin; Server und entsperrte Clients können Daten lesen.

## 8. Wiederherstellung, Upgrade- und Downgrade-Hinweise

1. Server nicht live mit SQLite-Datei überschreiben. Alle Clients schließen, Server beenden, aktuellen Serverstand und lokale unsynchronisierte Änderungen separat sichern. Geschützte Kopie des gewünschten SQLite-Backups in einen **neuen** Ordner legen und neuen Server starten. Tests auf einem isolierten Ursprung/Port durchführen. Danach bewusste Wiederverbindung und Cursor-/Konfliktprüfung. Eine ältere Serverrevision darf nicht automatisch als neuester Stand akzeptiert werden.
2. Bei verlorener Browser-Arbeitskopie: falls die lokalen Änderungen bestätigt auf dem Server vorliegen, einen neuen Browserkontext anbinden; sonst die lokale Sicherung prüfen. Nach Restore derselben Gerätedaten kann dieselbe Diagnose-ID erneut auftauchen; Gerätekennung ist kein Passwort. Nicht gleichzeitig geklonte Browserprofile mit derselben Outbox betreiben. Wiederherstellung eines verlorenen HTTP-Belegs innerhalb der Journalaufbewahrung ist möglich; außerhalb wird eine neue Basisprüfung verlangt.
3. Bei gesperrtem/defektem Primärspeicher Rohdaten bzw. verschlüsselte Tresor-Rohdaten sichern, nicht auf den alten Klartextstand ausweichen. `recover_vault.py` siehe `START_2.2.md`. Erst danach gezielte Wiederherstellung. Unbekannte Passwörter können nicht zurückgesetzt werden.
4. Downgrade nur mit abgeschlossener Synchronisation und geprüftem separatem Backup; eine neue lokale Outbox kann von älteren Clients ignoriert/überschrieben werden. Die additive SQLite-Struktur ändert nicht das portable Workspace-Format, aber ältere Server aktualisieren das neue Journal nicht. Beim erneuten Upgrade nach Betrieb eines Altservers ist die alte Journalhistorie nicht als vertrauenswürdig anzusehen; bevorzugt neuen isolierten Workspace aus geprüftem Backup importieren.

## 9. Tests und offene Akzeptanzprüfung

Automatisierte Entwicklungstests: `python3 run_tests.py` (Python 3, Node.js 20+, Python Playwright, Chromium, `cryptography` für bisherige Security-UI-Prüfungen). `FORGE_CHROMIUM=/pfad/zu/chromium` bei abweichendem Browser. Server-Laufzeit selbst benötigt nur Python-Standardbibliothek und die mitgelieferten Module (LAN-Zertifikat zusätzlich `openssl`).

Neue Tests:

- `test_delta.js`: Roundtrip, Feld-/Array-Patches, Reorder, verbotene Pfade, Cursor-Kette, getrennte Konfliktentscheidungen.
- `test_delta_server.py`: echte lokale HTTP-/SQLite-Instanz mit Auth, additive 2.2-Migration, Delta-Abruf, unveränderter Replay-Beleg, 409, Node-RED-Gateway/Event Bus, Rechte, Geräteverzeichnis, Journal-Lücken, erzwungener Journalfehler mit Rollback von Workspace/Event/Audit.
- `test_delta_ui.py`: Chromium-Oberfläche, Python-Bridge zu echtem HTTP-Server, simulierter Browserspeicher und Netzwerkunterbrechung, Antwortverlust nach Commit, Wiederöffnung mit identischem Batch, spätere Offline-Änderungen, zwei unabhängige Konfliktentscheidungen. Die Browser-Netzwerk- und Speicherumgebung ist **simuliert**, nicht echtes IndexedDB.
- `test_delta_vault.js`: WebCrypto und Tresor über simuliertem transaktionalem Backend, bestätigtes Schreiben und Wiederöffnung des verschlüsselten Envelopes mit Cursor, Outbox und stabiler ID.

Die bisherige optionale `test_vault_real_browser.py`-Prüfung auf regulärem localhost-Ursprung wurde erneut versucht, aber durch `ERR_BLOCKED_BY_ADMINISTRATOR` blockiert. Reale IndexedDB-/WebCrypto-/Service-Worker- und Safari-Praxistests, echte Node-RED-Laufzeit sowie unabhängige Security-/Lasttests stehen aus. Die Node-RED-Gateway-Tests verwenden echte HTTP-Aufrufe, aber keinen installierten Node-RED-Dienst. Keine Produktionsfreigabe. Details der tatsächlich ausgeführten Tests in `TESTERGEBNISSE_2.3.txt`.

**Manueller Akzeptanztest auf MacBook/iPad/iPhone** (ausschließlich Testdaten):

- Server authentifiziert im privaten LAN starten, jedes Gerät per Safari öffnen, lokales Speichern/Entsperren und Gerätekennung prüfen; PWA installieren, einmal online vollständig öffnen.
- Eine neue Testtabelle mit zwei Textfeldern anlegen; alle Geräte abgleichen. Prüfen, dass der zweite Abruf nur kleine Deltas bzw. keine Änderungen enthält. Für aussagekräftige Größenmessung mehr Testdatensätze anlegen; die App überträgt für größere Strukturverschiebungen ggf. ganze Arrayabschnitte.
- Server unerreichbar machen; auf iPhone Feld A und auf iPad Feld B desselben Testdatensatzes ändern; lokale Transaktionsbestätigung abwarten. Apps schließen und offline erneut öffnen, Werte prüfen. Server starten, beide Geräte verbinden, auf allen Geräten beide Werte prüfen.
- Auf zwei Geräten dasselbe Feld unterschiedlich ändern. Nach Abgleich Konflikt erkennen, die gewünschte Seite pro Feld wählen, auf allen Geräten prüfen. Zusätzlich Löschen-vs-Bearbeiten und Modelländerung testen; bei strukturellem Konflikt Backup erstellen.
- Netzwerk während einer bestätigten lokalen Speicherung bzw. während Upload unterbrechen, App erneut öffnen, erneut verbinden; kein doppelt erzeugter Datensatz/Event, keine verlorene Outbox. Bei laufendem Server `GET /api/sync/devices` bzw. Control Center prüfen. Node-RED mit Beispielflow separat installieren und autorisierten Event-Abruf testen.
- Eine separate Server-Backup-Kopie in einer Testinstanz zurückspielen, Cursor-/Historienwarnung prüfen und bewusst wiederherstellen. Verschlüsselten Tresor, Passwortwechsel, Quota-/Zwei-Tab-Konflikt und Wiederherstellung aus externem Backup prüfen.

Erst nach diesen Prüfungen, regelmäßigen externen Backups und einer angemessenen Sicherheitsbewertung sensible Arbeitsdaten verwenden.

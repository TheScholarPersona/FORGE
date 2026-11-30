# FORGE Studio 2.1 – Universal Storage Engine (Development Preview)

## Was sich geändert hat

Auf regulären HTTP(S)- und Datei-Ursprüngen öffnet FORGE jetzt standardmäßig eine IndexedDB-Datenbank (`forge-primary-v1`, Object Store `workspaces`). IndexedDB ist die **lokale Primärspeicherung**, nicht nur ein zusätzlicher Sicherungspunkt. Die normale Datenhaltung bleibt auf Workspaces/Snapshots ausgelegt; es ist keine native SQLite-Datenbank auf iPhone oder iPad. Im Serverbetrieb bleibt `FORGE.sqlite` die zentrale Datenbank. Die optionale Browser-SQLite-Engine speichert ihre SQLite-Snapshots ebenfalls über die neue Speicherschnittstelle, ist aber nicht neu auf WebAssembly oder Safari getestet.

Die vorherigen 2.0-Funktionen (Node-RED-Gateway, Event Bus, Knowledge Center, verschlüsselte Backups, Leadership OS, Formula Engine, Dashboard Designer, Application Factory, Views und Synchronisation) bleiben erhalten. Die Workspace-Schema-Version bleibt 1; der interne HTML-Dateiname bleibt `FORGE_Studio_1.0.html` zur Kompatibilität mit Server und Tests. Das PWA-Cache-Label wurde aktualisiert.

## Installation und Upgrade (wichtig)

1. In der bisherigen Version auf **jedem** Gerät ausstehende Änderungen synchronisieren. Bei Konflikten beide Stände exportieren und Konflikte lösen. JSON- und SQLite-Backup erstellen; bei gestoppten Servern zusätzlich den gesamten alten Serverordner sichern (SQLite, Zertifikate, Node-RED-Konfiguration, Tokens, Sicherungsdateien). Alte Browserfenster/PWAs schließen. Keine zwei Server mit derselben SQLite-Datei betreiben.
2. Neues ZIP separat entpacken. Bestehende Daten über den bisherigen Import übernehmen oder die alte SQLite-Datei bei gestoppten Servern kopieren. Für dieselbe Netzwerkadresse bestehende TLS-/Node-RED-Konfiguration und Geheimnisse bewusst übernehmen (siehe `START_2.0.md`, `NODERED_START_HIER.md`). Keine öffentliche Portweiterleitung.
3. Server auf dem MacBook starten:

   ```sh
   python3 FORGE_NodeRED.py --no-browser
   ```

   Lokal im Browser öffnen: `http://127.0.0.1:8765/?mode=sqlite`. Ohne Node-RED-Gateway: `python3 FORGE_Server.py --no-browser`. Für die LAN-/HTTPS-Konfiguration auf iPad/iPhone siehe die bisherigen Handbücher. Node-RED ist nicht in der ZIP enthalten und bleibt ein separater Prozess.
4. Möglichst denselben Browser-Ursprung verwenden (Schema, Host und Port müssen gleich bleiben). Datei-URLs sind browserabhängig. Auf jeder Geräteinstallation prüfen, dass **IndexedDB · bestätigt** im Kopfbereich erscheint. Der erste Start migriert vorhandene LocalStorage-Daten automatisch. Es werden keine alten Workspace-Werte gelöscht oder überschrieben. Das alte Programm darf ab diesem Moment nicht parallel weiterverwendet werden; die alte Kopie bleibt absichtlich eingefroren und spätere Änderungen aus älteren FORGE-Versionen werden nicht erneut eingelesen.
5. Unter **Daten & Einstellungen → Lokaler Primärspeicher** kann dauerhafter Browserspeicher angefragt werden. Der Browser entscheidet über die Erlaubnis. Nicht auf eine bestimmte Kapazität oder dauerhaften Erhalt verlassen. Testdatensatz anlegen, auf bestätigten Speicherstatus warten, Seite schließen/wieder öffnen, bei Serverbetrieb auch die Synchronisation prüfen. Erst danach echte Daten verwenden.

Die einzelne HTML-Datei eignet sich für einen getrennten Einzelplatzbetrieb. Für Apple-Geräte wird zunächst der Server-/Web-App-Betrieb empfohlen. Direkt geöffnete lokale HTML-Dateien können je nach Safari-Kontext Speicherbeschränkungen haben. Die ZIP ist der bevorzugte Weg für gemeinsame Datenhaltung und Node-RED.

## Speicherarchitektur

```
FORGE UI / Leadership / Formula / Dashboard / Factory
        │
Repository (Workspace schema 1, Validierung)
        │
Synchronous working state → async durable queue
        │
IndexedDB: forge-primary-v1 / workspaces
  key, rev, raw (JSON or encoded SQLite snapshot)
        │
Existing Sync Engine (server mode only)
        │
SQLite server + Event Bus + Node-RED gateway
```

Die synchronen Repository- und Modul-Schnittstellen aus 2.0 verwenden eine Speicherfassade (`forgeStore`). Das UI arbeitet weiterhin mit dem Arbeitsspeicher; die neue Schreibwarteschlange speichert asynchron. Ein UI-Speichern übernimmt die Änderung zunächst in den Arbeitsstand. Erst der IndexedDB-Transaktionsabschluss bestätigt den lokalen Stand. Der separate Status im Kopfbereich ist maßgeblich; insbesondere im Leadership-Modul bleibt die synchrone Fachschnittstelle erhalten, dort wird bei relevanten Erfolgsmeldungen auf ausstehende Transaktionen hingewiesen.

- **IndexedDB · bestätigt:** Warteschlange abgearbeitet, keine gemeldeten Fehler; kein Versprechen gegen spätere Löschung durch Browser oder Betriebssystem.
- **IndexedDB · … Schreibvorgang(e) ausstehend:** Daten noch nicht dauerhaft bestätigt. Seite nicht schließen. Ein Browser-Neustart/Abbruch kann ausstehende Änderungen verlieren. `beforeunload` ist lediglich eine zusätzliche Warnung und auf mobilen Geräten nicht garantiert.
- **Speicherfehler · JSON sichern!:** Transaktion fehlgeschlagen oder parallele Änderungen erkannt. Letzter bestätigter Stand bleibt erhalten; neuer Arbeitsstand bleibt im geöffneten Fenster exportierbar. Weitere Schreibvorgänge und Serverabgleich werden blockiert. Sofort exportieren, bevor das Fenster geschlossen wird.
- **LocalStorage · Kompatibilitätsmodus:** Alte Speichermethode. Nicht mit einem bereits migrierten Workspace abwechselnd verwenden.

Speicherung erfolgt je Schlüssel atomar; keine verteilte Transaktion über mehrere Schlüssel. Jeder Eintrag enthält einen eigenen Speicher-Revisionszähler (nicht identisch mit der Workspace- oder Server-Revision) und den Snapshot. Die `readwrite`-Transaktion liest und vergleicht den erwarteten Stand und schreibt nur bei Übereinstimmung. Der Adapter fordert, sofern unterstützt, `durability: strict` an. Ein veraltetes Browserfenster darf daher keinen neueren bestätigten Stand überschreiben. Ein CAS-Fehler wird angezeigt; die unsynchronisierten Entwürfe müssen manuell wiederhergestellt/zusammengeführt werden. Es gibt keine automatische Mehrfenster-Merge-Funktion. Weiterhin nur ein FORGE-Fenster pro Gerät/Browser-Ursprung empfohlen.

Schlüssel:
- `forge.shared.offline.v4`: atomare Server-Arbeitskopie mit bestätigter Basis und lokalem Stand (`base`, `local`), keine Trennung der beiden Stände beim Schreiben.
- `forge.studio.v1`: JSON-Workspace im Einzelplatzmodus.
- `forge.studio.sqlite.v2`: optionaler Browser-SQLite-Snapshot; unabhängig vom JSON-Altstand. Bei vorhandenem SQLite-Snapshot wird bei fehlgeschlagener SQLite-Aktivierung die Bearbeitung des JSON-Altstands gesperrt.
- Exportierte Apps behalten ihren eigenen Suffix `.app.<ID>` und bleiben getrennt.

Beim ersten Start wird pro Schlüssel der vorhandene LocalStorage-Wert gelesen, geprüft und mittels CAS nur dann kopiert, wenn noch kein IndexedDB-Eintrag vorhanden ist. Die Migrationsmarkierung `forge.primary.migrated:<key>` bleibt in LocalStorage (wenn Platz/Erlaubnis vorhanden). Ist ein markierter IndexedDB-Eintrag später verschwunden, wird nicht automatisch aus alten Daten neu initialisiert. Falls der Browser beide Speicherbereiche löscht, kann die App den früheren Bestand nicht erkennen. Eine fehlende Markierung bei Speicherplatzproblemen wird angezeigt. Die Migration ersetzt keine externe Sicherung.

Der Serverabgleich wartet auf lokale Transaktionsbestätigung und prüft die gespeicherte Revision vor dem Abruf und vor der Zusammenführung. Nach dem Server-Commit wird der neue Basis-/Lokalstand als ein Eintrag gespeichert; erst nach lokaler Bestätigung ist der Abgleich lokal abgeschlossen. Wenn der Server erfolgreich geschrieben hat, der lokale Speicher jedoch ausfällt, wird eine Schreibsperre angezeigt. Vor einem Neustart beide Stände sichern, danach erneut vom Server abgleichen. Der bisherige Three-Way Merge bleibt unverändert. Keine inkrementelle Synchronisation, keine neue native Datenbank-Replikation.

## Fehlerbehandlung und Wiederherstellung

Die bisherige 2.0-Recovery (Knowledge Center, bis zu fünf bewusst erstellte IndexedDB-Checkpoints; verschlüsselte JSON-Exporte; serverseitige SQLite-Backups) bleibt erhalten. Checkpoints können erst aus einem bestätigten, fehlerfreien Stand erstellt werden.

- Normales Backup: Kopfbereich **Backup** exportiert den gegenwärtig sichtbaren Workspace als reguläres FORGE-JSON. Bei ausstehender Transaktion oder Fehler auch diesen Arbeitsstand sichern; er kann vom zuletzt bestätigten Stand abweichen.
- **Arbeitsstand & Sync-Basis sichern** in Einstellungen bzw. im Fehlerbanner erzeugt ein technisches JSON-Rettungspaket (`format: forge-primary-recovery`). Es enthält `workspace` und `raw` (aktuelle Speicherwerte, im Servermodus auch das atomare `base/local`-Envelope). Es ist kein direkt importierbares FORGE-Workspace-Backup. Die Eigenschaft `workspace` separat als JSON speichern, um sie über den bestehenden Import wiederherzustellen. Ein Import ersetzt den Workspace und muss bewusst erfolgen; in Konfliktfällen zuerst beide Seiten vergleichen. Das Rettungspaket ist unverschlüsselt; sicher aufbewahren.
- Bei beschädigtem Primärspeicher/fehlender Migration sperrt der Startbildschirm die Bearbeitung und ermöglicht einen Rohdatenexport. Dieser enthält je nach Verfügbarkeit alte LocalStorage- und gelesene IndexedDB-Werte. Die Wiederherstellung aus beschädigtem Primärspeicher erfordert einen geprüften Backup-Import in einem frischen, separaten Browser-Ursprung/Profil oder eine bewusst vorgenommene Rücksetzung des betroffenen Website-Speichers nach externer Sicherung. Kein automatisches Löschen oder Überschreiben des beschädigten Stands.
- Ist IndexedDB beim erstmaligen Start nicht zugänglich, gibt es einen ausdrücklich bestätigten Altspeicher-Modus (`storage=legacy` als URL-Parameter, im Serverbetrieb zusätzlich `mode=sqlite`). Bei Migrationsmarkierungen oder erkennbaren vorhandenen IndexedDB-Einträgen ist dieser Modus gesperrt. Nur verwenden, wenn auf diesem Ursprung noch nie ein IndexedDB-Workspace genutzt wurde. Bei Unsicherheit nicht wechseln, sondern Sicherung in separatem Profil/Browser öffnen. Die alte Speicherlogik hat weiterhin ihre bisherigen Beschränkungen.
- Die optionale Speicheranfrage nutzt `navigator.storage.persist()` und `estimate()`, falls verfügbar. Zahlen betreffen den gesamten Browser-Ursprung, nicht nur FORGE. Kein garantiertes Speicherbudget.

## Tests und Freigabegrenzen

`python3 run_tests.py` führt die 15 übernommenen Tests plus `test_primary.js` und `test_primary_ui.py` aus. Die neuen Tests verwenden einen transaktionalen Test-Backend-Doppelgänger, keine reale IndexedDB. Browserprüfungen in Chromium nutzen isolierte Seiten und simulierte Speicher-/Sync-Transporte. HTTP(S)-, SQLite- und Gateway-Tests verwenden echte Python-Server. Node-RED selbst ist nicht installiert. Die 7-MiB-Prüfung belegt Verarbeitung des Snapshots durch die neue Warteschlange, nicht den verfügbaren Speicher eines konkreten Browsers. Kein unabhängiges Sicherheitsaudit.

Separater Akzeptanztest mit tatsächlicher IndexedDB und regulärem localhost-Ursprung (Python Playwright + Chromium erforderlich):

```sh
python3 test_primary_real_browser.py
```

In der Entwicklungsumgebung ist Browsernavigation zu lokalen Adressen administrativ gesperrt. Der reale IndexedDB-Akzeptanztest kann dort daher nicht ausgeführt werden. Auf iPhone/iPad/Mac Safari muss der praktische Test separat erfolgen: Migration, bestätigtes Speichern, Reload, offline Neustart, Wiederverbindung, Mehrfensterkonflikt, Recovery-Export und Speicherentzug. Vor dem Test persönliche Daten sichern und ausschließlich Testdaten verwenden. Speicherbeständigkeit über lange Zeiträume ist nicht nachgewiesen. Die neue Speicherschicht ist Development Preview, keine Produktionsfreigabe.

Die laufende Datenbank, IndexedDB und normale JSON-Exporte sind weiterhin unverschlüsselt; nur explizite `.forgeenc`-Backups sind passwortverschlüsselt. LocalStorage-Migration ist keine sichere Löschung sensibler Altdaten. Nächste Ausbaustufe: Verschlüsselung der gesamten Datenhaltung und Schlüsselverwaltung, erst nach praktischer Verifikation der Speicherbasis.

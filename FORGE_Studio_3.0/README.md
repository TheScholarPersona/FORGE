# FORGE Studio 3.0 – Intelligent Personal Operating System

Zuerst `START_3.0.md` lesen. Empfohlener Server: `python3 FORGE_Hardened.py --auth`. FORGE Nexus ist die neue Startseite. Alle bisherigen Module bleiben enthalten. Keine Produktionsfreigabe.

- Portable HTML: `FORGE_Studio_1.0.html` (Inhalt 3.0, historischer Dateiname). Wird mit `python3 build_html.py` aus `web/` und den Moduldateien erzeugt, nicht von Hand bearbeiten (siehe „HTML aus Quellen bauen“).
- Apple-Quellprojekt: `AppleRuntime/FORGE.xcodeproj` (kein kompilierter/signierter Apple-Build).
- Betrieb, Backup, Recovery, Worker: `START_2.9.md`, `python3 platform_hardening.py --help`.
- Tests: `python3 run_acceptance.py`; siehe `ACCEPTANCE_3.0.md`, `ACCEPTANCE_2.9.md`, `TESTERGEBNISSE_3.0.txt`.
- Release-Prüfung: `python3 platform_hardening.py release-check` vor Übernahme eigener Daten/Konfiguration.
- Alle bisherigen Handbücher bleiben enthalten. Schema bleibt 29, keine neue Datenbankmigration.

## Entwicklungsstand: Speicheroptimierung für 3.1

Der Server schreibt nur noch geänderte SQLite-Zeilen. Bestehende IDs, Reihenfolge,
Workspace-Format und Schema 29 bleiben erhalten. Workspace, Ereignisse, Audit,
Sync-Journal und Schreibbeleg werden weiterhin in derselben Transaktion gespeichert.
Diese Änderung gilt für die Python-Servervarianten; der lokale HTML-/Apple-Speicher
wurde damit nicht umgestellt. Dies ist ein Entwicklungsstand auf Basis 3.0, keine
vollständig abgenommene 3.1-Veröffentlichung. Die mitgelieferten historischen
Abnahmeberichte beschreiben weiterhin das ursprüngliche Release 3.0.

Gezielte Prüfung ohne zusätzliche Python-Pakete:

```sh
python3 test_incremental_storage.py
python3 test_delta_server.py
python3 test_agents_server.py
python3 test_documents_server.py
python3 test_security_server.py
```

Die erste Suite prüft mit echtem SQLite die Anzahl berührter Workspace-Zeilen,
Datentypen, Sortierung, Verschieben und Löschen sowie vollständigen Rollback bei
erzwungenen Zell- oder Journalfehlern. Sie ist auch in `run_tests.py` integriert.
Die übrigen Suiten benötigen lokale Loopback-Ports und verwenden temporäre Daten.

Reproduzierbarer Benchmark mit temporärer Datenbank:

```sh
python3 benchmark_storage.py
python3 benchmark_storage.py --baseline /Pfad/zum/Original/FORGE_Server.py
```

Lokale Vergleichsmessung (Median aus drei Änderungen einer Zelle, zehn Felder pro
Datensatz, beide Varianten mit dem Reader des gehärteten Servers):

| Datensätze | Original | Inkrementell | SQLite-Zeilenänderungen vorher → nachher |
| ---: | ---: | ---: | ---: |
| 100 | 8,10 ms | 7,10 ms | 2.230 → 6 |
| 1.000 | 75,05 ms | 65,59 ms | 22.030 → 6 |
| 10.000 | 777,30 ms | 695,64 ms | 220.030 → 6 |

Die sechs Änderungen umfassen auch Workspace-Metadaten, Ereignis, Audit und
Sync-Journal/-Head; nur eine fachliche Zelle wird aktualisiert. Das sind keine
End-to-End-Latenzen: Netzwerk, Backup und Browser fehlen. Lesen, Vergleich und
Delta-Berechnung verarbeiten weiterhin den gesamten Workspace. Die Optimierung
reduziert vor allem Schreibarbeit; weitere CPU- und UI-Optimierungen stehen aus.

Hier bestanden acht neue SQLite-Tests und die vier oben genannten
HTTP-/SQLite-Integrationssuiten. Browser-, Apple- und verschlüsselte
Backup-/Restore-Abnahmen wurden für diesen Entwicklungsstand nicht durchgeführt.
Das Prüfsummenmanifest wurde für diesen Entwicklungsstand neu erzeugt; es ist
weiterhin kein digital signierter Herkunftsnachweis.

## Entwicklungsstand: vorbereitete Nexus-Suche

Nexus bereitet die normalisierten Titel und Texte einmal pro Workspace-Objektreferenz
vor. Wiederholte Suchanfragen verwenden diesen flüchtigen Index. Nach einer Änderung
oder einem Workspace-Wechsel wird er bei der nächsten Suche neu aufgebaut. Er wird
nicht zusätzlich gespeichert und löst keine Netzwerk- oder Modellanfragen aus.
Treffer, Rangfolge, Quellfilter und die bisherigen Index-/Anzeigelimits bleiben gleich.
Der erste Suchlauf benötigt weiterhin den vollständigen Indexaufbau; zusätzliche
normalisierte Texte benötigen Arbeitsspeicher. Ein Web Worker ist noch nicht integriert.

```sh
node test_nexus_search.js
node test_nexus.js
node test_mind.js
node benchmark_search.js /Pfad/zum/Original/nexus-engine.js
```

Die neue Testsuite vergleicht das bisherige Suchverhalten mit der vorbereiteten Suche
für Unicode, Filter, Rangfolge und Limits. Sie prüft außerdem die Cache-Erneuerung,
erneuten Aufbau nach Fehlern und identische eingebettete Web-/Apple-Quellen.
`run_acceptance.py` enthält diese Suite jetzt ebenfalls.

Lokaler Node-Benchmark: 10.000 Einträge, 25 wiederholte Suchanfragen, Median
8,08 ms vorher und 2,59 ms mit vorbereitetem Index; einmalige Vorbereitung 9,41 ms.
Das ist eine synthetische Messung ohne Browser-Rendering, keine Garantie für
Endgeräte. Die drei oben genannten Node-Testsuiten bestehen. Eine Browser- oder
Apple-Laufzeitprüfung dieses Entwicklungsstands steht weiterhin aus.

Portable HTML-Datei und Apple-Ressource enthalten den aktualisierten Code bytegleich.
Der Service-Worker-Cache heißt nun `forge-shell-v30-nexus2`.

## Entwicklungsstand: Kapazitätsstufe 1

Die aktuell implementierten Grenzen sind:

| Bereich | Grenze |
| --- | ---: |
| Datensätze im Mind-/Nexus-Index, über alle Apps und Tabellen | 25.000 |
| Wiki-Notizen | 1.000 |
| Text je Notiz | 50.000 UTF-16-Zeichenpositionen |
| Text aller Notizen zusammen | 4.000.000 UTF-16-Zeichenpositionen |
| Angezeigte Nexus-Suchtreffer pro Anfrage | 60 |

Die Textgrenzen stimmen zwischen JavaScript und Python auch für Emoji überein
(ein Zeichen außerhalb der BMP belegt zwei UTF-16-Positionen). Die Datensatzgrenze
betrifft die Indexierung, nicht die Anzahl speicherbarer Datensätze. Wiki und
Dokumentquellen werden separat indexiert. Nexus zeigt indexierte/gesamte Datensätze
und bei Überschreitung einen Hinweis auf die unvollständige Suche. Auch Mind nennt
dann die Begrenzung. Andere Dokument-, Graph- und Embedding-Limits bleiben bestehen.

Alle Clients vor Nutzung der erweiterten Notiz-/Textgrenzen aktualisieren: Originale
3.0-Clients akzeptieren höchstens 500 Notizen und 2 Millionen Textpositionen.
Der Service-Worker-Cache heißt jetzt `forge-shell-v30-nexus3`. Webdatei und
Apple-HTML-Ressource enthalten denselben aktualisierten Kern; das Datenbankschema
bleibt 29.

```sh
node test_capacity.js
python3 test_capacity.py
python3 test_capacity.py --http
```

Die ersten beiden Suiten sind in `run_tests.py` eingebunden. Die Abnahme über
`run_acceptance.py` enthält zusätzlich den großen HTTP-Test mit zwei Clients.
Alle Testdaten liegen ausschließlich im Arbeitsspeicher oder in temporären Ordnern.

Geprüfter synthetischer Bestand: 25.000 Datensätze mit zehn Textfeldern sowie
1.000 Notizen mit zusammen vier Millionen Textpositionen. Die Tests prüfen
Grenzwerte und deren Überschreitung, letzte Datensatz-/Notiztreffer, die Anzeige
unvollständiger Indexierung, JavaScript-/Python-Validierung, Delta-Rekonstruktion,
zwei authentifizierte Clients gegen den gehärteten Server, Konfliktbehandlung,
explizite Zusammenführung unabhängiger Änderungen und idempotente Wiederholung.
Eine SQLite-Sicherung wird separat geöffnet und vollständig mit dem Sollbestand
verglichen; Integritäts- und Fremdschlüsselprüfungen bestehen.

Illustrative lokale Messungen dieses Bestands:

| Vorgang | Messwert |
| --- | ---: |
| Wissensindex aufbauen (Node) | 35 ms |
| Wiederholte vorbereitete Suche (Node, Median) | 2,6 ms |
| Initialer SQLite-Schreibvorgang | 639 ms |
| SQLite-Update einer Zelle und einer Notiz, einschließlich Delta-Berechnung | 1.779 ms |
| SQLite-Snapshot erstellen | 46 ms |
| Größe der Snapshot-Datenbank | 41,8 MiB |

Dies sind keine garantierten Browser-/HTTP-Latenzen. Die Suchmessung enthält weder
DOM-Rendering noch den ersten Indexaufbau. Der Node-Prozess belegte nach mehreren
Testindexierungen etwa 114 MiB JS-Heap; dies ist keine Aussage über den gesamten
Speicherbedarf einer Browser- oder Apple-App. Speicherung und Delta-Berechnung
verarbeiten weiterhin den ganzen Workspace und benötigen weitere Optimierung.

Ausstehend: echter Browserstart/-speicher, interaktives Rendering, Safari/iOS,
verschlüsselte vollständige Recovery und Offline-Geräteabgleich dieses großen
Bestands. Die zwei HTTP-Clients ersetzen keine Zwei-Geräte-Abnahme. Der native
Apple-Speicher hatte in diesem damaligen Prüfstand eine Grenze von 32 MiB pro Speicherzeile; Sync-Kopien und
Verschlüsselung können diese Grenze bereits vor Erreichen aller Mengengrenzen
auslasten. Daher keine pauschale Kapazitätsfreigabe für Apple-Geräte. Die neuen
Grenzen sind ein getesteter Entwicklungsstand, keine Produktionsfreigabe.

## Browserabnahme und Speicherprofil des großen Bestands

Die nachfolgenden Ergebnisse ergänzen die zuvor noch ausstehenden Prüfungen.
`BROWSER_CAPACITY_RESULT.json` dokumentiert einen bestandenen Lauf mit Chromium
151 im Headless-Modus, echter localhost-Navigation und echtem IndexedDB-Speicher.
Es wurden keine Speicher- oder Netzwerkantworten der Anwendung simuliert.
Externe Dienste wurden blockiert; ausschließlich synthetische Testdaten wurden
in einem neuen, anschließend geschlossenen Browserkontext verwendet.

Geprüft: 25.000 Datensätze mit zehn Feldern, 1.000 Notizen mit vier Millionen
Textpositionen; Persistenz nach Neuladen; Suche nach letztem Datensatz und letzter
Notiz; Bearbeitung eines Datensatzes und einer Notiz über die Oberfläche;
offline gespeicherte Notiz nach Wiederverbindung/Neuladen; Startseite bei 390 Pixel
Breite ohne horizontalen Überlauf. Keine JavaScript-Laufzeitfehler erkannt.

Illustrative Messwerte dieses einzelnen lokalen Browserlaufs, einschließlich
Teststeuerung: großer Neustart 71 ms, erste UI-Suche 77 ms, wiederholte UI-Suche
7 ms, Bearbeitung bis bestätigter IndexedDB-Speicherung 127 ms. Das ist der lokale
HTML-Modus, keine Aussage über Ende-zu-Ende-Serverlatenzen. Kein Test eines
Offline-PWA-Kaltstarts, von Safari/iOS oder echten mobilen Geräten.

`STORAGE_PROFILE_RESULT.json` enthält zusätzlich eine getrennte Messung des
Server-Speicherpfads unter Python 3.12, Median von drei Schreibvorgängen:

| Teil des Schreibvorgangs | Zeit |
| --- | ---: |
| Vorherigen Workspace lesen | 249 ms |
| Zeilen vergleichen und Änderungen schreiben | 337 ms |
| Datensatzereignisse vergleichen/erzeugen | 98 ms |
| Delta berechnen und Journal schreiben | 683 ms |
| Gesamter Schreibvorgang einschließlich Transaktionsabschluss | 1.379 ms |

Validierung wurde separat gemessen: 44 ms. Netzwerk, Browser und automatisches
Backup sind in dieser Server-Schreibzeit nicht enthalten. Das zusätzliche
CPU-Profil ist ein eigener instrumentierter Lauf; seine Zeiten sind wegen des
Profiling-Aufwands nicht mit der obigen Messung gleichzusetzen. Es bestätigt die
wiederholte JSON-Serialisierung beim Delta-Vergleich als nächsten Optimierungsansatz.
Die Produktionslogik wurde für diese Messung nicht verändert.

Auch die vollständige verschlüsselte Server-Snapshot-Recovery des großen Bestands
wurde geprüft: AES-GCM-Roundtrip, Zurückweisung eines falschen Schlüssels,
Wiederherstellung in eine neue Datei, vollständig gleicher Workspace und geleertes
Sync-Journal. Die verschlüsselte Sicherung umfasste rund 44 MB. Dies ersetzt keinen
Test der lokalen Browser-Tresormigration, von SQLCipher oder eines verlorenen Geräts.

Reproduktion (Node-Paket `playwright` und passender Chromium-Testbrowser erforderlich):

```sh
node test_capacity_real_browser.js --report BROWSER_CAPACITY_RESULT.json
python3 profile_storage.py --encrypted-recovery --report STORAGE_PROFILE_RESULT.json
```

Für den Profiler mit verschlüsselter Recovery sind Python 3.11+ und `cryptography`
erforderlich. Die Paket- und Browserpfade können über `NODE_PATH` und
`PLAYWRIGHT_BROWSERS_PATH` gesetzt werden; `FORGE_PYTHON` wählt den Python-Interpreter
für die Browser-Testdaten. `run_acceptance.py --real-browser` enthält jetzt auch
die große Node-Browserprüfung; die bisherigen Python-Browsertests benötigen
zusätzlich Python-Playwright.

## Entwicklungsstand: optimierter Server-Delta-Vergleich

Der Server prüft beide JSON-Bäume einmal vollständig über die bisherige kanonische
Serialisierung. Unterbäume werden anschließend strukturell verglichen; bekannte
Ergebnisse für Containerpaare gelten nur innerhalb dieses einen Vergleichs.
Dadurch entfallen wiederholte JSON-Serialisierungen unveränderter Teilbäume.
Die Unterscheidung zwischen Boolean, Integer, Float sowie positivem/negativem
Float-Nullwert bleibt erhalten. NaN und andere ungültige JSON-Werte werden weiterhin
abgewiesen. Reihenfolge und Inhalt der Patches sind für gültige JSON-Daten gleich
zur ursprünglichen Implementierung. Das Patchformat und die Journal-Transaktion
wurden nicht geändert; Schema 29 bleibt bestehen. Diese Optimierung betrifft den
Python-Server, nicht den JavaScript-Delta-Generator der Clients.

Direkter lokaler Vergleich mit derselben Python-/SQLite-Laufzeit, demselben
synthetischen Bestand (25.000 Datensätze, 1.000 Notizen) und jeweils drei
Schreibvorgängen, Median:

| Vorgang | Vorher | Nachher | Verringerung |
| --- | ---: | ---: | ---: |
| Delta-Berechnung und Journal | 646 ms | 127 ms | rund 80 % |
| Gesamter Server-Schreibvorgang | 1.325 ms | 820 ms | rund 38 % |

Die vollständigen Vergleichsberichte sind `STORAGE_PROFILE_BEFORE_DELTA.json`
und `STORAGE_PROFILE_AFTER_DELTA.json`; sie enthalten Laufzeitversionen und den
SHA-256 des verwendeten Delta-Moduls. Diese Messwerte enthalten kein HTTP,
Browser-Rendering, vorgelagerte Validierung oder automatisches Backup. Lesen
(258 ms) und Vergleichen/Schreiben der SQLite-Zeilen (339 ms) sind jetzt die
größten verbleibenden Anteile. Der flüchtige Vergleichscache benötigt zusätzlichen
Arbeitsspeicher proportional zur Anzahl verglichener Containerpaare und wird nach
jedem Aufruf freigegeben; die vollständige Verarbeitung des Workspace bleibt nötig.

Validierung: sieben neue Tests mit exaktem Patchvergleich gegen den ursprünglichen
Algorithmus, 500 deterministische Zufallspaare plus unveränderte Kopien,
Datentypwechsel, vorzeichenbehaftete Nullwerte, Einfügen/Löschen/Sortieren,
Zurückweisung ungültiger JSON-Daten und getrennte Vergleiche über mehrere Threads.
Die Suite `test_delta_comparison.py` ist in `run_tests.py` enthalten.
Zusätzlich bestanden die acht SQLite-Speichertests und fünf Integrationssuiten:
Delta-HTTP/SQLite, großer Zwei-Client-Sync, Mind-Server, Hardening-Storage und
Hardening-Server. Verschlüsselte vollständige Wiederherstellung des großen Bestands
bestand auch mit der neuen Delta-Berechnung.

Reproduktion der gezielten Prüfung und des Vorher-nachher-Vergleichs:

```sh
python3 test_delta_comparison.py
python3 profile_storage.py --delta-baseline /Pfad/zum/Original/delta_sync.py --report STORAGE_PROFILE_BEFORE_DELTA.json
python3 profile_storage.py --encrypted-recovery --report STORAGE_PROFILE_AFTER_DELTA.json
```

Die Baseline-Datei muss aus dem unveränderten Ausgangspaket stammen. Beide
Profiling-Läufe nacheinander mit demselben Interpreter ausführen. Für verschlüsselte
Recovery weiterhin Python 3.11+ mit `cryptography` verwenden. Die bisherigen
Browser-/Geräteabnahmegrenzen bleiben bestehen; diese Messung begründet keine
Produktionsfreigabe.

## Entwicklungsstand: gezieltes Speichern einzelner Zellen

`POST /api/sync` verwendet für eine einzelne Zelländerung jetzt einen gezielten
Speicherpfad. Zulässig sind genau ein `set` auf einen Feldwert sowie optional
Datensatz-/Workspace-Zeitstempel und die vom Server überschriebene Client-Revision.
Unverändert bleiben Authentifizierung, Revision-/Cursorprüfung, Belegprüfung,
vollständiges Lesen und Validieren des Ausgangs-/Zielbestands sowie das automatische
Backup vor dem Schreiben. Die Optimierung vermeidet beim Commit das zweite
vollständige Lesen, den globalen SQLite-Zeilenvergleich und den globalen Delta-Aufbau.
Sie beseitigt das erste vollständige Lesen und die Vollvalidierung noch nicht.

Revision, Zellwert, optionaler Datensatz-Zeitstempel, Ereignisse, Audit, Sync-Journal,
Schreibbeleg und bestätigte Geräte-Revision werden gemeinsam in einer Transaktion
gespeichert. Ein Vergleich des zuvor gelesenen Workspace-Metadatensatzes schützt
vor einem inzwischen geänderten Stand. Die Registrierung/Last-Seen-Metadaten des
Geräts liegen wie bisher vor dem eigentlichen Commit und sind keine Bestätigung
einer erfolgreichen Änderung. Das kanonische Journal entspricht dem allgemeinen
Pfad, einschließlich seiner Reihenfolge bei neu hinzugefügten JSON-Schlüsseln.

Mehrere geänderte Zellen, Erstellen/Löschen/Verschieben, Änderungen am Schema,
ganze Importe und das geschützte Leadership-Modul nutzen den allgemeinen Writer.
Auch ältere SQLite-Dateien mit semantisch identischen, anders formatierten
Workspace-Metadaten werden über diesen Writer normalisiert. Gespeicherte
Formelwerte bleiben durch die vollständige Validierung ausgeschlossen.
Schema und Sync-Protokoll bleiben unverändert; es gibt keine neue Datenmigration.

`CELL_SYNC_BENCHMARK_RESULT.json` vergleicht dieselbe Handler-Verarbeitung mit
aktivem Einzelzellenpfad und erzwungenem allgemeinen Writer. Bestand: 25.000
Datensätze mit zehn Feldern und 1.000 Notizen; Änderung an der letzten Zeile mit
beiden Zeitstempeln; Median aus drei Vorgängen unter derselben Python-/SQLite-Laufzeit.

| Verarbeitung | Allgemeiner Pfad | Einzelzellenpfad |
| --- | ---: | ---: |
| Vollständige Workspace-Lesevorgänge | 2 | 1 |
| Vollständiges Lesen, zusammen | 509 ms | 251 ms |
| Patch anwenden | 80 ms | 88 ms |
| Vollvalidierung | 44 ms | 44 ms |
| Automatisches SQLite-Backup | 62 ms | 65 ms |
| Commit | 814 ms | 25 ms |
| Handler insgesamt | 1.252 ms | 477 ms |

Der allgemeine Commit enthält den zweiten Lesevorgang; die Zeilen dürfen deshalb
nicht einfach addiert werden. Die Handler-Gesamtzeit sinkt in diesem lokalen
Benchmark um rund 62 %. Enthalten sind tatsächliche SQLite-Backups und volle
Validierung, aber kein HTTP-Transport, keine Anmeldung und kein Browser-Rendering.
Die Werte sind nicht unmittelbar mit den früheren reinen `write()`-Messungen
vergleichbar. Mit verschlüsselten Backups können weiterhin zusätzliche Kosten
für vollständige Snapshot-Prüfung und Verschlüsselung anfallen.

Validierung: elf neue SQLite-/Handler-Tests mit direktem Vergleich des Zielbestands,
der Ereignisse, des Audits und des kanonischen Journals gegen den allgemeinen
Writer. Sie prüfen Typwechsel, vorhandene/fehlende Zellen und Zeitstempel, No-op,
Wiederholung, Konflikte, Rückfallpfade, unerlaubte Werte, veraltete Commits und
Rollback bei Fehlern in Metadaten, Zelle, Datensatz, Ereignis, Audit, Journal und
Geräte-Revision. Die Suite ist in `run_tests.py` enthalten.
Zusätzlich bestehen Delta-Vergleich und inkrementelle Speichertests sowie sechs
Integrationssuiten: Delta-Server, großer Zwei-Client-Sync (jetzt mit tatsächlicher
Einzelzellenänderung und Journal-Rollback über HTTP), Hardening-Storage,
Hardening-Server, Dokument-Server und Mind-Server. Verschlüsselte Sicherung und
Wiederherstellung wurden in den Hardening-Suiten erneut geprüft.

```sh
python3 test_cell_sync.py
python3 test_capacity.py --http
python3 benchmark_cell_sync.py --report CELL_SYNC_BENCHMARK_RESULT.json
```

Der Benchmark verwendet nur temporäre Daten und Backups. Die vorhandenen
Browser-/Apple-Abnahmegrenzen bleiben bestehen. Dieser Entwicklungsstand ist
keine neue Produktionsfreigabe.

## Entwicklungsstand: Einzelzellen-Sync ohne vollständiges Lesen

Der Einzelzellenpfad von `POST /api/sync` liest den Workspace nicht mehr vollständig
ein, wendet den Patch nicht mehr auf eine Kopie des ganzen Workspace an und
validiert nicht mehr den gesamten Bestand. Geladen werden nur die betroffenen
Zeilen: Workspace-Metadaten, App, Tabelle, Feld und Datensatz einschließlich seiner
Werte. Zulässige Anfragen sind unverändert genau eine Feldwertänderung plus
optionale Datensatz-/Workspace-Zeitstempel und Client-Revision.

Begründung für die eingeschränkte Validierung: Jeder gespeicherte Workspace hat
die vollständige Validierung bereits beim Speichern bestanden. Kein Validator außer
der Wertprüfung liest Zellwerte. Formelfelder müssen leer bleiben; Workflows,
Beziehungen, Dokumente und Mind prüfen nur IDs und Definitionen, die eine
Zelländerung nicht berührt. Geprüft werden daher für die geänderte Zelle:
vorhandenes Feld derselben Tabelle, kein Formelfeld, kein Leadership-Modul,
skalarer Wert sowie gültiges JSON (kein NaN/Infinity). Ein Bestand, der außerhalb
des Servers ungültig verändert wurde, wird dadurch bei einer Zelländerung nicht mehr
vollständig zurückgewiesen; dafür bleiben `platform_hardening.py inspect` und die
Startprüfung des gehärteten Servers zuständig.

Unverändert bleiben SQLite-`quick_check` und Fremdschlüsselprüfung vor jedem
Schreiben, Replay-/Revision-/Cursorprüfung, automatisches Backup, Gerätebeleg und
die gemeinsame Transaktion aus Zellwert, Zeitstempel, Ereignis, Audit,
Sync-Journal und Geräte-Revision. Die Metadatenzeile wird mit dem exakt gelesenen
Text verglichen, sodass ein zwischenzeitlicher Schreibvorgang den Commit abbricht.
Listenpositionen werden nur verwendet, wenn die gespeicherte Position eindeutig ist
und genau so viele kleinere Positionen existieren; sonst entscheidet der bisherige
Pfad. Ebenso bei nicht kanonischen Altmetadaten, Formel- oder Leadership-Zellen,
unbekannten Feldern/Indizes und ungültigen Werten. Diese Rückfälle erfolgen, bevor
etwas geschrieben, ein Gerät registriert oder ein Backup erstellt wird. Ein
Rückfall verwendet unverändert vollständiges Lesen, Patch, Validierung und den
bisherigen Einzelzellen- oder allgemeinen Writer; Fehlermeldungen und
Statuscodes bleiben dadurch gleich. Schema 29, Sync-Protokoll und Journalformat
sind unverändert.

Dabei wurde der Test-Handler realistischer gemacht: `send()` gibt wie im echten
Server `None` zurück, und jede Anfrage muss genau eine Antwort erzeugen.

`CELL_SYNC_TARGETED_RESULT.json` vergleicht den vorherigen mit dem neuen Stand
auf derselben Maschine (Linux-Container, Python 3.13, SQLite 3.53; Median aus fünf
Vorgängen, 25.000 Datensätze mit zehn Feldern, 1.000 Notizen, Änderung an der
letzten Zeile mit beiden Zeitstempeln). Die absoluten Zeiten sind nicht mit den
macOS-Werten oben vergleichbar.

| Verarbeitung | Vorher (Einzelzellenpfad) | Nachher |
| --- | ---: | ---: |
| Vollständige Workspace-Lesevorgänge | 1 (443 ms) | 0 |
| Integritätsprüfungen (vorher im Lesen enthalten) | – | 96 ms |
| Betroffene Zeilen lesen | – | 29 ms |
| Patch anwenden | 145 ms | – |
| Vollvalidierung | 78 ms | – |
| Automatisches SQLite-Backup | 125 ms | 146 ms |
| Commit | 56 ms | 45 ms |
| Handler insgesamt | 885 ms | 315 ms |

Der allgemeine Pfad bleibt unverändert (2.507 ms vorher, 2.560 ms nachher). Die
Handler-Gesamtzeit des Einzelzellenpfads sinkt um rund 64 %. Größte verbleibende
Anteile sind Backup und Integritätsprüfung. Mit verschlüsselten Backups
(`FORGE_BACKUP_KEY_FILE`) prüft das Backup den Snapshot weiterhin vollständig
einschließlich Lesen und Validierung; dort fällt die Einsparung entsprechend
kleiner aus. Kein HTTP-Transport, keine Anmeldung, kein Browser-Rendering.

Validierung in dieser Umgebung:

- `test_cell_sync.py`, 15 Tests: zusätzlich exakter Vergleich mit dem allgemeinen
  Writer für verschachtelte Positionen (zweite App, zweite Tabelle, letzter
  Datensatz), unregelmäßige Positionen, unbekannte Indizes, ein konkurrierender
  Schreibvorgang zwischen Lesen und Commit sowie gleichwertig umformatierte
  Metadaten zwischen Lesen und Commit.
- `run_tests.py`: 47 von 48 Suiten bestanden, einschließlich der Python-Browser-
  Suiten. `test_server.py` scheitert in dieser Umgebung unverändert auch mit dem
  Ausgangsstand, weil keine private LAN-Adresse vorhanden ist.
- `test_capacity.py --http` (großer Zwei-Client-Sync) und
  `test_server_real_browser.js` mit Chromium 158 gegen den gehärteten Server
  bestanden; alle fünf beobachteten Einzelzellen-Commits liefen über den neuen
  Pfad. Der Testbeobachter zählt jetzt `_commit_cell` und den gezielten Pfad.
- `tests/run.py`: Integration und JS-Unit bestanden. In den Playwright-Browser-
  Tests (`tests/browser`) schlagen in diesem Container wechselnd bis zu fünf
  Tests aus `core.test.js` fehl, im Ausgangsstand identisch; das ist ein
  vorhandenes Zeitverhalten dieser Umgebung, keine Folge dieser Änderung.

Nicht erneut durchgeführt: Apple-, Safari- und SQLCipher-Abnahmen.

```sh
python3 test_cell_sync.py
python3 benchmark_cell_sync.py --repeats 5
```

## Browser-/Server-Abnahmestand für die 3.1-Entwicklung

`SERVER_BROWSER_RESULT.json` dokumentiert einen bestandenen vollständigen Lauf mit
Chromium 151 im Headless-Modus gegen den echten authentifizierten gehärteten
Python-Server. Verwendet wurden eine temporäre SQLite-Datenbank, echte HTTP-Aufrufe,
echtes IndexedDB und ein persistentes Chromium-Testprofil mit Service Worker.
Der Bestand umfasst 25.000 Datensätze mit zehn Feldern und 1.000 Notizen mit
zusammen vier Millionen Textpositionen. Es wurden keine Netzwerkantworten oder
Speicheroperationen simuliert. Ein ausschließlich protokollierender Testbeobachter
bestätigte fünf tatsächlich ausgewählte Einzelzellen-Commits.

Bestandene Abläufe:

- Datensatz über die Oberfläche ändern und am authentifizierten Server bestätigen.
- Zwei getrennte Browserprofile bearbeiten dieselbe Zelle offline. Beide Werte
  bleiben bei der Konflikterkennung erhalten; erst die explizite Dialogauswahl
  übernimmt den gewählten Wert.
- Zwei Fenster im selben Profil: ein veralteter IndexedDB-Stand wird gesperrt und
  kann die neuere lokale Änderung nicht überschreiben. Diese bleibt nach Neuladen
  und anschließender Synchronisation erhalten.
- Serverprozess beenden und mit derselben SQLite-Datei erneut starten; danach
  funktioniert weitere Bearbeitung und Synchronisation über die Oberfläche.
- Server und kompletten Chromium-Prozess beenden. Das persistente Browserprofil
  offline neu starten und die App aus dem Service-Worker-Cache öffnen; eine Zelle
  offline über die Oberfläche bearbeiten. Nach erneutem vollständigem
  Offline-Browserneustart bleibt die noch nicht synchronisierte Änderung erhalten.
- Server wieder starten und Verbindung herstellen: die Offline-Änderung wird
  genau einmal übertragen. Erneutes Laden erzeugt keine zusätzliche Revision.
- Alle 250.000 fachlichen Zellwerte und sämtliche Notiztexte abschließend mit dem
  Sollbestand vergleichen; SQLite-Integrität prüfen. Keine JavaScript-Laufzeitfehler.

Dabei wurde ein bestehender Fehler korrigiert: Die bestätigte Konfliktauswahl
konnte verloren gehen, wenn bereits ein Hintergrundabgleich lief. Die Auswahl
wartet jetzt dessen Abschluss ab. Eine Kopie des angezeigten lokalen und entfernten
Konfliktstands wird vor der Übernahme nochmals mit dem aktuellen Konflikt verglichen.
Bei verändertem Stand wird die Auswahl nicht wiederverwendet; die Oberfläche
fordert eine erneute Prüfung. `test_conflict_resolution.js` prüft diesen Ablauf
deterministisch einschließlich geänderter und bereits erledigter Konflikte.
Die Korrektur ist in Web-HTML und Apple-HTML-Ressource bytegleich enthalten;
der aktuelle Service-Worker-Cache heißt `forge-shell-v30-nexus4`.

Illustrative Einzelmessungen: Start des großen Bestands im Servermodus 1,47 s;
erster Bearbeitungsablauf einschließlich Navigation, Formularbedienung,
Synchronisationsschaltfläche und abschließender Serverprüfung 3,23 s;
Offline-Kaltstart nach Browserprozess-Neustart 230 ms. Das sind andere Messgrenzen
als beim Handler-Benchmark; insbesondere sind 3,23 s keine isolierte
Server-Schreibzeit. Die Oberfläche wurde zusätzlich anhand
`SERVER_BROWSER_DESKTOP.png` visuell geprüft. Das JSON-Protokoll enthält die
SHA-256-Prüfsummen der tatsächlich geprüften HTML-Datei und des Service Workers.

Reproduktion mit Node-Playwright, passendem Chromium und Python:

```sh
node test_conflict_resolution.js
node test_server_real_browser.js --report SERVER_BROWSER_RESULT.json
```

Bei separat installierten Abhängigkeiten `NODE_PATH`, `PLAYWRIGHT_BROWSERS_PATH`
und bei Bedarf `FORGE_PYTHON` setzen. Die Browserprüfung benötigt Loopback-Ports,
Browserprozess-Starts und Schreibrechte für temporäre Profile. Sie ist unter
`run_acceptance.py --real-browser` eingebunden; der gezielte Konflikttest läuft
auch in `run_tests.py`. Die Testserver, Zugangsdaten und Browserprofile werden
anschließend entfernt. Vorhandene persönliche Daten werden nicht geöffnet.

Weiterhin ausstehend sind Safari, iOS/iPadOS, der Start einer tatsächlich
installierten PWA über den Betriebssystem-Launcher sowie Apple-Build/Signierung
und native Speichergrenzen. Der bestandene Desktop-Chromium-Kaltstart ersetzt
diese Geräteabnahmen nicht. Vorhandene historische 3.0-Abnahmeberichte bleiben
historische Ergebnisse; dieser Stand ist noch keine vollständige
Produktionsfreigabe für 3.1.

## Apple-Teilabnahme und native Kapazität

macOS- und iOS-Simulator-Target kompilieren jetzt unter Xcode 27.2 mit deaktivierter
Signierung. Ein vorhandener Compilerfehler im WebKit-Callback von `FORGEApp.swift`
wurde korrigiert. Es wurde keine App installiert und keine persönlichen
App-Daten geöffnet. Die Build-Prüfung erzeugt und entfernt temporäre Build-Dateien.

Alle fünf nativen Kern-/Bridge-Suiten bestehen: tatsächliches Swift/SQLite,
WebCrypto/Tresor mit echter SQLite-Bridge, große Kapazitätsprüfung, Dateiexport sowie
Chromium-UI mit echter SQLite-Bridge. Die letzte Suite simuliert die WK-Bridge und
Serverantworten; sie ist kein tatsächlicher WKWebView- oder iPhone-Laufzeittest.
Details stehen in `AppleRuntime/Tests/APPLE_ACCEPTANCE.md`, das Ergebnis in
`AppleRuntime/Tests/APPLE_ACCEPTANCE_RESULT.json`.

Der große Testbestand kann jetzt auch als verschlüsseltes Server-Envelope und
als verschlüsselte Outbox gespeichert werden. Die frühere Ablehnungsprüfung ist
in `AppleRuntime/Tests/NATIVE_CAPACITY_BEFORE_CHUNKS.json` erhalten.

| Datenstand | Größe | Aktuelles Speicherergebnis |
| --- | ---: | --- |
| Lokaler Workspace | 13,0 MiB | inline gespeichert |
| Verschlüsselter lokaler Workspace | 18,8 MiB | inline gespeichert, Neustart bestanden |
| Unverschlüsseltes Server-Envelope | 26,0 MiB | inline gespeichert |
| Verschlüsseltes Server-Envelope | 37,7 MiB | in Chunks gespeichert |
| Vollständige Server-Outbox, unverschlüsselt | 52,1 MiB | im Verschlüsselungstest enthalten |
| Verschlüsselte Server-Outbox | 75,4 MiB | 76 Chunks, Passwortwechsel und Neustart bestanden |

Große logische Zeilen werden im nativen SQLite-Backend transparent auf maximal
1 MiB große Blöcke verteilt. Der Hauptdatensatz enthält eine Markierung, der
zugehörige Kopf Generation, Gesamtgröße, Blockanzahl und SHA-256. Veröffentlichung,
Revision, weitere Zeilen eines CAS-Batches und das Entfernen alter Generationen
liegen in einer SQLite-Transaktion. Fehlende, falsch sortierte oder inhaltlich
beschädigte Blöcke werden abgewiesen; Teilstände werden nicht zurückgegeben.

Die bisherigen Inline-Zeilen bis 32 MiB bleiben unverändert lesbar und werden
nicht beim Öffnen umgeschrieben. Bei einer großen bestätigten Änderung erfolgt
die Umstellung atomar. Ältere Binärdateien können die absichtlich ungültige
UTF-8-Markierung nicht als leeren Workspace interpretieren und brechen das Lesen
ab. Vor Nutzung großer nativer Stände daher alle nativen Apps auf den neuen Build
aktualisieren; ein ungeprüftes Downgrade kann diese Stände nicht öffnen. Das
Workspace-/Bridge-Zeilenformat bleibt gleich, der Server-Schemastand bleibt 29.
Die neuen Tabellen betreffen ausschließlich die separate native `primary.sqlite`.

Die logische Obergrenze beträgt unter Apple CryptoKit 96 MiB pro Wert und 256 MiB
für einen Batch einschließlich erwarteter und neuer Werte. Das ersetzt die
bisherigen logischen 32-/128-MiB-Grenzen; die Daten werden dabei tatsächlich
aufgeteilt, nicht als größere Einzel-BLOBs gespeichert. Mehrfachlesevorgänge
prüfen die Gesamtgröße vor der Rekonstruktion und verwenden einen konsistenten
SQLite-Snapshot. Portable Tests ohne CryptoKit behalten die 32-MiB-Grenze und
führen die große Chunk-Kapazitätsprüfung nicht aus.

Geprüft wurden bestehende Inline-Daten, UTF-8-Zeichen über Blockgrenzen, veraltete
CAS-Versuche, Scope-Trennung, Fehler beim Schreiben von Blöcken und beim Publizieren
des Kopfes, Entfernen alter Generationen und Rückkehr zu kleinen Inline-Werten.
Ein Testprozess wurde während eines echten mehrzeiligen Chunk-Schreibvorgangs
mit SIGKILL beendet; danach stellte SQLite den vorherigen Stand ohne teilweise
veröffentlichte Generation wieder her. Der große verschlüsselte Outbox-Bestand
übersteht außerdem Passwortwechsel und Prozess-Neustart mit unveränderter
Änderungs-ID. Ein konsistentes Ciphertext-Recovery-Bundle wurde unabhängig
entschlüsselt und mit der vollständigen Arbeitskopie verglichen.

Die native WebKit-Bridge transportiert weiterhin vollständige logische Werte.
Die Chunk-Aufteilung senkt daher nicht automatisch deren Arbeitsspeicherbedarf.
Reale WKWebView-/Gerätetests mit diesen großen Werten stehen noch aus. Der native
Dateiexport verwendet jetzt einen eigenen Blocktransfer (siehe unten).
Gelöschte Generationen werden logisch entfernt; SQLite kann die freigegebenen
Seiten wiederverwenden, ohne dass die Datei sofort kleiner wird.

Offen bleiben tatsächliche App-/WKWebView-Laufzeit, signierte Keychain-/Biometrie-
Prüfung und physische iPhone-/iPad-Abnahme. Kompilierbarkeit und bestandene
Speicher-/Bridge-Tests sind keine vollständige native Produktfreigabe.

## Native Dateiexporte über 32 MiB

Die aktualisierte Apple-Runtime akzeptiert Dateien bis 256 MiB. JavaScript sendet
höchstens 1 MiB Nutzdaten je Bridge-Aufruf; die native Seite schreibt diese direkt
in eine private temporäre Datei. Jeder Block wird per SHA-256 geprüft, der Abschluss
prüft zusätzlich das Blockmanifest, die Gesamtgröße und die erneut gelesene Datei.
Erst danach erscheint der native Exportdialog. Auf dem Mac wird eine geprüfte Kopie
auf dem Zielvolume vorbereitet und eine vorhandene Datei koordiniert ersetzt; auf
iOS übernimmt der systemeigene Dateiexport-Picker die Kopie. Speichern und Teilen
erfordern weiterhin die Ziel- bzw. Empfängerauswahl durch den Nutzer.

Während der Übertragung werden Fortschritt und Abbruch angezeigt. Abbruch, Sperre,
Navigation oder WebKit-Prozessende verwerfen den laufenden Transfer. Nach einem
Prozessabbruch räumt die nächste Exportinitialisierung eigene Dateien nicht mehr
laufender Prozesse auf. Fremde Ordner und Exporte lebender Prozesse bleiben erhalten.
Alte native Runtimes unterstützen weiterhin kleine Exporte bis 32 MiB; große Dateien
verlangen ausdrücklich die aktualisierte App.

`AppleRuntime/Tests/NATIVE_EXPORT_RESULT.json` dokumentiert einen tatsächlich über
die Swift-Dateiimplementierung exportierten verschlüsselten Outbox-Backupbestand
mit 25.000 Datensätzen und 1.000 Notizen: rund 75,4 MiB, 76 Blöcke, maximal 1 MiB
Nutzdaten bzw. rund 1,34 MiB JSON pro Aufruf. Gespeicherte Datei, SHA-256 und unabhängige
Recovery stimmen mit dem vollständigen Envelope und der Arbeitskopie überein.
Geprüft sind außerdem Abbruch, fehlerhafte Bestätigungen, beschädigte/fehlende oder
doppelte Blöcke, Prozessabbruch, atomarer Dateiersatz und Kompatibilität kleiner
Exporte. Der Test simuliert die WK-Nachrichtenübertragung; native Dateidialoge,
signierte Sandbox und physische Geräte sind damit noch nicht abgenommen.

Der Exporttransfer vermeidet eine einzelne große Base64-Bridge-Nachricht. Die
ursprünglichen Exportdaten und der Blob können weiterhin vollständig im
JavaScript-Speicher liegen; dies ist keine Garantie für 256-MiB-Exporte auf jedem Gerät.

## Entwicklungsstand: Sync-Abfragen ohne vollständiges Lesen

Jeder verbundene Client fragt `GET /api/sync` alle fünf Sekunden ab. Bisher las der
Server dafür jedes Mal den gesamten Workspace einschließlich SQLite-Integritätsprüfung,
auch wenn sich nichts geändert hatte. Jetzt liest er zuerst nur die Metadatenzeile
und, falls der Client zurückliegt, die fehlenden Journal-Einträge; beides in einer
Lesetransaktion. Der vollständige Workspace wird nur noch für Snapshot-Antworten
gelesen (erste Verbindung, anderer Stream, Journal-Lücke, unbekannter Cursor).
Antworten sind inhaltlich identisch mit dem bisherigen Verhalten; Protokoll, Client,
Apple-App und Schema 29 bleiben unverändert.

Bewusste Änderung: Abfragen ohne Snapshot führen keine SQLite-Integritätsprüfung mehr
aus. Sie verändern nichts; Schreibvorgänge, Serverstart, Backups und
`platform_hardening.py inspect` prüfen weiterhin.

`SYNC_PULL_BENCHMARK_RESULT.json` (25.000 Datensätze, 1.000 Notizen, Median aus fünf
Läufen, Linux-Container, ohne HTTP):

| Abfrage | Bisher | Jetzt |
| --- | ---: | ---: |
| Client aktuell | 471 ms | 10 ms |
| Client eine Revision zurück | 491 ms | 12 ms |

Die verbleibenden rund 10 ms entfallen überwiegend auf das Parsen der Metadatenzeile,
die auch Wiki-Notizen und Dokumentmetadaten enthält. Bei zwei Clients im Leerlauf war
der einzelne Serverprozess bisher rund 18 % der Zeit mit Abfragen belegt.

Dabei korrigierte Tests: Die Release-Prüfung in `tests/integration/test_operations.py`
kopiert jetzt auch `web/`. Die drei Server-Backup-CLI-Tests verwendeten den
Serverordner, nachdem dieser bereits gelöscht war; sie wurden bisher nur übersprungen
(ohne `cryptography`) und laufen jetzt mit eigenem Ordner.

Validierung: `test_sync_pull.py` (fünf Tests über den echten GET-Handler: aktueller
Client, ein bis drei Revisionen zurück mit Rekonstruktion, alle Snapshot-Fälle,
Journal-Lücke, leere Datenbank, keine offene Transaktion auch bei Fehlern) vergleicht
jede Antwort mit der bisherigen Implementierung und zählt vollständige Lesevorgänge.
`run_tests.py` 49 von 50 Suiten (`test_server.py` ohne LAN-Adresse wie bisher),
`test_capacity.py --http`, `test_server_real_browser.js` sowie alle 102
Integrationstests von `tests/run.py` bestanden; die Playwright-Suiten zeigen die
bekannten wechselnden Ausfälle.

```sh
python3 test_sync_pull.py
python3 benchmark_sync_pull.py --report SYNC_PULL_BENCHMARK_RESULT.json
```

## Entwicklungsstand: Datensatz-Operationen ohne vollständiges Lesen (Stufe B)

Der gezielte Pfad von `POST /api/sync` ist nicht mehr auf eine einzelne Zelle
beschränkt. Er ersetzt den Einzelzellenpfad aus „Einzelzellen-Sync ohne vollständiges
Lesen“ (die dortigen Grundsätze gelten weiter) und verarbeitet unverändert das
bestehende Patch-Format der Clients:

- beliebig viele Zellwerte setzen oder entfernen, in beliebigen Datensätzen und Tabellen,
- weitere Datensatzschlüssel wie `updatedAt` setzen oder entfernen (nicht `id`/`values`),
- Datensätze einfügen und löschen (Splice auf die Datensatzliste), auch kombiniert;
  bestehende Datensätze, die ein kanonischer Diff im ersetzten Bereich erneut sendet,
  gelten als Aktualisierung,
- Workspace-`updatedAt` und Client-Revision.

Der Server spielt den Patch der Reihe nach nur auf den berührten Tabellen nach. Je
Tabelle lädt er die Datensatz-IDs in Positionsreihenfolge und nur die berührten
Datensätze vollständig. Geprüft wird alles, was solche Operationen verändern können:
eindeutige, gültige IDs neuer Datensätze im ganzen Workspace (Apps, Tabellen, Felder,
Datensätze), Feldzugehörigkeit und skalare Werte, leere Formelfelder, gültiges JSON
sowie Workflow-Werte, die auf einen gelöschten Datensatz verweisen. Das Journal wird
mit dem kanonischen Diff-Algorithmus berechnet; unberührte Datensätze stehen dabei als
identische Platzhalter in alter und neuer Liste und werden für Splice-Einträge bei
Bedarf nachgeladen. Ereignisse folgen derselben Sortierung wie bisher.

Weiterhin über den allgemeinen Pfad (vollständig lesen, anwenden, validieren):
Schema-, App- und Tabellenänderungen, Ansichten, Dashboards, Dokumente, Mind,
Workflows, Leadership-Modul, Verschieben zwischen Tabellen, erneut eingefügte IDs,
unregelmäßige Positionen, nicht kanonische Altmetadaten und jede ungültige Anfrage.
Alle Rückfälle erfolgen, bevor etwas geschrieben, ein Gerät registriert oder ein
Backup erstellt wird; Statuscodes und Fehlermeldungen bleiben dadurch gleich.

`SYNC_OPS_BENCHMARK_RESULT.json` (25.000 Datensätze, 1.000 Notizen, Median aus drei
Läufen, Linux-Container, einschließlich automatischem SQLite-Backup, ohne HTTP):

| Vorgang | Allgemeiner Pfad | Datensatz-Pfad |
| --- | ---: | ---: |
| Eine Zelle | 2.559 ms | 409 ms |
| Zehn Zellen in zehn Datensätzen | 2.646 ms | 390 ms |
| Datensatz am Ende einfügen | 2.797 ms | 343 ms |
| Datensatz in der Mitte löschen | 2.680 ms | 392 ms |
| Datensatz am Anfang einfügen (alle Positionen verschieben sich) | 2.487 ms | 417 ms |

Größte verbleibende Anteile sind Backup und SQLite-Integritätsprüfung.

Validierung: `test_sync_ops.py` vergleicht beide Pfade auf identischen Workspace,
Datensatzzeilen, Ereignisse, Audit und Journal, unter anderem für 120 zufällige
Client-Bearbeitungen (Zellen, Zeitstempel, entfernte Werte, Einfügen an beliebiger
Stelle, Löschen mit Leeren von Verweisen wie im Client), weit auseinanderliegendes
Einfügen und Löschen, sowie Ablehnungen (doppelte, reservierte oder Feld-IDs,
unbekannte Felder, verschachtelte Werte, gespeicherte Formelwerte, Workflow-Verweis
auf gelöschten Datensatz) ohne Zustandsänderung. Ein einmaliger zusätzlicher Lauf mit
2.000 Zufallsfällen und bis zu 25 Bearbeitungen je Patch ergab keine Abweichung.
`run_tests.py` 50 von 51 Suiten (`test_server.py` ohne LAN-Adresse wie bisher),
`test_capacity.py --http`, `test_server_real_browser.js` und alle 102
Integrationstests bestanden; die Playwright-Suiten zeigen nur die bekannten
wechselnden Ausfälle.

```sh
python3 test_sync_ops.py
python3 benchmark_sync_ops.py --report SYNC_OPS_BENCHMARK_RESULT.json
```

## Entwicklung: HTML aus Quellen bauen

`FORGE_Studio_1.0.html` und die bytegleiche Apple-Ressource
`AppleRuntime/Resources/FORGE.html` werden aus Quellen erzeugt. Änderungen gehören
in die Quelldateien, danach:

```sh
python3 build_html.py           # beide Dateien neu schreiben
python3 build_html.py --check   # Exit-Code 1, wenn eine Datei nicht den Quellen entspricht
```

Quellen:

| Pfad | Inhalt |
| --- | --- |
| `web/parts.txt` | Reihenfolge aller CSS- und Skriptteile (= Ausführungsreihenfolge) |
| `web/shell.html` | HTML-Gerüst mit Platzhaltern für CSS, Leadership-App und Skript |
| `web/base.css`, `web/control-center.css` | Grundlayout und Sync-Kontrollzentrum |
| `web/leadership.html` | Project Leadership OS; wird beim Bau Base64-kodiert eingebettet |
| `web/core/*.js` | App-Kern ohne eigene Moduldatei: Repository, SQLite/Leadership, Zustand, Navigation, Ansichten, Einstellungen, Sync-Status, Start |
| `*.js`, `*.css` im Hauptordner | Fachmodule; dieselben Dateien laden die Node-Tests direkt |

Damit testen Node-Tests, die Moduldateien laden, jetzt nachweislich den
ausgelieferten Code. Vorher wichen fünf Moduldateien vom Inhalt der HTML-Datei ab
(`factory-designer.js`, `health-center.js`, `knowledge-center.js`,
`security-center.js`, `sync-client.js`); die HTML-Datei war der ausgelieferte und
neuere Stand und wurde übernommen. `sync-client.js` bestand in der HTML-Datei aus
zwei getrennten Bereichen; der lokale Umschlag `OfflineServerAdapter` liegt jetzt in
`sync-adapter.js`.

Einzige inhaltliche Abweichung der neu gebauten Datei: `native-bridge.js` steht
jetzt vor statt innerhalb von `primary-storage.js`. Beide Module sind unabhängig;
nach Rückgängigmachen dieser Umstellung ist die Datei bytegleich mit dem vorherigen
Stand. Ein Service-Worker-Cache-Wechsel ist nicht nötig, weil die Seite online
immer zuerst vom Server geladen wird.

Prüfungen: `test_build_html.py` (aktueller Stand, jedes Modul genau einmal,
Base64-Roundtrip, Erkennung geänderter Quellen, Ablehnung doppelter, fehlender oder
ausbrechender Pfade sowie von `</script>` in Skriptteilen). Die CI führt
`build_html.py --check` vor den Tests aus. In dieser Umgebung bestanden zusätzlich
`run_tests.py` (48 von 49 Suiten, `test_server.py` wie zuvor ohne LAN-Adresse),
`test_server_real_browser.js` und die Integrations-/Unit-Tests von `tests/run.py`.
Die Playwright-Suiten zeigen dieselben wechselnden Ausfälle wie der Ausgangsstand.
Die nativen Apple-Tests benötigen Swift und liefen hier nicht.

## Entwicklung: Servervarianten über Settings statt Monkey-Patching

Die drei Startskripte unterscheiden sich nur noch in einem ausdrücklichen
`FORGE_Server.Settings`-Objekt, das sie einmal mit `FORGE_Server.configure()` aktivieren:

| Feld | `FORGE_Server.py` | `FORGE_NodeRED.py` | `FORGE_Hardened.py` |
| --- | --- | --- | --- |
| `connect` | SQLite | SQLite | SQLite oder SQLCipher (`FORGE_SQLCIPHER_KEY_FILE`) |
| `backup` | SQLite-Snapshot | SQLite-Snapshot | SQLite, AES-256-GCM (`FORGE_BACKUP_KEY_FILE`) oder SQLCipher |
| `handler` | `Handler` | Node-RED-`Gateway` | gehärtetes `Gateway` |
| `require_auth` | nur mit `--auth`/`--lan` | nur mit `--auth`/`--lan` | immer |
| `database_encryption`, `backup_encryption` | `none` | `none` | aus den Schlüsseldateien |

Bisher ersetzte der gehärtete Server beim Start `core.connect`, `core.read`,
`core.backup` und `core.Handler`, hielt Schlüssel in Modulvariablen und hängte `--auth`
an `sys.argv` an. Jetzt gilt:

- `FORGE_Server.connect()` und `backup()` delegieren an die aktiven Settings;
  `configure()` prüft Werte und Kombinationen (z. B. SQLCipher-Datenbank nur mit
  SQLCipher-Snapshots), die Settings sind unveränderlich.
- `FORGE_Hardened.settings_from_env()` wertet die Schlüsselvariablen aus und ist ohne
  Serverstart testbar; `aes_backup()`/`cipher_backup()` sind eigene Backup-Strategien.
  Health- und Security-Antworten lesen die Verschlüsselungsart aus den Settings; ihre
  Inhalte sind unverändert.
- Es gibt nur noch einen Leser: der bisher nur im gehärteten Server eingesetzte
  schnelle Leser ist jetzt `FORGE_Server.read`; `platform_hardening.read_fast` bleibt
  als Alias. Für den einfachen Launcher ändert sich dadurch höchstens die
  Schlüsselreihenfolge innerhalb von `values` in JSON-Antworten, nicht der Inhalt.
- `FORGE_Server.main(argv)` liest Handler und Anmeldepflicht aus den Settings.

Validierung: `test_settings.py` (Standardwerte und Delegation, Ablehnung ungültiger
Settings ohne Änderung der aktiven, Settings des gehärteten Servers aus allen
Schlüsselkombinationen einschließlich Fehlerfällen, AES-Backup schreibt nur
verschlüsselte Dateien, Node-RED-Launcher wählt seinen Handler über Settings,
Leser gleich dem ursprünglichen Leser auf dem großen Bestand). Der Lesertest in
`test_hardening_storage.py` vergleicht nun mit diesem ursprünglichen Leser.
`run_tests.py` 51 von 52 Suiten (`test_server.py` ohne LAN-Adresse wie bisher),
Hardening-Server/-Storage/-UI, Nexus-Suiten, `test_capacity.py --http`,
`test_capacity_real_browser.js`, `test_server_real_browser.js` und alle 102
Integrationstests bestanden; Playwright-Suiten nur mit den bekannten wechselnden
Ausfällen. SQLCipher (Treiber fehlt) und Ollama liefen hier nicht.

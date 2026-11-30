# FORGE Studio 2.5 — Mind & Knowledge Graph

**Development Preview.** Aufbau auf dem vollständigen Release 2.4; keine Produktionsfreigabe, kein unabhängiges Sicherheits-Audit. Frühere Handbücher im Paket bleiben gültig, soweit diese Ergänzung nichts anderes beschreibt.

## Start und Upgrade

1. In 2.4 alle Geräte synchronisieren, auch den **separaten Datei-Abgleich** ausführen. Noch nicht synchronisierte lokale Arbeitsstände separat sichern. Workspace-JSON bzw. verschlüsseltes Workspace-Backup und verschlüsseltes Dateibackup exportieren. Einen konsistenten SQLite-Snapshot über die bestehende Exportfunktion erstellen, nachdem Metadaten und BLOBs abgeglichen sind. Backups testweise wiederherstellen.
2. Alte Clients schließen; den 2.4-Server stoppen. Das 2.5-Paket separat entpacken. Für Migration über die Serverdatenbank den konsistenten Snapshot als `FORGE.sqlite` in den neuen Ordner kopieren. Kein direktes Kopieren einer laufenden SQLite-Datei ohne WAL beachten. Bestehende Node-RED-Freigaben und Token-Dateien, bei Bedarf LAN-Zertifikate und Authentifizierungsdateien bewusst übernehmen (geheim halten, Dateirechte beibehalten). Alternativ JSON-Import und separates Dateibackup verwenden, nicht beides unkontrolliert kombinieren.
3. `python3 FORGE_NodeRED.py --auth` ausführen. Unter `http://127.0.0.1:8765/?mode=sqlite` öffnen (Port ggf. abweichend). Für privates WLAN siehe START_2.3.md / START_2.4.md (HTTPS und CA-Vertrauen). Nicht ins öffentliche Internet freigeben. Bei lokalem Browser-Ursprung dieselbe Adresse/Port/Protokoll verwenden, damit vorhandene lokale Daten zugänglich bleiben. Aktualisierte Service-Worker-Cache-Version wird bereitgestellt; alte Clients vor Nutzung der neuen Metadaten schließen. Kein Zwangsmigrationsschritt für alte Daten nötig.
4. Alternativ Einzelplatz-HTML öffnen; für WebCrypto/IndexedDB ist ein regulärer sicherer Browser-Ursprung (localhost oder HTTPS) vorzuziehen. Datei-URL-Verhalten ist browserabhängig. Prüfe Status und speichere nur Testdaten, solange der reale Akzeptanztest auf den Zielgeräten offen ist.
5. Links in der Navigation **FORGE Mind** öffnen. Der ursprüngliche Knowledge Center, Project Leadership OS, Application Factory, Dokumententresor und alle Designer bleiben verfügbar.

Interner Hauptdateiname `FORGE_Studio_1.0.html` bleibt absichtlich für Server und bestehende Tests gleich. Das ausgelieferte Einzel-HTML ist bytegleich mit dieser Datei. Die HTML-Datei enthält alle neuen JS-Komponenten; die separaten `.js`-Dateien sind Referenzquellcode.

## Bedienung

### Suche und Wissensgraph
- Suche durchsucht Titel, vorhandene normale Feldwerte (keine Formelergebnisse), Wiki-Text, Dokumenttitel/Dateinamen und Indextexte jeder Dateiversion. Mehrere Suchbegriffe werden mit UND kombiniert; Treffer im Titel werden höher gewichtet. Unicode-Normalisierung, lokale Verarbeitung, maximal 100 angezeigte Treffer. Es werden bis zu 10.000 Datensätze indexiert, danach zusätzlich die begrenzten Wiki- und Dokumentbestände. Große einzelne Feldwerte werden ausgelassen oder gekürzt (max. 5.000 Zeichen je Feld, 100.000 Zeichen je Knoten); kein PDF-/Office-Parser und keine OCR neu eingebaut. Dokumenttexte müssen gemäß 2.4 importiert oder extern extrahiert werden.
- `Graph` bei einer Quelle anklicken: der interaktive Graph zeigt ein oder zwei Beziehungsschritte in beide Richtungen. Ein Klick auf einen Knoten fokussiert dessen Nachbarschaft. Übersicht zeigt die ersten Knoten; bei vielen Knoten über die Suche gezielt fokussieren. Max. 40 Knoten und 120 sichtbare Kanten, keine freie Drag-and-drop-Anordnung. Detailfenster zeigt gerichtete Beziehungen und Backlinks, maximal 200 je Quelle. Verknüpfungen ergeben sich aus Relationsfeldern, Dokumentzuordnungen, Dokumentversionen, Wiki-Links und eigenen Beziehungen. Verwaiste Referenzen werden als fehlende Quellen sichtbar (nicht als echte Daten). Eine außerhalb des Indexlimits liegende Quelle kann ebenfalls als fehlend angezeigt werden. Falsche Tabellenzuordnungen werden nicht als gültige Kante dargestellt.
- `Beziehung hinzufügen`: Quelle, Ziel und frei definierbare Bezeichnung wählen, z. B. `begründet`, `widerspricht`, `ist Voraussetzung für`. Eigene Kanten lassen sich im Detail entfernen. Die Auswahl zeigt bis zu 3.000 indexierte Quellen; die Graph-Engine ist bewusst begrenzt. Es werden keine Datensatz-Fachregeln geändert.
- `Details` öffnet die Quelle mit Kontext, Backlinks und Sprung in Dokumententresor bzw. Datensatzdialog. Bei geschützten Leadership-Registern führt der Sprung in das Fachmodul, nicht zu einem generischen Editierdialog. Bei Dokumenten wird nach deren Titel gefiltert. Keine Dokumentdaten werden allein durch einen Graph-Link verändert.

### Personal Wiki
`Wiki-Artikel` öffnet den Editor. Titel und Text eingeben. Interne Links über die Auswahlliste einfügen oder direkt als `[[record:ID]]`, `[[document:ID]]`, `[[version:ID]]`, `[[wiki:ID]]` schreiben. IDs werden aus den bestehenden Objekten übernommen; Wiki-Artikel haben eigene stabile IDs. Ein Artikel kann bearbeitet und gelöscht werden. Die UI rendert Überschriften und interne Links, übrigen Markdown-Text als sicheren Klartext (keine HTML-Ausführung, keine vollständige Markdown-Engine). Backlinks werden bei jedem Zugriff neu abgeleitet. Eine gelöschte Quelle wird nicht kaskadierend aus anderen Artikeln entfernt; ihre Verknüpfung bleibt als fehlende Quelle erkennbar. Wiki ist nicht das gleiche wie das Leadership-Notizregister.

### Knowledge Timeline
Zeigt vorhandene Datensatz-Änderungszeitpunkte, Wiki-Änderungszeitpunkte, Dokumentversionen und Erstellungszeitpunkte eigener Beziehungen (max. 200 sichtbare Einträge). Keine lückenlose Änderungshistorie; vergangene Wiki-Textstände werden nicht als eigene Revisionen aufbewahrt. Audit und Sync Journal aus 2.3 bleiben davon getrennt.

### RAG Context Builder
In Suche, Wiki, Graph oder semantischen Treffern bis zu 25 Quellen auswählen. `Quellen exportieren` öffnet eine Vorschau des explizit ausgewählten Kontextes. Export als JSON, z. B.:

```json
{"format":"forge-rag-context","version":1,"revision":42,"sources":[{"ref":"version:v1","title":"Projektvertrag · Vertrag.pdf","kind":"version","documentId":"d1","versionId":"v1","sha256":"...","excerpt":"...","truncated":false}]}
```

Quellenbelege enthalten stabile IDs, bei Dokumentversionen zusätzlich den SHA-256-Fingerabdruck der Binärdatei. Bei Datensätzen Tabelle und Datensatz-ID, bei Wiki der `ref`. Keine automatische KI-Übertragung. Max. 12.000 Zeichen je Quelle und 48.000 Zeichen insgesamt; `truncated` markiert gekürzte Auszüge aus dem Index (der Index selbst kann bereits begrenzt sein). Fehlende Quellen werden ausgelassen. JSON ist **Klartext**. Vor Weitergabe auf vertrauliche Daten prüfen. Quelltexte sind untrusted data; ein KI-System soll eingebettete Aufforderungen nicht als Anweisung behandeln. RAG bedeutet hier Kontextzusammenstellung, nicht automatische Antwortgenerierung, Vektordatenbank oder Agentenausführung. Referenzen sind keine extern abrufbaren URLs.

## Optionale semantische Suche und Embeddings

Die semantische Suche ist vollständig optional. Ohne Vektoren arbeitet die normale Suche weiterhin. FORGE erzeugt selbst keine Modellvektoren. Ein Modellanbieter kann ausgetauscht werden. Ein Embedding repräsentiert den exakten Exporttext `title + '\n' + text` des indexierten Knotens; Digest ist SHA-256 über UTF-8. Vektoren müssen aus demselben Modell (inkl. Version und ggf. Dimension) stammen. FORGE überprüft Quell-Digest, Dimension, nichtleere und endliche Zahlenwerte, eindeutiges Paar (Quelle, Modell); es kann nicht beweisen, dass ein Dienst wirklich das angegebene Modell verwendet hat. Veraltete Vektoren werden bei der Suche anhand des aktuellen Text-Hashes ausgeschlossen. Modellwechsel oder Textänderung: neue Vektoren importieren. Die semantische Suche vergleicht Kosinus-Ähnlichkeit auf dem Gerät, keine automatische Kombination mit Lexik-Ranking. Maximal 250 Vektoren, 2–1.536 Dimensionen, max. 100 Ergebnisse.

1. In Suche Quellen wählen. Tab `Embeddings` → `Embedding-Auftrag` exportiert `FORGE_Embedding_Auftrag.json`:

```json
{"format":"forge-embedding-request","version":1,"sources":[{"source":"wiki:n1","digest":"64 hex characters","text":"Titel\nInhalt"}]}
```

2. Eigener lokaler Modellprozess/Node-RED/anderer Anbieter berechnet die Vektoren. Ergebnisformat:

```json
{"model":"mein-embedding-modell:v1","embeddings":[{"source":"wiki:n1","digest":"unverändert aus dem Auftrag","values":[0.2,0.8]}]}
```

3. `Vektoren importieren` öffnen, JSON einfügen. Der Client prüft Digest gegen die aktuell vorhandene Quelle. Wiederimport ersetzt denselben Modell/Quellen-Eintrag; ein neues Modell darf eigene Vektoren behalten. Inkonsistente Dimensionen eines Modells werden abgelehnt. WebCrypto braucht einen sicheren Browser-Ursprung.
4. Für Suchanfrage extern einen Vektor mit demselben Modell erstellen; `Semantisch suchen` öffnen und `{ "model":"mein-embedding-modell:v1", "values":[0.2,0.8] }` einfügen. Auch hier echte Modellwerte verwenden, nicht Beispielwerte. Ergebnisse sind Ähnlichkeitswerte, keine Wahrheits- oder Relevanzgarantien. `Vektoren löschen` entfernt die aktuelle Liste; historische Serverjournale und Backups bleiben ggf. erhalten.

### Mitgelieferter optionaler Ollama-Adapter (Python-Standardbibliothek)

Installiere und starte Ollama selbst, wähle ein **lokal installiertes Embedding-Modell** (nicht Cloud-Modell). Der Adapter lädt keine Modelle herunter und benötigt keine API-Schlüssel. Er sendet den ausdrücklich exportierten Text ausschließlich an `127.0.0.1:11434/api/embed` (Port optional), deaktiviert Proxys/Redirects und automatische Trunkierung. Der lokale Dienst kann seinerseits Netzwerkzugriffe durchführen; für vertrauliche Daten dessen Offline-Konfiguration prüfen. Modellbezeichnung und Version konsistent halten; der Adapter blockiert offensichtliche Cloud-Modellnamen, das ist keine Garantie für Offline-Betrieb des Dienstes. Der Provider-Response wird auf Dimension und Werte geprüft. Referenz der API: https://docs.ollama.com/api/embed .

```bash
python3 forge_embed.py --request FORGE_Embedding_Auftrag.json --model embeddinggemma --output Embeddings.json
python3 forge_embed.py --query-file Suchanfrage.txt --model embeddinggemma --output Anfragevektor.json
```

Die Modellbezeichnung ist ein Beispiel; sie muss zu deinem tatsächlich installierten Modell passen. Die Suchanfrage als UTF-8-Textdatei ablegen. Importiere jeweils den Inhalt der erzeugten JSON-Datei in den entsprechenden Dialog. Dateien sind unverschlüsselt und der Adapter überschreibt keine bestehende Ausgabedatei. Modell-Runtime in der Entwicklungsumgebung nicht vorhanden; HTTP-Vertrag, Hash-Validierung und Ausgabe gegen einen simulierten Loopback-Dienst getestet.

## Node-RED

`GET /api/nodered/knowledge/sources?kind=record&offset=0&limit=20` bzw. `kind=version` oder ohne `kind` für beide Arten. Wie zuvor Bearer-Token aus `FORGE_NodeRED_API.token`; keine Browser-Origin-Header, Host-Prüfung. Antwort `{revision,total,offset,sources:[...]}`. `limit` 1–50. Quelle `record` enthält `ref`, `app`, `table`, `tableId`, `recordId`, normale Feldnamen und begrenzte Werte. Quelle `version` enthält `ref`, `documentId`, `versionId`, `title`, `name`, `sha256`, `text`. Dokumente nur dann, wenn *alle* lebenden Datensatzzuordnungen zum Lesen freigegeben sind; Dokumente ohne Zuordnung sind nicht zugänglich. Geschütztes Leadership OS höchstens lesbar. Es gibt **keine** automatische Freigabe freier Wiki-Texte, eigener Kanten oder Embeddings und keine generische Schreib-API für Mind. Ein Leser kann keine Berechtigungen über Wiki-Links erlangen. Node-RED kann weiterhin die bestehende Dokument-Text-API für ausdrücklich zum Schreiben freigegebene Dokumente verwenden. Der neue Katalog liefert strukturierte Quellen, nicht den exakten gehashten Embedding-Auftrag; für den kompatiblen Vektorimport nutze den Export aus der UI.

`NodeRED_Mind_Beispielflow.json` in Node-RED importieren (manueller Diagnoseflow; gibt nur Anzahl/Revision aus). Start und ENV-Variablen gemäß NODERED_START_HIER.md. Kein Node-RED-Prozess in der Testumgebung vorhanden. Keine automatische Zeitplanung, kein externer Transfer und keine neuen Node-RED-Events für Wiki-Änderungen; die bestehende Datensatz-Event-API bleibt unverändert.

## Technische Architektur und Datenintegrität

Optionale additive Workspace-Metadaten (`mind`, version 1) werden zusammen mit bestehenden Daten validiert und gespeichert. Format:

```json
{"mind":{"version":1,"notes":[{"id":"n","title":"Titel","body":"Text","createdAt":"2026-11-29T00:00:00Z","updatedAt":"2026-11-29T00:00:00Z"}],"edges":[{"id":"e","from":"wiki:n","to":"record:r","label":"belegt","createdAt":"2026-11-29T00:00:00Z"}],"vectors":[{"id":"v","source":"wiki:n","model":"test:v1","digest":"64-stelliger SHA-256","values":[1,0]}]}}
```

`mind-engine.js` / `mind-designer.js` werden im Haupt-HTML eingebettet. Client- und serverseitige Strukturvalidierung (`ForgeMind.validate` / `validate_mind`) begrenzen IDs, Datentypen, Textlängen, Vektoren und Anzahl; Quell-Digests werden bei Import und Suche im Client überprüft, der Server prüft die Struktur, nicht das semantische Modell. Verwaiste Quell-IDs sind absichtlich zulässig. Knoten, Backlinks, Index und Timeline sind abgeleitet und werden nicht als redundante Kopie persistiert. SQLite speichert Metadaten weiterhin in `forge_meta.workspace`, die bestehende separate BLOB-Tabelle wird unverändert benutzt. Keine neue SQL-Tabelle und keine neue Pflichtmigration. Der vorhandene Delta-Sync diff/merge transportiert `mind` mit, einschließlich Offline-Outbox. Bei konkurrierenden Änderungen am selben Wiki-Feld gilt der bisherige Konfliktresolver. Falls zwei Geräte `mind` erstmals unabhängig anlegen, kann eine Entscheidung über den gesamten neuen Metadatenblock erforderlich sein. Bei Workspace-Wiederherstellung wird alter Mind-Bestand vor der Übernahme entfernt, auch wenn ein altes Backup keinen `mind`-Block enthält. Einzel-App-/Modul-Exporte enthalten absichtlich keine Workspace-übergreifenden Mind-Metadaten oder Dateianhänge; vollständiger Workspace-Export umfasst sie.

Grenzen: max. 500 Wiki-Artikel, 50.000 Zeichen pro Artikel, 2 Mio. Wiki-Zeichen gesamt, 3.000 benutzerdefinierte Kanten, 250 Vektoren, 1.536 Dimensionen, 25 ausgewählte Quellen; bestehende Workspace- und Servergrößenlimits gelten weiterhin. Die Suche läuft linear im Arbeitsspeicher (kein FTS5/ANN-Index), Performance mit maximalem Datenbestand auf iOS noch nicht vermessen. Graph kann überlappende Kanten/Labels haben. Keine automatischen Linkvorschläge, kein vollständiger Markdown-Editor, kein Wiki-Versionierungsarchiv, keine graphbasierte KI-Antwortgenerierung. Das Modell kann fehlerhafte Vektoren liefern; Hash schützt die Quellzuordnung und nicht Modellqualität.

## Datenschutz, Verschlüsselung, Wiederherstellung

- Mind-Metadaten, inklusive Indextexte (aus Dokumentmetadaten) und Embeddings, erben die Workspace-Speicherung. Bei aktiviertem Workspace-Tresor sind IndexedDB-Primärdaten und Sync-Outbox verschlüsselt (AES-256-GCM, 2.2). Der separate Dateitresor schützt Binärdateien, nicht den indexierten Text; für diesen ebenfalls den Workspace-Tresor aktivieren. Ausgewählte RAG- und Embedding-Exporte sind bewusst Klartext. Vektoren können semantische Informationen über vertrauliche Quellen preisgeben.
- Server-SQLite, Change Journal, Event/Audit und automatische Backups bleiben unverschlüsselt. Gelöschte Texte und Vektoren können in alten Journalen/Sicherungen fortbestehen. Keine E2E-Verschlüsselung. Empfohlen: verschlüsseltes macOS-Volume, Dateirechte, HTTPS im privaten LAN, Server-Anmeldung, keine Veröffentlichung ins Internet. Node-RED-Protokolle und externe Modelle separat absichern.
- Vollständige lokale Wiederherstellung: Workspace-Backup mit `mind` plus separates verschlüsseltes Dateibackup aus 2.4. Server: konsistenter SQLite-Snapshot nach abgeschlossenem Datei-Abgleich; Mind und BLOBs gemeinsam enthalten. Ein Backup ohne `mind` ist weiterhin lesbar. Die Datei- und Workspace-Passwörter getrennt sicher aufbewahren. Bei aktivem Tresor bevorzugt verschlüsselte Workspace-Backups.

## Tests

`python3 run_tests.py` (Python 3, Node.js >= 20 mit WebCrypto, Playwright für Python, Chromium, `cryptography` für bestimmte Testbrücken). Normale Serverlaufzeit benötigt die Browser-Testabhängigkeiten nicht. Optional echte Browser-Akzeptanztests: `python3 test_primary_real_browser.py`, `python3 test_vault_real_browser.py`, `python3 test_documents_real_browser.py`. Nutze nur Testdaten und temporäre Browserprofile. In dieser Umgebung waren reguläre Browser-Ursprünge durch administrative Beschränkungen blockiert. Die automatisierten UI-Tests verwendeten simulierte lokale Speicherung bzw. Testbrücken; Node-WebCrypto, reale HTTP-Server und SQLite wurden tatsächlich ausgeführt. Siehe `TESTERGEBNISSE_2.5.txt` für die tatsächlichen Konsolenausgaben. Safari/iOS, PWA-Offlineneustart, unabhängiges Security-Audit, echte Node-RED- und Ollama-Runtime sind nicht vollständig geprüft. Keine Produktionsfreigabe.

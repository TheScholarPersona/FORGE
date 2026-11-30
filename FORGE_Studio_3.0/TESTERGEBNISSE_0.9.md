# FORGE Studio 0.9 – Testprotokoll

Neun Testsuiten ausgeführt, ohne fehlgeschlagene Assertions im abschließenden Lauf.

| Test | Ergebnis |
|---|---|
| `node test_merge.js` | PASS: unabhängige Änderungen, Konflikte, Löschung, Reihenfolge, Rollback |
| `node test_formula.js` | PASS: Berechnungen, Bedingungen, Datumsfunktionen, Lookups, Aggregationen, Zyklen, sichere Grammatik |
| `python test_server.py` | PASS: echter HTTP-/HTTPS-Server, Authentifizierung, Revisionen, CSRF, Backup, SQLite |
| `python test_client.py` | PASS: simulierte zwei Clients, Persistenz, Reopen, Sync-Konflikte |
| `python test_leadership.py` | PASS: Cockpit, Projekt, Aufgabe, 20 Register, Backup-Import, Merge, SQLite, Mobil |
| `python test_graph.py` | PASS: Schema-Graph, Suche, Drag-and-drop, Beziehungen, SQLite, Mobil |
| `python test_views.py` | PASS: sechs Ansichten, Kanban, Persistenz, Merge, Leadership, Mobil |
| `python test_formula_ui.py` | PASS: Editor, Live-Vorschau, Lookups, Zyklen, berechnete Termine, SQLite, Merge, Mobil |
| `python test_dashboard_ui.py` | PASS: Beispielseite, KPI und drei Diagrammtypen, eingebettete Tabelle, globale Suche, exakter Feldfilter, gespeicherte Filter, Pfeile und natives Drag-and-drop, Seiteneinstellungen, Textwidget, eingebettetes Formular mit Repository-Schreibzugriff, SQLite-Rundlauf/Integrität, fehlerhafte Metadaten abgelehnt, Merge, lokales Wiederöffnen, mobile Anzeige, keine unbehandelten JS-Fehler |

## Testumgebung

Python 3, Node.js, Playwright und Chromium (`/usr/bin/chromium` in den Tests). Browser-Tests verwenden simulierten LocalStorage und teilweise simulierten Sync-Transport; Server-Tests betreiben echte lokale HTTP/HTTPS-Endpunkte und echte SQLite-Dateien. Screenshots sind tatsächliche Chromium-Aufnahmen. Für Wiederholung auf anderen Systemen ggf. Chromium-Pfad und Screenshot-Ausgabepfade in den Testskripten anpassen. Testabhängigkeiten nicht für normalen Betrieb erforderlich.

## Nicht geprüft / Grenzen

Kein echter Apple-Gerätetest, kein vollständiger Safari-/PWA-Offline-Neustart, keine WebAssembly-Erstaktivierung, keine vollständige Sicherheits-/Lastprüfung. Dashboard-Tests prüfen repräsentative Kombinationen, nicht alle möglichen Widgets/Datentypen. Konfigurationen werden mit dem bestehenden Merge-Modell abgeglichen; gleiche Änderungen können Konfliktentscheidungen erfordern. Raster-Layout, keine freie Pixelpositionierung. Eingebettete Kanban-Ansichten sind nicht per Drag-and-drop editierbar. Leadership-Fachregister sind vor generischen Schreibzugriffen geschützt. Lokale Offline-Kopien sind weiterhin JSON-basiert. Kein Produktionsfreigabenachweis.

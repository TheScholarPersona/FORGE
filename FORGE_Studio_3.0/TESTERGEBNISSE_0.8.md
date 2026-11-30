# FORGE 0.8 – Testprotokoll

Erfolgreich ausgeführte Tests:

- `node test_formula.js`: Arithmetik, IF mit bedingter Auswertung, Kalenderdaten, LOOKUP, SUM/COUNT/AVG/MIN/MAX mit und ohne relationale Einschränkung, NULL, Neuberechnung, ungültige Grammatik, Einspritzversuche, fehlende Referenzen, direkte und tabellenübergreifende Zyklen, Laufzeitfehler, Verbot persistierter Formelwerte.
- `python test_formula_ui.py`: visueller Editor, Live-Vorschau, Datenänderung und Neuberechnung in Tabellen/Formularen/Galerie/Kanban, Speicherung und Neuladen, SQLite-Rundlauf ohne gespeicherte Formelwerte, Merge mit anschließender Neuberechnung, Zyklusablehnung, LOOKUP/COUNT-Picker, berechnetes Kalenderdatum, mobile Darstellung.
- `python test_views.py`: sechs Ansichten, gemeinsame Datenbearbeitung, Filter, Kanban, gespeicherte Konfigurationen, SQLite, Merge, Schutz der Fachregister.
- `python test_graph.py`: visuelle Beziehungsübersicht, Drag, Zoom, Referenzfelder, SQLite-Rundlauf.
- `python test_leadership.py`: Cockpit, Projekte, verknüpfte Aufgaben, Wiederöffnen, JSON-Import, SQLite, Konflikte und mobile Navigation.
- `node test_merge.js`: Drei-Wege-Abgleich, konkurrierende Änderungen, Löschungen, Schemaänderungen.
- `python test_client.py`: simulierter Zwei-Client-Abgleich, Persistenz, Konfliktauflösung.
- `python test_server.py`: echter HTTP- und HTTPS-Server, gültige Formeldefinition, Ablehnung ungültiger Ausdrücke und Zyklen per API, Revisionsschutz, Origin/Host, SQLite-Export, Backup und Authentifizierung.

Browser: Chromium mit simuliertem LocalStorage; Netzwerkabgleich im Client mit simuliertem Transport. Server und SQLite tatsächlich ausgeführt. Nicht getestet: Safari auf Apple-Hardware, echter PWA-Offline-Neustart, WebAssembly-Aktivierung, vollständige Sicherheitsprüfung und alle Spezialfunktionen des Project Leadership OS. Keine Produktionsfreigabe. Das SQL-Schema ist weiterhin Format 1; ältere FORGE-Clients verstehen den neuen Feldtyp jedoch nicht.

# FORGE 0.7 – Testprotokoll

Erfolgreich ausgeführt:
- `python test_views.py`: sechs Ansichten, gemeinsame Bearbeitung, Suche, Kanban-Verschieben per Dialog und Drag-and-drop, Speicherung der Konfiguration, SQLite-Rundlauf, Migration und Konflikte bei Ansichtsdefinitionen, Leadership-Schutz und mobile Darstellung.
- `python test_graph.py`: bisheriger Beziehungsdesigner, Suche, Drag, Zoom, Inspector, neue Referenzfelder, SQLite.
- `python test_leadership.py`: originales Cockpit, Projekte und Aufgaben, Wiederöffnen, JSON-Import, Referenzen, SQLite, Merge-Konflikte.
- `node test_merge.js`: unabhängige Änderungen, Konflikte, Löschungen, Schemaänderungen.
- `python test_client.py`: simulierter Zwei-Client-Abgleich, Offline-Neustart des Speichermodells, Konfliktauflösung.
- `python test_server.py`: echter lokaler HTTP- und HTTPS-Server, Authentifizierung, Origin-/Host-/Schreibprüfung, SQLite, Revisionen, Backup.

Browser: Chromium, simulierter LocalStorage; Client-Sync mit simuliertem Transport. SQLite: echte Datenbank über Python sqlite3. Nicht getestet: Safari auf Apple-Hardware, PWA-Offline-Neustart mit realem Netzwerk, WebAssembly-Aktivierung, vollständige Sicherheitsprüfung und alle Fachmodul-Spezialfunktionen.

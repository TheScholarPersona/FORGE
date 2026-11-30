# FORGE 1.0 – Testprotokoll

Ergebnis: **11/11 Testsuiten erfolgreich**. Ausgeführt mit Python, Node.js, Chromium/Playwright und tatsächlichem lokalen SQLite-/HTTPS-Server. Client-Netzwerk, LocalStorage und optionaler KI-Endpunkt in den Browserprüfungen teilweise simuliert. Safari, PWA-Offline-Neustart, Browser-WASM und reale KI-Anbieter nicht verifiziert. Keine Sicherheitszertifizierung.

## Konsolenausgabe

```text

=== test_merge.js ===
PASS: independent records/cells, simultaneous edits, explicit resolution, delete/edit, concurrent inserts, schema conflict, rollback

=== test_formula.js ===
PASS arithmetic, IF lazy branch, date, lookup, scoped/global aggregation, NULL
PASS recompute on new state
PASS invalid syntax, injection rejection, missing references, direct and relational cycles, no stored derived values
PASS deterministic errors

=== test_factory.js ===
PASS manual/due, create/update, idempotent creation, typed values, invalid operations, protected tables, limit, conflicting actions

=== test_server.py ===
PASS server formula validation rejects cycles, missing refs and invalid grammar
PASS: read, write, revision conflict, data preservation, CSRF, host/origin rejection, SQLite export, backup
LAN IP 172.26.39.253
PASS: HTTPS trust chain, IP SAN, unauthorized rejected, authorized SQLite read

=== test_client.py ===
PASS simulated two-client persistence, reopen, merge
PASS simulated conflict UI and resolution

=== test_leadership.py ===
PASS original cockpit, create, reopen, linked task, 20 registers
PASS Project OS JSON restore preserves other FORGE apps
PASS independent module merge and same-field conflict
PASS relational SQLite round-trip and integrity
PASS mobile navigation in Chromium; no uncaught JS errors

=== test_graph.py ===
PASS protected leadership graph, 20 tables, fit and inspector
PASS search and dragging
PASS new relation and SQLite round-trip
PASS mobile graph, no uncaught JS errors

=== test_views.py ===
PASS Kanban move, named saved view
PASS search, edit, shared dataset, gallery
PASS calendar, timeline, graph including cross-table relations
PASS saved columns, persistence, SQLite round trip
PASS view configuration merges, conflicts and migration from 0.6
PASS protected Leadership views
PASS native Kanban drag-and-drop
PASS mobile rendering, no uncaught JS errors

=== test_formula_ui.py ===
PASS formula builder, live form preview, table recompute, no stored values
PASS calculated cells in universal views
PASS SQLite round trip and local reload
PASS sync merge and recalculation
PASS cycle rejected without overwriting definition
PASS visual lookup and relational COUNT pickers
PASS computed date in calendar
PASS mobile formula editor; no uncaught errors

=== test_dashboard_ui.py ===
Sample widgets ['3\nCOUNT · Projekte\n3 Datensätze', '3.250,00\xa0€\nSUM · Budget\n3 Datensätze', '3\nCOUNT · Projekte\n3 Datensätze', '1\n0\nAbgeschlosse\nGeplant\nIn Arbeit\n\n3 Datensätze · 3 Gruppen\n\nDiagrammwerte anzeigen', '3\nSumme\nIn Arbeit\n33.3 %\nGeplant\n33.3 %\nAbgeschlossen\n33.3 %\n\n3 Datensätze · 3 Gruppen\n\nDiagrammwerte anzeigen', '2.400\n0\n20.11.2026\n15.02.2027\n01.03.2027\n\n3 Datensätze · 3 Gruppen\n\nDiagrammwerte anzeigen', 'Projekte · Tabelle · 3 Treffer\nDatensatz\tStatus\tBudget\tTermin\tNotizen\n\nWebsite Relaunch\t\nIn Arbeit\n\t\n2.400,00\xa0€\n\t\n15.02.2027\n\t\nNeue Startseite und Design-System\n\n\nStudio einrichten\t\nGeplant\n\t\n850,00\xa0€\n\t\n01.03.2027\n\t\n—\n\n\nArchiv organisieren\t\nAbgeschlossen\n\t\n0,00\xa0€\n\t\n20.11.2026\n\t\n—\n3 Treffer · Seite 1 / 1\nZurück\nWeiter', 'Neuer Datensatz in Projekte · Pflichtfelder und Formeln werden automatisch berücksichtigt.\n\nFormular öffnen']
PASS sample, live KPI, all charts, embedded table, global search
PASS native layout drag-and-drop
PASS field filter and saved defaults
PASS reorder, page settings, new widget
Form fields 4
PASS inline form writes common repository
PASS SQLite round trip, invalid metadata rejected, merge, local reload, mobile

=== test_factory_ui.py ===
PASS visual rule setup, local update, confirmed manual run
PASS blueprint validation and import, formula ID rewrite, existing app preserved
PASS scoped module/template export and copy with remapped workflows, views, dashboards
PASS actual standalone export, isolated workspace and local write
PASS relational blueprint remapping and mocked AI endpoint; no automatic import
PASS SQLite, server validation, merge, mobile rendering, no uncaught errors
PASS corrupt JSON blocked; raw data preserved

RESULT: 11/11 suites passed; failures: []

```

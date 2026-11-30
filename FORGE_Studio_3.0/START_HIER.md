# FORGE Studio 3.0 – Intelligent Personal Operating System

Zuerst `START_3.0.md` lesen. Empfohlener Server: `python3 FORGE_Hardened.py --auth`. FORGE Nexus ist die neue Startseite. Alle bisherigen Module bleiben enthalten. Keine Produktionsfreigabe.

- Portable HTML: `FORGE_Studio_1.0.html` (Inhalt 3.0, historischer Dateiname).
- Apple-Quellprojekt: `AppleRuntime/FORGE.xcodeproj` (kein kompilierter/signierter Apple-Build).
- Betrieb, Backup, Recovery, Worker: `START_2.9.md`, `python3 platform_hardening.py --help`.
- Tests: `python3 run_acceptance.py`; siehe `ACCEPTANCE_3.0.md`, `ACCEPTANCE_2.9.md`, `TESTERGEBNISSE_3.0.txt`.
- Release-Prüfung: `python3 platform_hardening.py release-check` vor Übernahme eigener Daten/Konfiguration.
- Alle bisherigen Handbücher bleiben enthalten. Schema bleibt 29, keine neue Datenbankmigration.

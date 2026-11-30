# FORGE 3.0 – Systemabnahme

Dieses Blatt ergänzt ACCEPTANCE_2.9.md (alle dort genannten Tests bleiben verpflichtend) sowie AppleRuntime/Tests/APPLE_ACCEPTANCE.md. Verwende ausschließlich isolierte Testdaten. Datum, Prüfer, Gerät/OS, Browser, Paket-SHA-256 und Modell-/Flow-Versionen protokollieren. Jeden Test mit PASS / FAIL / BLOCKED / NOT RUN und Nachweis dokumentieren.

| Test | Vorgehen | Erwartung |
|---|---|---|
| Upgrade 2.9 → 3.0 | Konsistenten Teststand inklusive Dokumenten, Mind, Workflows, Sync und Jobs sichern; in separatem 3.0-Ordner öffnen | Fachwerte/Revisionen bleiben erhalten, Schema 29, keine automatische Ausführung |
| Nexus | Standalone und Hardened-Server öffnen | Neue Startseite; klassische Studio-Übersicht und alle Module erreichbar |
| Cockpit | Leadership-Projekt Rot/Gelb, abgeschlossene Projekte, überfällige/erledigte Aufgaben und Entscheidungen anlegen | Kennzahlen entsprechen dokumentierten Regeln; Quellen öffnen; keine zusätzlichen Fachdatensätze |
| Universal Search | App, Tabelle, View, Dashboard, Datensatz, Wiki, Dokumentversion und Node-RED suchen; Quelltyp ändern | Relevante Treffer, Quellen öffnen, keine externe Datenübertragung; kein Skript aus Titel/Text |
| Lokale Suche bei Offline | Netz trennen, vorhandenen entsperrten Workspace durchsuchen | Bereits vorhandene Texte durchsuchbar; kein Modellaufruf; nicht vorhandene Dateien nicht behauptet |
| Marketplace | Vorlage prüfen, abbrechen, installieren, erneut installieren, Blueprint mit ungültigen IDs importieren | Abbruch ohne Änderung; neue eindeutige IDs/Namen; ungültige Definition abgelehnt; keine aktiven importierten Workflows |
| Export | App aus Marketplace als Vorlage, Modul und HTML exportieren; unabhängige HTML-Datei öffnen | Bestehende Exportvalidierung, neuer separater Speicher, keine nicht vorgesehenen Daten; Anhänge separat |
| Module | Intelligence, Agents, Mind, Vault, Factory, Dashboard, Node-RED, Health, Einstellungen öffnen | Bestehende Freigaben/Prüfungen; keine automatische Aktion allein durch Navigation |
| Onboarding | Unverschlüsselt, Tresor aktiv, Server offline, Speicherfehler simulieren | Aktueller Zustand, keine falsche Abschlussbestätigung, richtige Links |
| Health | Serverdiagnose mit Anmeldung, ohne Netzwerk, fehlenden Dateien; Recovery auf Kopie | Sichtbare Fehler; kein ungeprüfter Reparaturversuch; reale Wiederherstellung erfolgreich |
| Mobile | iPhone/iPad Safari, Hoch-/Querformat; Navigation, Suche, Touch und Tastatur | Kein horizontales Scrollen im Nexus-Layout, bedienbare Menüs und Dialoge |
| Apple | Beide Xcode-Schemes bauen, signieren, installieren; Native SQLite, Keychain, biometrische Sperre, Share Sheet, Server-TLS, Offline | Reale Apple-Akzeptanz nach AppleRuntime/Tests/APPLE_ACCEPTANCE.md |
| PWA | Neue Cache-Version installieren; Update/Offline-Kaltstart bei gesicherter Arbeitskopie | Kein veralteter App-Kern, keine verlorenen Eingaben; Sync nach Rückkehr |
| Datenschutz/Sicherheit | Prüfung von XSS, Quelle, Freigabe, Native-Bridge, Node-RED, KI, Backups, Server-Secrets | Kritische Befunde behoben; kein unkontrollierter externer Aufruf |

**Freigabeentscheidung:** Nur für die konkrete geprüfte Konfiguration. Nicht ausgeführte und blockierte Tests gelten nicht als bestanden. 3.0 ist ein Entwicklungsrelease, keine allgemeine Produktionsfreigabe. Insbesondere Server-Live-Verschlüsselung mit SQLCipher und native Apple-Funktionen erst nach realer Abnahme nutzen.

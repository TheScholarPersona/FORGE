# FORGE 2.9 – Abnahmeprotokoll für einen isolierten Testbestand

Datum / Prüfer / Gerät / Betriebssystem / FORGE-ZIP-SHA-256 / Node-RED- und Ollama-Version dokumentieren. Für jeden Test PASS / FAIL / BLOCKED / NOT RUN, Nachweis (Log oder Screenshot) und Abweichung eintragen. Keine produktiven Daten. Alle kritischen Tests vor produktiver Nutzung bestehen lassen.

| Bereich | Prüfschritt | Erwartung |
|---|---|---|
| Release | ZIP-SHA-256 separat prüfen; `release-stage` in neuen Ordner | Kein Überschreiben; Manifest stimmt |
| Migration | Konsistente 2.8-Kopie mit mehreren Apps, Leadership, Wiki, Dokumenten, Sync und Agenten migrieren | Sicherung vor Änderungen, Revisionen/Fachwerte erhalten, erneuter Start ohne neue Migration |
| Rückkehr | Separaten 2.8-Stand in Testumgebung öffnen | Alte Daten bleiben verfügbar; neue Änderungen nur kontrolliert importieren |
| Auth | Ohne Passwort, falscher Host/Origin, fehlender Write-Header | Ablehnung; keine Datenänderung |
| Node-RED | Leserecht, Schreibrecht, geschützte Leadership-Tabellen, Dokumentmehrfachverknüpfungen | Nur explizite Freigaben gelten; veraltete Revision wird abgelehnt |
| KI | Modell-Allowlist, Cloud aus, Netzwerk offline, Freigabe abbrechen | Keine externe Anfrage; nur expliziter lokaler Aufruf |
| Worker | Modellaufruf verzögern; gleichzeitig Daten lesen/schreiben; zweiten Auftrag starten | Hauptserver antwortet; zweiter Auftrag abgelehnt; keine Doppelwirkung |
| Agent | Schritt genehmigen, Ziel ändern, neu prüfen, Start, Server während Aufruf stoppen | Geänderte Freigabe ungültig; nach Neustart keine Wiederholung; Status manuell klären |
| AES-Backup | Backup erstellen, falschen Schlüssel und manipulierte Kopie prüfen | Nur richtiges Original öffnet; kein Klartext im Backup |
| Recovery | Restore in neues Verzeichnis, Datenbank und alle Datei-Hashes prüfen | Wiederherstellung vollständig; fehlende Dateien gemeldet; Stream neu, Jobs abgebrochen |
| Restore-Geräte | Unsynchronisierte Kopien exportieren, wiederhergestellten Stand abgleichen | Konflikte sichtbar; kein ungeprüftes Überschreiben; alte Event-Cursor prüfen |
| SQLCipher (optional) | Mit echtem Treiber `test_sqlcipher_acceptance.py`, eigener Server-/Backup-/Restore-Test | Verschlüsselte Dateien, falscher Schlüssel abgelehnt, korrekte Wiederherstellung; kein Klartext-Fallback |
| Dateitresor | Versionen, Datei-Hash, Download, verschlüsseltes Backup und Restore | Bytegleiche Dateien; zweite Synchronisation ohne Doppeltransfer |
| Lokaler Tresor | Echte IndexedDB und native SQLite: Migration, Neustart, falsches Passwort, Passwortwechsel, konkurrierende Fenster | Kein Datenverlust, kein Klartext in neuen Speicherzeilen |
| Safari/PWA | Mac/iPad/iPhone: Installation, normaler und Offline-Kaltstart, Sync nach Wiederverbindung | Reale Daten erhalten, keine falsche Speicherbestätigung |
| Apple Runtime | Xcode Build, Signierung, Keychain, Face/Touch ID, Share Sheet, Dateiimport, TLS | Alle in `AppleRuntime/Tests/APPLE_ACCEPTANCE.md` genannten Fälle bestehen |
| Dokumente | PDF/Office ablegen, externe Textpipeline konfigurieren | Textindex korrekt; KI-Zusammenfassung nur vorhandener Texte |
| Leistung | Große realistische Datenkopie, Peak-RAM, Latenz während Backup und Worker messen | Akzeptable Gerätegrenzen; keine verlorenen Eingaben |
| Audit/Sicherheit | Unabhängige Prüfung von Browser/XSS, Bridge, Berechtigungen, Server, Secrets, Backups | Kritische Befunde behoben und erneut geprüft |

**Freigabe:** Nur für die tatsächlich geprüfte Konfiguration. Offene Punkte gelten nicht als bestanden. Bei SQLCipher- oder Apple-Fehlern Standardbrowser mit Testdaten verwenden, bis die konkrete Umgebung abgesichert ist.

# FORGE Studio 2.2 — Security & Encryption

**Development Preview — nicht produktionsfreigegeben.** Aufbauend auf Version 2.1, mit erhaltenen Designer-, Leadership-, SQLite-, Sync-, Event-Bus- und Node-RED-Modulen. Der lokale Tresor ist opt-in. Keine verpflichtende Cloud, kein externer Kryptodienst. Dieses Release ist kein unabhängiges Sicherheitsaudit.

## 1. Vor dem Upgrade

1. Auf allen Geräten noch offene Eingaben speichern, Synchronisation abwarten, Konflikte auflösen. Bei Serverbetrieb eine vollständige SQLite-Sicherung und eine JSON- bzw. verschlüsselte JSON-Sicherung erstellen, auf Kopien prüfen.
2. Alten Server vollständig beenden. Neuen ZIP-Ordner separat entpacken. Nicht die alte Datenbank überschreiben. Bei Upgrade eines Server-Workspace die geschlossene `FORGE.sqlite` in den neuen Ordner kopieren. Für gleiche LAN-Zertifikate den vollständigen alten privaten `TLS`-Ordner **nur auf dem Server** kopieren. Bestehende `FORGE_Passwort.txt`, `FORGE_NodeRED_API.token`, `FORGE_NodeRED_FLOW.token` und `nodered-config.json` sicher übernehmen; niemals Tokens/Zertifikatsschlüssel an Clients geben. Alternativ neue Zugangsdaten erzeugen und Node-RED neu konfigurieren. Alte Sicherungen getrennt aufbewahren. Alte Event- und Audit-Historie bleibt in einer vollständigen SQLite-Datei erhalten.
3. Alle Clients aktualisieren und Altfenster schließen. Gleicher Browser-Ursprung bedeutet gleiches Protokoll, Host und Port; eine neue IP, neue Browserprofile oder Einzeldatei-Pfade können einen anderen Speicherbereich bilden. Dann JSON/SQLite-Backup importieren oder den Server neu abrufen. Eine alte Version kann verschlüsselte Primärdaten nicht lesen; kein Downgrade auf alten Klartextbestand.
4. Zunächst ausschließlich Testdaten verwenden; die realen Browser-Akzeptanztests stehen aus.

## 2. Start

- Einzeldatei `FORGE_Studio_2.2_Security_Encryption.html` im Browser öffnen. IndexedDB/WebCrypto hängen von Browser und Ursprung ab; wenn die Einzeldatei nicht funktioniert, Server verwenden. Die ZIP-Datei enthält dieselbe Haupt-HTML unter dem internen, kompatiblen Namen `FORGE_Studio_1.0.html`.
- Empfohlen: auf dem Mac im entpackten Ordner `python3 FORGE_NodeRED.py --auth` ausführen. Standard-Port 8765, lokale Browser-Anmeldung als `forge`, Passwort in `FORGE_Passwort.txt`. Das Passwort wird nicht mehr beim Start in die Konsolenausgabe geschrieben. Loopback ohne `--auth` bleibt zur Kompatibilität möglich, ist aber für Sicherheit nicht empfohlen. Node-RED benötigt weiterhin seine separaten API-/Flow-Tokens.
- LAN: `python3 FORGE_NodeRED.py --lan 192.168.178.25` (Beispiel-IP ersetzen). HTTPS und Anmeldung sind obligatorisch im LAN-Modus. Nur eigenes vertrauenswürdiges Netz. Das private CA-Zertifikat wie in den älteren Anleitungen installieren; nie den privaten Schlüssel übertragen. Keine Portweiterleitung oder öffentliche Bereitstellung. Ausgehende Node-RED-Flows verwenden weiterhin den freigegebenen Loopback-Endpunkt.
- `python3 FORGE_Server.py --auth` ist der alternative Server ohne Node-RED-Gateway. Python-Standardbibliothek für den laufenden Server; Node.js und Playwright werden nur für bestimmte Tests bzw. Offline-Recovery benötigt.

## 3. Tresor aktivieren und bereinigen

1. **Daten & Einstellungen → Security Center → Lokalen Tresor aktivieren**. Externes Backup bestätigen. Nur ein Fenster pro Gerät und Kontext offen lassen.
2. Nach dem Neustart ein starkes, einzigartiges Passwort (mindestens 12, besser 16–24 zufällige Zeichen oder eine lange zufällige Passphrase, maximal 1024 Zeichen) zweimal eingeben. Ein Passwortmanager ist sinnvoll. Das Passwort ist vom Server-Login und von Node-RED-Tokens unabhängig. Es gibt keinen Reset.
3. Vorhandene Primärdaten (JSON, optional SQLite-Snapshot als Base64 bzw. Server-Sync-Envelope) werden validiert und zusammen mit dem neuen Tresormetadatum in **einer** IndexedDB-Transaktion verschlüsselt. Ein Transaktionsfehler darf den früheren Primärstand nicht ersetzen. Primärdaten, neue Recovery-Punkte und das lokale technische Audit sind nach Aktivierung verschlüsselt. Ein Schlüssel wird nur zur Laufzeit gehalten.
4. Einen neuen verschlüsselten Backup-Export erstellen und auf einer separaten Testinstanz prüfen. **Alte LocalStorage-Werte sowie alte Klartext-Recovery-Punkte bleiben bewusst erhalten**, bis du sie über „Alte lokale Klartextkopien bereinigen“ entfernst. Erst nach geprüften Backups ausführen. Die Bereinigung gilt nur für den aktuellen Ursprung und Workspace-Kontext; nicht für andere Geräte, Browserprofile, heruntergeladene Dateien oder historische Sicherungen. Browser-/SSD-Restdaten können dadurch nicht sicher physisch gelöscht werden. Die Migrationsmarkierung bleibt erhalten.
5. Tresor auf jedem Gerät und in jedem benötigten Kontext separat aktivieren. Passwörter werden nicht synchronisiert. Die laufende zentrale SQLite-Datei bleibt unverschlüsselt; Abschnitt 7 beachten.

## 4. Workspace Lock und Schlüsselwechsel

- „Sperren“ in der Kopfleiste oder „Workspace sperren“ im Security Center: erst Transaktionsabschluss abwarten; offene Formulare und laufende Synchronisation müssen abgeschlossen sein. Danach wird der Schlüssel verworfen, die Seite neu geladen und ein Passwortdialog angezeigt, bevor der Repository-Workspace geladen wird. Lokaler Abgleich startet erst nach Entsperrung. Ein geschlossenes Fenster muss neu entsperrt werden.
- Das ist eine **lokale, manuelle Sperre dieses Browserfensters**, kein Logout des Servers, keine geräteübergreifende Sperre und keine automatische Inaktivitätssperre. Andere bereits entsperrte Tabs können weiter Zugriff haben; schließen. Browser-Speicher, OS-Sperre und Passwortmanager ebenfalls schützen. Keine Garantie für sicheres Löschen von Arbeitsspeicher, Browser-Snapshots oder OS-Swap.
- „Passwort ändern“ verlangt das alte und ein neues Passwort. Alle Tresor-Zeilen einschließlich neuer Recovery-Punkte werden mit neuem Salt und Schlüssel in einer Transaktion umgeschlüsselt. Anschließend Neustart. Andere Fenster mit altem Schlüssel können neue Schreibvorgänge nicht bestätigen. Das neue Passwort gilt für diesen Tresor; alte heruntergeladene Backups behalten ihr altes Passwort.
- Ein falsches Passwort, beschädigter Chiffretext oder ein fehlender Tresorbestand löst keinen stillen Reset aus. Bei Fehlern nicht den Browser-Speicher löschen. Zuerst Sicherungen exportieren und die Wiederherstellung auf einer Kopie durchführen.

## 5. Backup und Wiederherstellung

Es gibt zwei verschlüsselte Sicherungsarten:

| Format | Inhalt | Wiederherstellung |
|---|---|---|
| `.forgeenc` / verschlüsselter Workspace-Export | Vollständiger validierbarer Workspace | Security Center / Knowledge Center → Backup öffnen; Vorschau und Bestätigung vor Import. Eigenes Backup-Passwort, bis 30 MiB Klartext. |
| `FORGE_Tresor_*.json` | Verschlüsselte IndexedDB-Zeilen einschließlich Sync-Basis, Metadaten, Audit und Recovery-Punkte | Lokales CLI-Recovery-Tool (siehe unten). Kein automatischer Import in laufende Instanz. |

Unverschlüsselte JSON-, CSV-, SQLite-, Markdown-, Modul- und HTML-Exporte bleiben möglich und sind **nicht** durch den Tresor geschützt. Insbesondere eine exportierte Standalone-HTML mit eingebetteten Datensätzen enthält diese im HTML-Quelltext. Für vertrauliche Exporte verschlüsseltes Backup verwenden oder in einem verschlüsselten Ordner ablegen. Ein exportiertes Recovery-JSON kann unbestätigte Entwürfe enthalten und ist Klartext.

### Tresor-Rohdaten retten

Auch am Sperrbildschirm kann ein konsistenter verschlüsselter Rohstand exportiert werden. Im ZIP-Paket liegt ein Offline-Werkzeug für Node.js 20+ (WebCrypto) und Python 3, ohne externe Pakete. Im Terminal:

```bash
python3 recover_vault.py FORGE_Tresor_123.json ./recovery-neu
```

Das Passwort wird verdeckt eingelesen, nicht als Prozessargument übergeben. Sämtliche Zeilen werden authentifiziert, erst danach wird ein neuer Ordner angelegt (0700, Dateien 0600; kein Überschreiben). **Die Ergebnisse sind Klartext**: Zielordner vorher auf einem geschützten Volume wählen. Bei Server-Envelope `workspace-local.json` und ggf. `workspace-server-base.json` getrennt prüfen. Bei Einzelplatzbetrieb mit SQLite `workspace-sqlite.sqlite` bevorzugen, da der parallel vorhandene JSON-Stand älter sein kann; SQLite-Import in FORGE verwenden. Recovery-Punkte und Rohdaten sind separat enthalten. Normale JSON-/SQLite-Importvalidierung bleibt erforderlich. Nicht blind auf einen laufenden Server zurückschreiben. Offline-Sync-Basis lässt sich durch dieses CLI nicht automatisch in einen neuen Browser einspielen; Konflikte müssen nach Migration bewusst überprüft werden.

## 6. Node-RED-Berechtigungen und Audit

Im Serverbetrieb das Security Center öffnen. „Serverstatus und Audit abrufen“ zeigt den Transportmodus, Anmeldung und die letzten 200 Audit-Einträge. „Node-RED Freigaben bearbeiten“ erlaubt pro vorhandener Tabelle `Gesperrt`, `Lesen` oder `Lesen + Schreiben`. Project Leadership OS bleibt über Node-RED höchstens lesbar. Keine automatische Löschberechtigung. Der bisherige Node-RED-Gateway, Tokens, Event Bus und Beispiel-Flows bleiben erhalten.

- Die API `/api/security/status` erfordert die normale Server-Sicherheitsprüfung. Mit `--auth` bzw. `--lan` nur mit gültigem Browser-Login. `/api/security/permissions` (POST) erfordert zusätzlich `X-Forge-Write: 1`, JSON-Content-Type und den aktuellen Konfigurations-Hash. Veraltete Änderungen werden mit HTTP 409 abgewiesen. Das Node-RED-Bearer-Token ist kein Administrator-Login. Standardmäßig gibt es keine Tabellenfreigaben.
- Die UI bearbeitet die bestehende `nodered-config.json` (atomarer Dateiwechsel). Vorhandene Flow- und Port-Konfiguration bleibt bestehen. Nicht gleichzeitig manuell die Datei bearbeiten. Der Audit-Eintrag entsteht danach in SQLite, also nicht in einer gemeinsamen Transaktion mit der Konfigurationsdatei; ein Fehler wird als Warnung gemeldet.
- Kein allgemeines Multi-User-Rollensystem, keine individuellen Benutzeridentitäten, keine pro-Client-Token-Rollen und kein echter Auth-Logout durch den Workspace Lock. Alle Inhaber des gleichen Node-RED-API-Tokens teilen dieselben Tabellenrechte. Für Tokenrotation Server beenden, Token-Dateien geschützt sichern/ersetzen und Node-RED neu konfigurieren; keine alte Token-Datei im aktiven Ordner belassen. Konfigurationsdatei und Token-Dateien sind unverschlüsselt, mit restriktiven Dateirechten. Zugriff durch andere lokale Prozesse mit denselben OS-Rechten ist möglich.
- **Audit:** `forge_audit` speichert Server-Workspace-Commits (Akteur `workspace` bzw. `node-red`) und UI-Berechtigungsänderungen (`workspace-admin`), Zeit, Revision und technische Details ohne Nutzdaten. Maximal 10.000 Einträge, 200 im Status. Workspace-Commit und zugehöriger Audit-Eintrag werden in derselben SQLite-Transaktion gespeichert. Der bestehende Record-Event-Bus zeichnet weiterhin bestätigte Datensatzereignisse auf, getrennt vom Audit. Lokal im Tresor werden bis zu 200 technische Ereignisse (Aktivierung, Entsperren, Sperren, Rotation, bestätigte Speicherungen, Recovery-Punkte, Bereinigung) verschlüsselt gespeichert. Kein manipulationssicheres, signiertes oder lückenloses Compliance-Log; fehlgeschlagene Anmeldungen, reine Lesezugriffe, externe Dateiänderungen und alle Einzel-Feldänderungen sind nicht vollständig auditierbar. Der Server-Admin kann die Datenbank ändern oder ältere Stände zurückspielen.

## 7. Schutzumfang und Bedrohungsmodell

| Geschützt (bei aktiviertem Tresor) | Nicht automatisch geschützt |
|---|---|
| IndexedDB-Primärzeilen im aktuellen Kontext, inklusive lokalem SQLite-Snapshot und Sync-Basis | SQLite-Serverdatei, Server-Backups, Konfigurationsdateien, Tokens, TLS-Schlüssel |
| Neue lokale Recovery-Punkte, technisches lokales Audit | Alte Klartextkopien bis zur Bereinigung, historische externe Exporte, HTML mit Seed-Daten |
| Chiffretext vor unbemerkter Veränderung sowie Zeilen-/Revisionsvertauschung innerhalb des Tresors | Komplettes Rollback/Löschen aller Browserzeilen; kein externer vertrauenswürdiger Zähler |
| Manuelle Sperre und Neustart des aktuellen Fensters | Entsperrter Browser, XSS, Erweiterungen, kompromittiertes Gerät, bösartiger Server, DevTools, andere offene Tabs |

Für den Mac: FORGE-Ordner **einschließlich SQLite, Backups, Konfiguration und TLS** auf einem durch macOS geschützten/verschlüsselten Volume halten (z. B. FileVault auf dem Startvolume; optional verschlüsseltes APFS-Volume, einschließlich Backup-Ziel). Betriebssystemseitige Verschlüsselung ist nicht Bestandteil des FORGE-Codes und wurde hier nicht überprüft. Bei einem gemounteten/entsperrten Volume bleiben Daten für autorisierte Prozesse lesbar. SQLCipher bzw. vollständige serverseitige DB-Dateiverschlüsselung, verteilte Schlüsselverwaltung und echte Ende-zu-Ende-Verschlüsselung sind **nicht implementiert**. Node-RED und Server müssen Daten zur Verarbeitung lesen können. Der lokale Tresor verschlüsselt keine HTTP-Nutzlast auf Anwendungsebene; LAN-Transport verwendet HTTPS. Für kompromittierte Clients/Server ist diese Version nicht ausreichend.

## 8. Technische Architektur

`security-vault.js` ist eine Verschlüsselungsschicht über dem `ForgePrimary.backend()` (IndexedDB-Datenbank `forge-primary-v1`, Store `workspaces`). `PrimaryStore` erhält entschlüsselte Zeilen nur im Arbeitsspeicher. Primärspeicher-API und Repository bleiben ansonsten kompatibel.

- AES-256-GCM (128-Bit-Tag), PBKDF2-HMAC-SHA256 (600.000 Iterationen), zufälliger 128-Bit-Salt, neuer zufälliger 96-Bit-IV pro Verschlüsselung. Der abgeleitete WebCrypto-Schlüssel ist nicht exportierbar. Keine Persistenz des Passworts oder Schlüssels durch FORGE. KDF-Parameter und Formate sind begrenzt; maximal 160 MiB kodierter Klartext je Tresorzeile (kein garantierter Browser-Speicherplatz). Bei Rotation neues Salt und neue Tresor-ID. AAD bindet Format, Tresor-ID, Zeilenschlüssel und Revision. Metadaten (Format, Salt, IDs, Revision, Kontext) bleiben sichtbar und dürfen keine Feldinhalte tragen.
- `casMany` nutzt eine IndexedDB-Readwrite-Transaktion für atomaren Vergleich und Schreiben mehrerer Zeilen. Migration, Passwortwechsel und jeder bestätigte Tresor-Schreibvorgang (inklusive Audit) verwenden diesen Pfad. Veraltete Tabs werden zurückgewiesen. Schreibkonflikte mit Audit-/Recovery-Aktivitäten können eine erneute Öffnung erfordern; keine automatische Zusammenführung von zwei lokalen Tabs. Server-Sync bleibt Three-Way Merge, wartet auf lokalen Transaktionsabschluss und pausiert beim Sperren/Schlüsselwechsel. Daten auf dem Server bleiben im bisherigen Schema.
- Das lokale Audit gehört zum Tresor, nicht zum zentralen Workspace. Migration der lokalen Altstände geschieht nur bei aktivierter Verschlüsselung. Kein Klartext-Fallback für beschädigte verschlüsselte Primärzeilen. Portable Backups nutzen weiterhin das frühere separate `ForgeBackupCrypto`-Format.
- `security-center.js` stellt Sperrbildschirm und Einstellungen bereit. Der neue PWA-Cache-Schlüssel aktualisiert die App-Shell. Offline-Neustart/Service Worker muss auf echten Geräten geprüft werden. Keine Migration von fremden Ursprüngen.
- Audit-Tabelle ist eine additive SQLite-Migration und wird beim Serverstart/Write angelegt. Bestehende Daten-/Event-Tabellen bleiben unverändert. SQLite-Dateirechte 0600 und Server-umask 077; keine Kryptografie auf SQL-Ebene.

## 9. Tests

`python3 run_tests.py` führt die Regressionstests und neuen Sicherheitsprüfungen aus. Entwicklungsanforderungen: Python 3, Node.js 20+ (WebCrypto), Python Playwright, Chromium, Python `cryptography` für den isolierten Sicherheits-UI-Test. Die Server-Laufzeit selbst benötigt keine dieser Testbibliotheken. Optional `FORGE_CHROMIUM=/pfad/zu/chromium` setzen.

`python3 test_vault_real_browser.py` ist der zusätzlich mitgelieferte Akzeptanztest mit echtem IndexedDB und WebCrypto auf localhost; **in der Testumgebung blockiert** (ERR_BLOCKED_BY_ADMINISTRATOR). Auf den tatsächlichen Geräten folgende Schritte mit Testdaten ausführen: Migration; falsches Passwort; Neuladen und Sperren; Änderung; Recovery-Punkt; Passwortwechsel; Offline-Neustart und Sync über HTTPS; Wiederherstellung aus Backup; Zwei-Tab-Konflikt; Speicherplatz-/Quota-Fehler. Erst nach erfolgreicher Verifikation und Sicherheitsprüfung sensible Daten einsetzen. Keine Garantie gegen browserseitiges Löschen der Daten.

Die vorherigen Dokumente bleiben im Paket. Aktueller Startpunkt ist dieses Handbuch; ältere Angaben zur Speicherung und Version werden hierdurch ersetzt.

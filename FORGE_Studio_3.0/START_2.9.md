# FORGE Studio 2.9 – Platform Hardening

**Entwicklungsrelease, keine Produktions- oder Sicherheitszertifizierung.** Basis: vollständiges FORGE 2.8 einschließlich HTML, Project Leadership OS, Node-RED, Ollama, Agenten, Dokumente, Wiki, Sync, verschlüsseltem lokalen Tresor und AppleRuntime-Quellprojekt. Der interne HTML-Dateiname `FORGE_Studio_1.0.html` bleibt aus Kompatibilitätsgründen erhalten.

## 1. Einstieg und Upgrade

1. Auf allen Geräten ausstehende Änderungen synchronisieren und zusätzlich exportieren. Workspace-Backup **und** separates verschlüsseltes Dateibackup sichern. Aktive Agenten-/Node-RED-Aufträge abschließen und externe Auswirkungen kontrollieren.
2. Alten Server stoppen. Den gesamten bisherigen FORGE-Ordner separat sichern (SQLite einschließlich eventuell vorhandener WAL/SHM-Dateien, Backups, Konfiguration, Schlüssel, Tokens, TLS-Zertifikate). Für eine konsistente Datenbankkopie vorzugsweise SQLite-Backup-API verwenden oder Datenbank nach sauberem Stop ohne ausstehende WAL kopieren. Keine Daten aus verschiedenen Ständen mischen.
3. Neues Paket in einen neuen Ordner entpacken. `python3 platform_hardening.py release-check` prüft die enthaltenen Dateien vor Übernahme eigener Konfigurationen. Kopiere den konsistenten SQLite-Stand als `FORGE.sqlite`, und bei Bedarf bisherige Zugangsdaten, `nodered-config.json` sowie TLS-Material (siehe frühere Handbücher). Alte Software/Dateien nicht überschreiben. Nicht gleichzeitig mit der alten Version schreiben.
4. Python 3.11+ empfohlen (SQLite mit serialize/deserialize-Unterstützung). Installiere für AES-GCM-Serverbackups in einer virtuellen Umgebung `python3 -m pip install cryptography`. Für Standardbetrieb ohne AES-GCM keine neue Python-Bibliothek notwendig.
5. Empfohlener Einstieg: `python3 FORGE_Hardened.py --auth`. Anmeldung ist in dieser Variante immer aktiv; Benutzer `forge`, Passwort in `FORGE_Passwort.txt`. Browser: http://127.0.0.1:8765. Privates LAN: `python3 FORGE_Hardened.py --lan DEINE_PRIVATE_IP` (HTTPS, CA wie bisher auf Zielgeräten vertrauen). Kein öffentliches Internet, keine Portweiterleitung. Der alte `FORGE_NodeRED.py` bleibt für Kompatibilität enthalten, aktiviert die neuen Betriebsfunktionen aber **nicht**. Nicht auf denselben Datenbestand parallel zugreifen; der neue Prozess-Lock schützt nur vor einem zweiten gehärteten Launcher im selben Ordner.
6. Die Migration prüft die vorhandene SQLite-Datei, erstellt eine Sicherung, ergänzt drei Indizes und setzt `PRAGMA user_version=29`. Unterstützt sind bisherige unversionierte FORGE-Schemata und 29. Zukünftige Versionsnummern und fremde Datenbanken werden abgelehnt. Keine automatische Rückmigration. Bei Rollback die alte Software und einen **separaten** konsistenten Vor-Migrationsstand nutzen; neuere Offline-Änderungen vorher exportieren. Alte Clients schließen und alle Clients aktualisieren. HTML-Dateien in Safari bzw. in WKWebView können unterschiedliche Speicherursprünge haben; keine automatische Übernahme versprechen.

Start-Hilfe zu den vorhandenen Fachmodulen: `START_2.0.md` bis `START_2.8.md`, `HANDBUCH_BIS_0.9.md` und `NODERED_START_HIER.md`. Die Apple-Quellen liegen weiterhin unter `AppleRuntime/`.

## 2. Sicherheitsmodell und Grenzen

Die neue Variante erzwingt Anmeldung, die bestehende Host-/Origin-/Write-Header-Prüfung und separate Node-RED-Tokens bleiben erhalten. Zusätzlich werden doppelte sicherheitsrelevante HTTP-Header und Transfer-Encoding abgelehnt, POST-Längen begrenzt und Anfragelogs ohne Pfade/Query/Headers ausgegeben. Der Prozess-Lock ist ein POSIX-Dateilock. Python nicht mit `-O` starten: vorhandene Validierungen verwenden `assert`. Der Worker ist optional und standardmäßig aus. Keine neuen externen Toolziele, keine autonomen Änderungen, keine automatischen Wiederholungen.

Nicht enthalten: umfassende Ratenbegrenzung, mehrere Benutzerrollen, Ende-zu-Ende-Verschlüsselung, manipulationssicheres Audit, vollständige CSP ohne Inline-Skripte, Penetrationstest oder unabhängiges Audit. Loopback-HTTP ist nicht TLS. Node-RED und Ollama müssen separat abgesichert werden; die FORGE-Allowlist schützt nicht vor einem kompromittierten Modellserver oder manipulierten Flows. Die vorhandene KI-Cloud-Konfiguration auf dem Mac prüfen (`OLLAMA_NO_CLOUD=1`, lokal installierte Modelle). Keine realen vertraulichen Daten vor Abschluss der eigenen Akzeptanztests.

## 3. Serverseitige Verschlüsselung: drei unterschiedliche Varianten

### A. AES-256-GCM für vollständige automatische und manuelle SQLite-Sicherungen (getestet)

Voraussetzung: `cryptography` und SQLite-serialize-Unterstützung. Erzeuge einen zufälligen 32-Byte-Schlüssel außerhalb des FORGE-Ordners. Beispiel:

```sh
mkdir -m 700 "$HOME/forge-keys"  # falls noch nicht vorhanden
python3 platform_hardening.py keygen "$HOME/forge-keys/backup.key"
export FORGE_BACKUP_KEY_FILE="$HOME/forge-keys/backup.key"
python3 FORGE_Hardened.py --auth
```

Schlüsseldatei muss regulär, nicht symlink und nur für ihren Besitzer zugänglich sein (0600). Kein Passwortersatz und kein Keychain-Autoimport. Separate Offline-Kopie des Schlüssels sicher verwahren. Kein Wiederherstellungsschlüssel durch FORGE. Bei Verlust des Schlüssels sind Backups nicht lesbar. Nicht per Mail versenden oder neben dem Backup veröffentlichen. Die Variable enthält nur den Pfad, nicht den Schlüssel.

Neue automatische Workspace-Sicherungen werden als `.forgebackup` in `Backups/` veröffentlicht, mit AES-256-GCM und zufälliger 96-Bit-Nonce. Das Format ist `FORGE29-SQLITE-AESGCM\x01 || nonce(12 bytes) || ciphertext || tag(16 bytes)`; Magic dient als Additional Authenticated Data. SQLite-Backup und Serialisierung erfolgen in RAM, ohne temporäre Klartextdatei. Der Schlüssel wird bei Start geladen; kein automatischer Schlüsselwechsel. Letzte 20 Sicherungen dieses Formats bleiben erhalten; ältere Klartextdateien anderer Formate werden nicht gelöscht. Existierende verschlüsselte Sicherungen verhindern den Start des gehärteten Servers ohne konfigurierte Verschlüsselungsoption, solange sie im Backup-Ordner liegen. Das ist keine kryptografische Downgrade-Sperre für alte Programme. Eine fehlgeschlagene Sicherung blockiert den davon abhängigen Schreibvorgang. 256 MiB Obergrenze für Datenbank-Snapshot; zusätzlicher RAM für Kopien und Kryptografie erforderlich. Keine Streaming-Verschlüsselung. RAM, Swap, Crash-Dumps, SQLite-Live-Datei und gewöhnlicher SQLite-Download bleiben im Standardmodus unverschlüsselt.

Manuelle Sicherung und Prüfung (am besten Server beenden, um einen definierten Stand einschließlich Jobdaten und Dokumenten zu erhalten):

```sh
python3 platform_hardening.py snapshot FORGE.sqlite /Pfad/Backup.forgebackup --key "$HOME/forge-keys/backup.key"
python3 platform_hardening.py verify /Pfad/Backup.forgebackup --key "$HOME/forge-keys/backup.key"
python3 platform_hardening.py restore /Pfad/Backup.forgebackup /Pfad/Restored.sqlite --key "$HOME/forge-keys/backup.key"
python3 platform_hardening.py inspect /Pfad/Restored.sqlite
```

Die Dateinamen sind Platzhalter; existierende Ausgabedateien werden abgelehnt. Restore erzeugt **Klartext** in einer neuen Datei (0600). Nutze dafür ein geschütztes Volume. Der reguläre Datenbankexport aus der Anwendung ist weiterhin ein Klartext-Export. Automatische Backups werden wie zuvor vor Workspace-Schreiboperationen erstellt; reine Agenten-/Dokumentoperationen lösen nicht immer selbst einen Snapshot aus. Daher regelmäßige vollständige manuelle Sicherung nach Abschluss aller Operationen.

### B. Optionaler SQLCipher-Live-Modus (Quellcode, nicht praktisch verifiziert)

`FORGE_SQLCIPHER_KEY_FILE` konfiguriert eine SQLCipher-Verbindung mit 32-Byte-Rohschlüssel. Voraussetzung ist ein funktionierender `sqlcipher3`-Treiber (`from sqlcipher3 import dbapi2`) mit echter SQLCipher-Laufzeit und unterstützter SQLite-Backup-API. Die konkrete Installation/ABI hängt von Plattform und Treiber ab. Keine automatische Installation, kein Fallback auf Klartext. Bei fehlendem Treiber, falschem Schlüssel oder vorhandener Klartextdatei bricht der Start ab. In dieser Umgebung war der Treiber nicht verfügbar. **Nicht mit echten Daten aktivieren**, bevor der gesonderte SQLCipher-Akzeptanztest und ein echter Server-/Restore-Test bestanden sind.

In einem neuen Testordner mit noch keiner `FORGE.sqlite`:

```sh
python3 platform_hardening.py keygen /sicherer/Pfad/sqlcipher.key
python3 test_sqlcipher_acceptance.py
python3 platform_hardening.py cipher-init FORGE.sqlite --key /sicherer/Pfad/sqlcipher.key
export FORGE_SQLCIPHER_KEY_FILE=/sicherer/Pfad/sqlcipher.key
python3 FORGE_Hardened.py --auth
```

Der Modus versucht, automatische `.sqlcipher`-Snapshots mit demselben Schlüssel zu schreiben, und prüft sie vor Veröffentlichung durch erneutes Öffnen. Ein Klartext-Header wird abgelehnt. Der gewöhnliche Datenbank-Download wird in diesem Modus gesperrt; Workspace-JSON bleibt möglich und ist ein bewusst ausgelöster Klartext-Export. Nicht gleichzeitig `FORGE_BACKUP_KEY_FILE` setzen. Das AES-Backup-CLI unterstützt nur Standard-SQLite als Quelle. Es gibt noch keinen verifizierten automatischen Klartext→SQLCipher-Migrations- oder SQLCipher-Restore-Pfad. Bestehende Daten erfordern eine getrennte offline SQLCipher-Exportmigration und vollständige Wiederherstellungsprüfung mit Originaldatei als Rückfall. Insbesondere Journal-, Dokument- und Agenten-Daten müssen erhalten bleiben; ein reiner JSON-Import reicht nicht. SQLCipher nicht als sicher verifizierte Lösung darstellen.

### C. macOS verschlüsseltes Volume / FileVault (Betriebsoption, nicht hier getestet)

Der gesamte FORGE-Ordner inklusive SQLite, Backups, Journal/WAL, Zertifikaten, Node-RED-Konfigurationen und Arbeitsdateien kann auf einem verschlüsselten macOS-Volume liegen. FileVault schützt ausgeschaltete/gesperrte Datenträger gemäß Systemkonfiguration, nicht jeden Zugriff bei laufendem System. Diese Betriebssystemoption ist keine FORGE-interne Verschlüsselung und wurde hier nicht praktisch geprüft. Schlüssel separat sichern; Zugriff und Recovery auf dem Mac testen. Lokaler FORGE-Workspace- und Dokumenttresor bleiben eigenständige Funktionen.

## 4. Hintergrundworker und Agenten

```sh
export FORGE_AI_ENABLE=1
export FORGE_AI_CHAT_MODELS=llama3.2
export FORGE_AI_EMBED_MODELS=embeddinggemma
export FORGE_AGENT_ENABLE=1
export FORGE_BACKGROUND_ENABLE=1
# Optional: FORGE_AGENT_FLOWS=review (nur vorher freigegebene Flow-Namen)
python3 FORGE_Hardened.py --auth
```

Modellnamen sind Beispiele; lokale Ollama-Modelle vorher bereitstellen. FORGE Intelligence verwendet bei aktivem Worker die neuen Endpunkte. Vor Freigabe keine Ausführung; der bisherige RAG-Kontext und die exakte Auftragvorschau bleiben erhalten. Die HTTP-Hauptschleife bleibt seriell für Datenbankoperationen; lange Modell-/Flow-I/O laufen in einem separaten Thread. Ein aktiver KI- oder Agentenauftrag insgesamt; bei Belegung HTTP 409, kein automatischer Retry. SQLite-Zugriffe des Workers nutzen eigene Verbindungen, Agentenänderungen betreffen nur Job-/Logtabellen. Normale Workspace-Lese- und Schreiboperationen können während des Modellaufrufs weiterlaufen. Der alte direkte KI-Endpunkt bleibt kompatibel; bei aktivem Worker ist er während dessen Belegung gesperrt.

- `POST /api/hardening/ai`: bisherige validierte AI-Nutzlast; HTTP 202 mit Ticket-ID. `GET /api/hardening/ai?id=...`: running/succeeded/failed und ggf. Ergebnis. Authentifiziert, POST mit `X-Forge-Write: 1`. 16 Tickets im Arbeitsspeicher, kein Neustart-Erhalt und keine automatische Wiederholung. Oberfläche pollt bis zu 180 Sekunden. Vorhandene Provider-Socket-Timeouts bleiben; das ist kein garantierter wall-clock Timeout bei langsamem Datenstrom. Bei Timeout keine Wiederholung ohne Prüfung. KI-Anfragen aus demselben Auth-Kontext sind sichtbar.
- `POST /api/agents/execute`: bei aktivem Worker unveränderte Anfrage `{id,digest}`; Status `running` wird in SQLite bestätigt, bevor externe I/O beginnt. Genehmigung und Start bleiben getrennt. Detailansicht/Jobliste neu laden, um Ergebnis zu sehen. Aktive Schritte können nicht gelöscht, widerrufen oder abgebrochen werden; es gibt noch keine laufende Provider-Abbruchfunktion. Bei Providerfehler `uncertain`; bei Prozessabbruch kann `running` stehen bleiben. Niemals automatisch erneut starten. Externe Wirkung prüfen, erst dann ggf. alten Job abbrechen und neuen bewusst erstellen. Folgeaufträge müssen weiterhin einzeln freigegeben und gestartet werden. Die dauerhafte Warteschlange bleibt manuell. Keine automatische KI-Planung, keine autonomen Aktionen, keine verteilten Worker, kein globales Exactly-once-Versprechen.
- Agentenjob-Daten sind im Standardserver SQLite-Klartext; AES-Backup schützt nur gespeicherte Sicherungsdatei. Keine automatische Synchronisierung oder Übernahme in lokalen Tresor.

## 5. System Health Center und Performance

In **Daten & Einstellungen → System Health Center** auf `Server prüfen` klicken. GET `/api/hardening/health` (Anmeldung notwendig) meldet Integrität, Schema, Revision, Datei-/Journal-/Jobzahlen, fehlende und nicht referenzierte Dateiinhalte, Speichergröße, Backupmodus und -anzahl sowie aktiven Worker-Typ. Keine Zugangsdaten oder Feldwerte. Vollprüfung ist bewusst manuell, kann bei großen Datenbeständen CPU und I/O beanspruchen; keine automatische Reparatur. Status `missingFiles > 0` kann aus noch nicht abgeschlossenem Datei-Abgleich stammen; eine vollständige Sicherung erfordert null fehlende Dateien. `orphanFiles` sind nicht automatisch gelöscht.

Der gehärtete Launcher verwendet fünf gebündelte Tabellenabfragen statt vorheriger Abfrage pro App/Tabelle/Datensatz; vorhandene Integritätsprüfungen bleiben. Drei Indizes für Parent-ID/Position. Test mit 1.500 Datensätzen: 1.507 → 8 SQL-Anweisungen einschließlich Prüfungen und Metadaten. Laufzeit schwankt; keine allgemeine Performancegarantie. Server schreibt weiterhin komplette Workspace-Datenstände intern, und Vollprüfung/Backup kann mehr Zeit als vorher kosten. Kein Streaming, kein Query-Cache, kein großer Lasttest.

## 6. Recovery: was geprüft wird, was nicht

`inspect` bzw. `verify` kontrollieren SQLite `integrity_check`, Foreign Keys, Workspace-Validierung, alle gespeicherten Dokument-SHA-256-Hashes und Größen, Journal-Verkettung und Kopf, Basisformat von Agentenjobs und verwaiste Joblogs. Dokumentmetadaten ohne BLOB werden separat als fehlende Dateien gezählt. Das prüft nicht die fachliche Richtigkeit, Vollständigkeit externer Dokumentquellen, jede historische Patch-Anwendung oder semantische Gültigkeit von Agentenantworten. Die Wiederherstellung auf einen neuen Stand setzt Delta-Stream und Head neu, leert Journal/Device Registry, setzt Event-Stream neu und leert Event-Einträge; nicht abgeschlossene Agentenjobs werden abgebrochen markiert und erhalten einen Logeintrag. Vor Wiederverbindung alter Clients: lokale Offlinedaten separat sichern, Konflikte manuell prüfen. Node-RED-Cursor neu initialisieren und externe Aktionen abgleichen. Schon ausgeführte externe Wirkungen werden nicht rückgängig gemacht, Datenbankhistorie nach Sicherungszeitpunkt kann fehlen. Keine automatische Rückspielung in Live-Datei. Vollständiger Server-Recovery-Drill:

1. Server und Automationen stoppen, aktuelle unveränderte Sicherung erstellen und alte Ordner aufbewahren.
2. Verschlüsseltes Backup auf neuem geschütztem Pfad `verify` und `restore`, Ergebnis `inspect`; keine fehlenden Dateien akzeptieren, wenn vollständiger Stand gefordert.
3. In isoliertem neuen Installationsordner öffnen, Server mit Anmeldung, aber KI-/Agenten-/Node-RED-Ausführung deaktiviert halten. Revisionsstand, Dokumente, Project Leadership, Berichte und Formeln stichprobenartig prüfen. Alte Konfigurationen/Secrets getrennt und bewusst übernehmen, nicht ungeprüft live schalten.
4. Geräte mit ungesyncten Änderungen gesondert behandeln. Alten Event-Cursor zurücksetzen. Erst nach manueller Freigabe Automationen wieder aktivieren. Rollback bleibt durch unangetastete Originaldateien möglich.

Die automatisierten Tests verwenden echte SQLite-Dateien mit Dokumentblob, Journal und Job und öffnen den wiederhergestellten Stand erneut. Sie stellen keine vollständige Wiederherstellung einer persönlichen Produktionsinstallation, Keychain oder Node-RED-Installation dar. Datenbank-Backup enthält keine TLS-Schlüssel, Server-/Node-RED-Konfiguration, Modelle, externe Flow-Ausführungsstände, App-Signierung oder lokale ungesyncte Daten; diese müssen separat gesichert werden. Originale lokale Schlüssel/Passwörter nicht vergessen.

## 7. Release Manager

`RELEASE_MANIFEST.json`: SHA-256-Dateiliste für dieses Quellpaket. `release-check` kontrolliert gelistete Dateien, keine Signatur und keine Vollständigkeitsprüfung zusätzlicher Betriebsdateien. Nach persönlicher Anpassung kann z.B. die Konfiguration absichtlich abweichen. `release-stage` prüft zusätzlich einen **separat vertrauenswürdig erhaltenen** SHA-256 des ZIP-Archivs, Pfade, Dateiliste, Größen und Hashes, und entpackt ausschließlich in einen neuen Ordner; keine Aktivierung, kein Überschreiben, keine ausführbaren Hooks und keine Datenbankmigration durch den Updater. Beispiel:

```sh
python3 platform_hardening.py release-stage FORGE_Studio_2.9_Platform_Hardening.zip ./FORGE-2.9-staged --sha256 ERWARTETER_SHA256
```

Der Hash ist kein Beleg für die Identität des Herausgebers, wenn Paket und Prüfsumme aus derselben kompromittierten Quelle stammen. Keine automatischen Downloads oder signierten Updates. Nach manueller Sicherung und Prüfung den neuen Launcher starten. Release-Staging schreibt Dateien 0600; Shellskripte mit `bash` und Python-Dateien mit `python3` aufrufen.

## 8. Acceptance-Framework

```sh
python3 run_acceptance.py --report ACCEPTANCE_RESULT.json
# Optional in einer geeigneten Testumgebung:
python3 run_acceptance.py --real-browser --apple-build --sqlcipher --ollama
```

Basistests: `run_tests.py` (42 bisherige Web-/Server-Tests), `test_hardening_storage.py`, `test_hardening_server.py`, `test_hardening_ui.py`, `AppleRuntime/Tests/run_native_tests.py` (3 Swift-/SQLite-/Bridge-Tests). Python Playwright, Chromium, Node.js, Swift-Compiler und SQLite-Entwicklungsbibliothek für Tests erforderlich. Optionale Tests mit echtem IndexedDB, SQLCipher, Ollama oder Xcode sind nicht automatisch bestanden, wenn Voraussetzungen fehlen. Bericht unterscheidet PASS, FAIL, NOT RUN und MANUAL / NOT RUN. Nicht ausgeführte Tests sind keine Freigabe. Siehe `ACCEPTANCE_2.9.md` für manuelle Prüfpunkte und `TESTERGEBNISSE_2.9.txt` für tatsächliche Ausgaben. Testskripte nutzen synthetische Daten; keine produktive SQLite-Datei als Testquelle verwenden.

AppleRuntime bleibt Source Preview. Kein macOS, Apple-SDK, Xcode oder echtes Apple-Gerät hier verfügbar; Swift-Core unter Linux kompiliert und getestet, WebKit-Bridge mit simuliertem Transport. Mindestziel macOS 13 / iOS & iPadOS 16 unverändert, nicht auf Geräten bestätigt. Kein `.app` oder `.ipa`. Der bisherige separate Dateitresor bleibt im WebKit-IndexedDB; echter iOS-Offline-Kaltstart, Keychain, Face ID und Share Sheet offen. Der reale Browser-Test wurde durch administrative Chromium-Navigationssperre blockiert. Ollama/Node-RED wurden durch HTTP- bzw. Funktionsfixtures getestet, nicht echte Laufzeit. Externe Modelle, Flow-Auswirkungen und Sicherheit selbst prüfen.

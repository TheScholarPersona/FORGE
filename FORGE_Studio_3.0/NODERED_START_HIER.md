# FORGE 1.0 · Node-RED Integration Edition

Dieses Paket erweitert FORGE Studio 1.0 um einen opt-in HTTP-Gateway, ohne das SQLite-Schema, den Workspace oder die vorhandene Formula-/Sync-/Dashboard-/Leadership-Engine zu ersetzen. Es enthält keine Node-RED-Installation. Es ist ein Entwicklungsstand, keine Produktions- oder Sicherheitsfreigabe.

## 1 · Architektur und Betriebsarten

```text
Safari (Mac, iPhone, iPad)
         │ FORGE HTTP/HTTPS + Sync
FORGE_NodeRED.py ── bestehender FORGE_Server.py ── FORGE.sqlite + Backups
         │                                           ▲
         └── POST an freigegebenen lokalen Flow        │
              127.0.0.1:1880/forge/...               │
                 Node-RED ── Token-API ───────────────┘
```

* Node-RED und FORGE laufen auf demselben Mac (oder einem entsprechend eingerichteten eigenen Rechner). Die Geräte greifen im Netzwerkbetrieb auf FORGE zu. Der neue Gateway ist nicht für die öffentliche Internetbereitstellung vorgesehen.
* Die neue Integration ist im Servermodus verfügbar. Die eigenständige HTML-Datei und bestehende Offline-Arbeit bleiben nutzbar, aber die Node-RED-Verbindung erfordert einen laufenden Server.
* Die bisherige direkte Node-RED-Anbindung innerhalb des Project Leadership OS bleibt unverändert. Das neue Gateway ist eine getrennte, zentrale Schnittstelle; bestehende Flows werden nicht automatisch migriert.
* FORGE besitzt weiterhin die Datenbank. Node-RED soll **nie direkt** SQL-Schreiboperationen auf FORGE.sqlite ausführen. Alle Änderungen über den Gateway benutzen die bestehenden Revisionen und Backups.

## 2 · Starten

1. Erstelle aus FORGE 1.0 ein JSON- und SQLite-Backup. Entpacke dieses Paket in einen neuen Ordner. Die neue Version nutzt das gleiche Datenformat. Übernimm bestehende Daten über den integrierten Import; alternativ kopiere die alte Datenbankdatei bei gestoppten Servern. Niemals zwei Server auf dieselbe Datenbank schreiben lassen.
2. Starte in diesem Ordner (Python 3):

```bash
python3 FORGE_NodeRED.py
```

Der Browser öffnet `http://127.0.0.1:8765/?mode=sqlite`. Initialisiere den Workspace, falls noch keiner existiert. In der FORGE-Navigation findest du **Node-RED Integration**. Das Integrationspanel öffnet einen neuen Browser-Tab. Ein Start mit `python3 FORGE_Server.py` bleibt möglich, aktiviert aber den neuen Gateway nicht.

Für den Zugriff auf iPhone/iPad siehe das ursprüngliche Handbuch `START_HIER.md`. Verwende den Gateway-Startbefehl statt des Standardservers:

```bash
python3 FORGE_NodeRED.py --lan 192.168.178.25
```

IP durch die eigene private Adresse ersetzen. Der LAN-Modus verwendet HTTPS und Basic Auth für die FORGE-Browseroberfläche. Für den Node-RED-Zugriff auf die API gilt der separate Bearer-Token. Das Zertifikat muss korrekt vertraut werden; TLS-Prüfung nicht deaktivieren. Das LAN-Interface ist nicht auf Loopback erreichbar: In der Node-RED-Umgebung die tatsächliche HTTPS-Adresse des Macs verwenden.

## 3 · Node-RED verbinden

Falls Node-RED bereits installiert ist, beende dessen laufende Instanz kontrolliert und starte sie mit den folgenden Umgebungsvariablen. Die beiden Token-Dateien werden beim ersten Gateway-Start erzeugt (Dateiberechtigung 0600); sie gehören nicht in Workspaces, Backups zum Teilen oder öffentliche Repositories. Die Befehle im FORGE-Ordner in einem zweiten Terminal ausführen:

```bash
export FORGE_BASE_URL='http://127.0.0.1:8765'
export FORGE_API_TOKEN="$(cat FORGE_NodeRED_API.token)"
export FORGE_FLOW_TOKEN="$(cat FORGE_NodeRED_FLOW.token)"
node-red
```

Im LAN-Modus stattdessen `export FORGE_BASE_URL='https://DEINE-IP:8765'` mit der echten IP und zusätzlich `export NODE_EXTRA_CA_CERTS="$PWD/TLS/FORGE_CA.crt"` vor dem Node-RED-Start. Die Bearer-API benutzt keinen Basic-Auth-Header. Lokale Aufrufe des Node-RED-HTTP-Endpunkts laufen über 127.0.0.1.

Konfiguriere Node-RED für einen lokalen Betrieb (z. B. `uiHost: "127.0.0.1"` in `settings.js`) und sichere Editor und HTTP-Endpunkte. Falls du bereits `httpNodeAuth` global eingerichtet hast, ist der Beispiel-Flow mit dem Bearer-Header allein nicht kompatibel; richte eine passende Middleware oder einen separaten authentifizierten lokalen Endpunkt ein, statt den bestehenden Schutz abzuschalten. Die Beispiele setzen Node-REDs Standard-HTTP-In-Pfad und Port 1880 voraus. Ein abweichender Port lässt sich in `nodered-config.json` einstellen. Dokumentation: https://nodered.org/docs/user-guide/runtime/securing-node-red und https://nodered.org/docs/user-guide/environment-variables .

Öffne den Node-RED-Editor (standardmäßig `http://127.0.0.1:1880`). Menü → Import → Datei `NodeRED_Beispielflows.json` auswählen → Importieren → Deploy. Die drei Beispiel-Flows verwenden nur Standard-Nodes:

* Katalog lesen: zeigt die ausdrücklich freigegebenen Tabellen und Feld-IDs im Debug-Bereich.
* POST `/forge/ping`: prüft das separate Flow-Token und beantwortet einen Aufruf aus FORGE.
* Datensätze lesen: benötigt zusätzlich `FORGE_TABLE_ID` als Umgebungsvariable (vor Node-RED-Start setzen). Der Debug-Node für Datensatzinhalte ist standardmäßig inaktiv.

Im FORGE-Panel `ping` auswählen, JSON prüfen und **Flow ausführen**. Die Antwort sollte `ok: true` enthalten. Bei HTTP 502: Node-RED läuft möglicherweise nicht, der Pfad/Token/Port stimmt nicht oder die Antwort war zu langsam. Die Ausführung kann bei Timeout bereits erfolgt sein: nicht blind wiederholen.

## 4 · Tabellen bewusst freigeben

Die Datei `nodered-config.json` ist absichtlich außerhalb des synchronisierten Workspaces gespeichert. Nur der lokale Administrator ändert sie. Die Tabelle-ID steht im Integrationspanel. Beispiel (ID ersetzen):

```json
{
  "port": 1880,
  "tables": {"MEINE-TABELLEN-ID": "read"},
  "flows": {"ping": "/forge/ping", "mein-flow": "/forge/mein-flow"}
}
```

`read` gestattet nur Lesen, `write` Lesen und Erstellen/Aktualisieren. Ohne Eintrag kein Zugriff. Einträge für Project Leadership werden selbst bei `write` auf `read` begrenzt. Es werden ganze Datensätze einschließlich ihrer Rohwerte freigegeben; daher niemals sensible Register unüberlegt freigeben, insbesondere keine PowerPoint-Vorlagen mit eingebetteten Daten. Berechnete Werte werden nicht als Rohdaten gespeichert und von dieser API nicht ausgewertet. Die Definition des Formel-Feldtyps ist im Katalog sichtbar. Konfigurationsänderungen gelten ab dem nächsten Aufruf. Flows dürfen nur unter `/forge/...` am lokal konfigurierten Port liegen; keine externen URLs, Weiterleitungen oder Browser-Credentials.

## 5 · API-Referenz für Node-RED

Für alle Maschinenaufrufe: Header `Authorization: Bearer <FORGE_API_TOKEN>`. Keine Token in URLs. Die API akzeptiert keine Browser-Origin-Anfragen. Im HTTP-Request-Node den Bearer-Header z. B. in einem Function-Node aus `env.get('FORGE_API_TOKEN')` setzen, wie in den Beispielen. Nicht die komplette Nachricht debuggen (sie kann den Header enthalten).

| Methode / Pfad | Antwort / Bedeutung |
|---|---|
| GET `/api/nodered/catalog` | Aktuelle Workspace-Revision, freigegebene Tabellen, Feld-IDs und Typen |
| GET `/api/nodered/records?table=ID&offset=0&limit=50` | Rohdatensätze, Gesamtzahl und Revision. Limit 1–100, Offset ≥0. Bei mehrseitigem Lesen Revisionen vergleichen. |
| POST `/api/nodered/record` | Einen generischen Datensatz erstellen oder aktualisieren; JSON-Objekt, maximal 64 KiB |

Beispiel für einen kontrollierten Schreibvorgang (zuerst aktuelle IDs und Revision aus Katalog lesen; in Node-RED manuell als HTTP-Request-Node konfigurieren):

```json
{
  "table": "TABELLEN-ID",
  "operation": "create",
  "id": "ca20d6e4-c0fd-4a0b-99b3-1e6cb8b2b749",
  "values": {"FELD-ID": "Neue Aufgabe"},
  "baseRevision": 0
}
```

Jeden neuen Datensatz mit eigener kanonischer UUID versehen; bei Wiederholung desselben Vorgangs dieselbe UUID verwenden. `update` benötigt die vorhandene ID und ändert nur die angegebenen Felder. Zahlen sind JSON-Zahlen, Checkboxen echte JSON-Booleans, Datum `YYYY-MM-DD`, Auswahllisten enthalten exakt die zulässige Option, Referenzen die Ziel-Datensatz-ID. Pflichtfelder und neue Werte werden geprüft; Formelwerte können nicht gesetzt werden. Keine Löschungen, keine Schemaänderungen, keine Änderungen am geschützten Leadership-Modul. Bestehende Werte, die nicht geändert werden, bleiben erhalten. Jede erfolgreiche Änderung erhöht die Workspace-Revision und erzeugt ein SQLite-Backup. FORGE-Sync erkennt die Änderung wie andere Serverrevisionen.

* 200: erfolgreich; Antwort enthält Datensatz und neue Revision.
* 400: ungültige Daten oder Struktur; Eingabe prüfen.
* 403: fehlende Berechtigung / Token; Konfiguration prüfen.
* 404: Datensatz bzw. Route nicht gefunden.
* 409: Konflikt oder bereits vorhandene ID; zuerst erneut lesen, Änderungen prüfen, dann bewusst erneut versuchen. Niemals blind Revision überschreiben.

### Flow aus FORGE starten

Im Panel auswählbarer Flow und JSON-Objekt. Aufruf über die Browser-API `/api/nodered/trigger` mit bestehender FORGE-Authentifizierung im LAN und Header `X-Forge-Write: 1`. Der Server sendet ausschließlich die explizit bestätigte Nutzlast als JSON mit separatem Flow-Token an den lokalen Node-RED-Endpunkt. Der Beispiel-Flow antwortet unmittelbar. Da der bestehende FORGE-HTTP-Server Requests seriell verarbeitet, muss ein aufgerufener Flow zuerst antworten und darf nicht vor der Antwort synchron auf die FORGE-API zurückrufen; sonst droht ein Timeout. Folgearbeiten nach der Antwort in Node-RED abzweigen. Die Antwort wird auf 64 KiB begrenzt; keine automatische Wiederholung. Die vorhandene interne Automation Engine wird durch API-Schreibvorgänge nicht automatisch ausgelöst. Zeitpläne und Auslöser für externe Integrationen können in Node-RED konfiguriert werden (Inject, MQTT etc.); sie laufen nur, solange Node-RED läuft. Keine automatische Übergabe sämtlicher FORGE-Ereignisse in dieser Edition.

## 6 · Sicherheit, Grenzen und Tests

* Token bei Bedarf rotieren: FORGE und Node-RED stoppen, jeweilige Token-Datei löschen, FORGE neu starten und Node-RED mit den neu eingelesenen Werten neu starten. Die Dateien nicht teilen. Keine öffentliche Portweiterleitung. Loopback-Betrieb vertraut wie die bisherige FORGE-Version lokalen Prozessen; LAN-Betrieb verlangt HTTPS/Browser-Login bzw. API-Token. Keine Multi-User-Rollen oder verschlüsselte SQLite-Datei.
* Der Gateway ist keine allgemeine Proxy-Schnittstelle. Ausgehend nur 127.0.0.1 und freigegebene Pfade. Der HTTP-Server ist seriell; keine Hochlast- oder Echtzeit-Gateway-Garantie.
* Die ursprünglichen Einschränkungen (JSON-Arbeitskopien, Safari/PWA/WASM nicht vollständig getestet) bleiben. Node-RED-Runtime und Beispiel-Deploy wurden mangels Installation nicht live geprüft. HTTP, Datenbank, Token und der ausgehende Aufruf gegen einen Mock wurden getestet. Keine umfassende Sicherheitsprüfung.
* Test: `python3 test_nodered.py` (Standardbibliothek). Alle Tests: `python3 run_tests.py` (weitere Abhängigkeiten siehe ursprüngliches Handbuch).

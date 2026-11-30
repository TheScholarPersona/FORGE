# FORGE Studio 2.7 — Agent & Orchestration Engine

**Development Preview.** Basis: vollständiges Release 2.6. Die bestehenden Module und ihre Speicher- und Sync-Verfahren bleiben bestehen. Neu ist ein manuell bedienter, dauerhaft gespeicherter Agenten-Orchestrator, kein autonomer Agentendienst.

## 1. Start, Upgrade und Sicherheit

1. Auf allen Geräten Änderungen synchronisieren, lokale Workspace- und separate verschlüsselte Dokument-Backups erstellen. Einen vollständigen SQLite-Snapshot einschließlich Dateiblobs sichern. Alte Clients schließen, den bisherigen Server stoppen.
2. ZIP in einen neuen Ordner entpacken. Konsistenten SQLite-Snapshot unter `FORGE.sqlite` in den neuen Ordner übernehmen. Bestehende TLS-/Passwort-/Node-RED-Konfigurationen und Token nur bewusst aus dem alten Ordner übernehmen; keine Geheimnisse aus dem ZIP erwarten. Gleichen Browser-Ursprung verwenden. Siehe auch `START_2.6.md`, `START_2.4.md`, `START_2.3.md`, `START_2.2.md` und `NODERED_START_HIER.md`.
3. Ohne Agentenfunktion: `python3 FORGE_NodeRED.py --auth`. Die neue Schnittstelle ist standardmäßig deaktiviert, andere Funktionen bleiben verfügbar.
4. Für Ollama, bereits lokal installierte kompatible Modelle vorausgesetzt, in Terminal 1 einen lokal gebundenen Dienst starten (siehe 2.6-Handbuch; vorhandenen Dienst zuvor stoppen/konfigurieren):

```sh
OLLAMA_HOST=127.0.0.1:11434 OLLAMA_NO_CLOUD=1 ollama serve
```

In Terminal 2, im FORGE-Ordner:

```sh
export FORGE_AI_ENABLE=1
export FORGE_AI_CHAT_MODELS='llama3.2'
export FORGE_AI_EMBED_MODELS='embeddinggemma'
export FORGE_AGENT_ENABLE=1
python3 FORGE_NodeRED.py --auth
```

Modellnamen sind Beispiele, keine automatisch installierten Modelle. Nur wirklich lokal installierte Modelle freigeben. Ollamas Cloud-Deaktivierung und ausgehende Netzwerkverbindungen des Dienstes selbst überprüfen. FORGE sendet nicht an externe Adressen, kann aber den lokalen Dienst nicht sandboxen. `FORGE_AI_PORT` erlaubt die Konfiguration eines anderen lokalen Ports; Zielhost bleibt 127.0.0.1. Im LAN `--lan <private-ip>` statt unverschlüsseltem Remote-Zugriff verwenden; Zertifikate wie bisher einrichten. Keine öffentlichen Ports freigeben.

Öffnen: http://127.0.0.1:8765, anmelden, **FORGE Agents → Gateway & Warteschlange laden**. Der einfache `FORGE_Server.py` bietet die neue Agenten-API nicht. Die eigenständige HTML-Datei unterstützt Entwurf/JSON-Export; Job-Warteschlange und Ausführung benötigen die authentifizierte Node-RED-Serveredition. Die Planentwürfe im Browser sind flüchtig, nicht synchronisiert.

## 2. Agenten-Designer und Ablauf

- Sechs Profile (Executive, Research, Document, Knowledge, Analysis, Process) enthalten jeweils zwei editierbare Schrittvorlagen. Research durchsucht ausschließlich vorhandene FORGE-Quellen, nicht das Web. Der Process-Agent erstellt Vorschläge, keine automatischen Änderungen. Executive verwendet Leadership-Register; Document verwendet gespeicherte Dokumentversionstexte, nicht Binärdatei-Parsing. Mind-Auswahl kann für alle Profile übernommen werden.
- Auftragsname und Aufgabe eingeben, Profil-Schritte einsetzen, Quellen anhand der lokalen RAG-Suche finden und prüfen. Optional einzelne Quellen abwählen oder aus Mind übernehmen. RAG-Suche ist lexikalisch gewichtet; semantische Vorauswahl in Mind/Intelligence aus 2.5/2.6 bleibt separat verfügbar.
- Bis zu sechs Schritte hinzufügen, entfernen und verschieben. Für jeden Schritt Tool, erlaubtes Modell/Flow, Modus und Instruktion wählen. Optional einen Ausschnitt (max. 1.200 Zeichen) des unmittelbar vorherigen Ergebnisses zur nächsten Anfrage hinzufügen. Dieser Ausschnitt ist unverifiziert; er wird in der nächsten Freigabe angezeigt. Es gibt keine dynamisch durch das Modell erzeugten ausführbaren Pläne, Verzweigungen, Schleifen oder parallelen Agenten.
- **Auftrag prüfen & einreihen** zeigt das genaue JSON inklusive der Quellenauszüge. Bestätigen speichert den Plan in SQLite, startet aber nichts. Der Snapshot ist danach unveränderlich; eine geänderte Aufgabe oder Quellen erfordern einen neuen Auftrag. Bei verlorener Antwort zur Erstellung zunächst die Warteschlange neu laden; erneutes Erstellen könnte einen zweiten Job anlegen, der aber nicht selbst startet.
- **Nächsten Schritt prüfen & genehmigen** zeigt den konkreten Zielhost/Port/Pfad, Nutzdaten und SHA-256-Freigabehash. Erst bestätigen. Danach **Genehmigten Schritt starten** wählen und erneut prüfen/bestätigen. Die Freigabe wird gespeichert, kann widerrufen werden und überlebt einen regulären Serverneustart. Zieländerungen machen sie ungültig. Es ist immer nur der nächste Schritt möglich.
- Nach Abschluss Antwort, Quellenmarker und Log lesen. Nur gültige Labels werden als vorhandene Quellen erkannt; inhaltliche Belegbarkeit wird nicht garantiert. Quellenauszüge werden im Job angezeigt, auch wenn aktuelle Originale später geändert werden. Für den nächsten Schritt erneut genehmigen/starten. Modelltexte werden als Text gerendert, nicht als HTML oder ausführbarer Code.
- Abbruch beendet die Warteschlange, macht externe Wirkungen nicht rückgängig. Unklare oder unterbrochene Schritte niemals blind wiederholen. Vor neuem Auftrag externe Wirkung prüfen. Fertige/abgebrochene Jobs können nach ausdrücklicher Bestätigung gelöscht werden. Alte Backups und mögliche SQLite-Dateireste bleiben bestehen; keine sichere Löschung.

## 3. Tool Registry und Node-RED

Zwei fest implementierte Tools: `ollama.chat` (nur Text, keine Modell-Tools) und `nodered.flow` (fester Loopback-Host, Pfade aus `nodered-config.json`, zusätzlich `FORGE_AGENT_FLOWS`). Keine Shell, keine frei eingegebenen URLs, keine Datenbank-Schreibtools. Authentifizierung: bisheriges Basic-Auth-Konto, Host-/Origin-Prüfung und Schreibheader; kein neues Rollenmodell. Der Hash bindet den konkreten Schritt, ist aber kein Authentifizierungstoken und keine digitale Signatur.

Beispiel-Flow `NodeRED_Agents_Beispielflow.json` in Node-RED importieren, deployen. In die vorhandene `flows`-Map in `nodered-config.json` ergänzen (übrige Einträge unverändert lassen):

```json
{"agent-review":"/forge/agent-review"}
```

Vor dem FORGE-Start zusätzlich `export FORGE_AGENT_FLOWS='agent-review'` setzen. Node-RED mit dem bestehenden `FORGE_FLOW_TOKEN` aus der gleichnamigen Token-Datei als Umgebungsvariable starten; siehe Node-RED-Handbuch. Der Beispiel-Flow prüft Token und Job-ID, antwortet nur mit Metadaten, speichert nichts und ruft nichts extern auf. Kein deduplizierender Workflow-Server. Eigene Flows sind eine separate Vertrauensgrenze: sie können Netzwerkzugriffe oder Datenänderungen ausführen. Nur überprüfte Flows explizit erlauben, möglichst read-only; stabile `executionId` (`jobId:step`) zur dauerhaften Deduplizierung am Empfänger verwenden. Auch die alte Node-RED-API bleibt getrennt bestehen. Node-RED-Laufzeit ist nicht Bestandteil des Pakets.

## 4. Zustandsmaschine und Dauerhaftigkeit

```
job.pending -> step.approved -> step.running -> step.succeeded
                 |                   |                  |
                 +-- revoke ---------+ (nur approved)    +-- next step.pending oder job.succeeded
                                     +-- step.uncertain (Fehler)
```

`running` wird **vor** dem Netzwerkaufruf zusammen mit dem Log in einer SQLite-Transaktion bestätigt. Das Ergebnis wird in einer zweiten Transaktion gespeichert. Bei Fehler, Timeout oder Prozessabbruch zwischen beiden Transaktionen kann die externe Wirkung unbekannt sein. Es gibt absichtlich keinen automatischen Retry. `running` nach Neustart und `uncertain` sind nicht ausführbar. Ein neuer Schritt beginnt nicht automatisch. Die serverseitige Serialisierung verhindert konkurrierende Ausführung in derselben Instanz. Nur eine Serverinstanz darf dieselbe SQLite-Datei betreiben. Keine Exactly-once-Garantie über Backup-Rollbacks, mehrere Prozesse oder externe Dienste hinweg.

Der Queue-Dienst ist persistent, aber kein Hintergrundworker. Der bisherige HTTP-Server bearbeitet Anfragen seriell; lange KI-Aufrufe können andere Anfragen verzögern. Ein Client-Abbruch kann eine bereits gestartete Operation nicht stoppen. Browser oder Server muss bei jeder manuellen Ausführung erreichbar sein. Der bisherige lokale Offline-Modus und Delta-Sync für Workspace-Daten bleiben unverändert.

## 5. API (nur authentifizierter Gateway)

Alle `/api/agents/*`-Routen verlangen die reguläre Serveranmeldung (`--auth` oder LAN-Modus). POST: `Content-Type: application/json`, `X-Forge-Write: 1`. Keine Bearer-Freigabe für Node-RED; Node-RED empfängt lediglich ausdrücklich ausgeführte Schritte.

| Methode / Pfad | Funktion |
|---|---|
| GET `/api/agents/status` | Aktivierung, Profile, Tool- und Ziel-Allowlist, Limits |
| GET `/api/agents/jobs` | Job-Metadaten und Fortschritt |
| GET `/api/agents/job?id=UUID` | vollständiger Job und Execution Log |
| GET `/api/agents/preview?id=UUID` | konkreter nächster Auftrag und Hash |
| POST `/api/agents/create` | Plan speichern, keine Ausführung |
| POST `/api/agents/approve` | `{id,digest}`; nächsten Schritt genehmigen |
| POST `/api/agents/execute` | `{id,digest}`; genehmigten Schritt ausdrücklich starten |
| POST `/api/agents/revoke` | `{id}`; Freigabe widerrufen |
| POST `/api/agents/cancel` | `{id}`; Job beenden |
| POST `/api/agents/delete` | `{id}`; fertigen/abgebrochenen Job und Log entfernen |

Beispiel-Plan (mit zugelassenem Modell und einer Quelle):

```json
{
  "name":"Executive Review", "profile":"executive", "question":"Was ist kritisch?", "revision":42,
  "sources":[{"label":"S1","ref":"record:example","title":"Projektstatus","excerpt":"Budgetprüfung offen."}],
  "steps":[{"tool":"ollama.chat","target":"llama3.2","mode":"executive","instruction":"Risiken analysieren","previous":false}]
}
```

Nur diese definierten Felder werden akzeptiert. Die Quellen sind ein vom angemeldeten Client freigegebener Snapshot, keine serverseitig überprüfte Behauptung über ihren Ursprung oder ihre Aktualität. API-Aufrufer im gemeinsamen Admin-Vertrauensbereich können eigene Quelltexte liefern und Freigaben erteilen; der Server kann nicht beweisen, dass ein Mensch tatsächlich die Vorschau gelesen hat.

## 6. Speicherung, Sync, Backup und Datenschutz

Additive Tabellen in derselben SQLite-Datenbank (beim ersten Agenten-API-Aufruf angelegt): `forge_agent_jobs` (UUID und JSON-Job inkl. Quellsnapshot, Plan, Zustände, Freigaben, Antworten), `forge_agent_log` (Sequenz, Job-ID, Schrittnummer, Ereignis, Zeit). Statusänderung und Log werden atomar zusammen geschrieben. Agenten-Log enthält keine Inhalte, ist aber nicht manipulationssicher. Es ist getrennt vom Workspace-Audit und Event Bus, und erzeugt keine Datensatz-Events. Die bisherigen Workspace-Tabellen und Delta-Protokolle werden nicht durch Agentenantworten verändert.

**Jobdaten liegen serverseitig im Klartext**, auch bei lokal aktiviertem verschlüsseltem Workspace-/Dateitresor. Die lokale IndexedDB enthält keine neue dauerhafte Agentenwarteschlange. Browser-Entwürfe und geladene Antworten verbleiben im RAM der Sitzung, werden beim Verlassen des Bereichs aus dem UI-Zustand entfernt; kein garantierter sicherer RAM-Wipe. Planexporte sind Klartext. Keine automatische Übernahme der Modellantwort in fachliche Daten. Die reguläre FORGE- und Node-RED-API behält ihre bisherigen Funktionen; die separate Node-RED-Trust-Grenze wird dadurch nicht eingeschränkt.

Der SQLite-Snapshot (`/api/database`) enthält Job- und Logtabellen, ebenfalls die bei regulären Workspace-Änderungen angelegten SQLite-Sicherungen. Workspace-JSON-/verschlüsselte Workspace- und Dokumentexports enthalten **keine Jobs**. Nach neuen Agentenaufträgen einen vollständigen SQLite-Snapshot erstellen, sofern die Historie gesichert werden soll; keine zusätzliche automatische Sicherung bei jedem Agentenstatus. Serverordner und Backups auf verschlüsseltem Volume lagern, Zugriff beschränken. Vor Wiederherstellung einer alten SQLite-Kopie Gateway deaktiviert lassen, alle nicht abgeschlossenen Jobs/Freigaben mit externen Wirkungen abgleichen und gegebenenfalls abbrechen. Niemals restaurierte Freigaben blind starten. Serverweite Jobs sind über angemeldete Geräte abrufbar, aber nicht über den lokalen Offline-Delta-Sync synchronisiert.

## 7. Grenzen und Prüfstatus

| Bereich | Grenze |
|---|---|
| Jobs | 50 gleichzeitig gespeichert (inkl. fertiger Jobs) |
| Schritte | 1–6, sequenziell |
| Quellen | 1–12, je max. 6.000 Zeichen Auszug, insgesamt 32.000 |
| Aufgabe / Schrittinstruktion | 3.000 / 1.500 Zeichen |
| Vorheriges Ergebnis | max. 1.200 Zeichen, opt-in je Schritt |
| Request | max. 400.000 Bytes JSON; Flow-Payload 64.000 Bytes |
| Modellantwort | max. 32.000 Zeichen; bisheriger `num_predict` 1.800 |
| Flow-Antwort | max. 32.000 Bytes |
| Socket-Timeouts | Modell 45 s (bestehender Gateway), Node-RED 8 s; keine harte Gesamtlaufzeit |
| Execution Log | letzte 200 Einträge pro Job |

Tests: `python3 run_tests.py` (Python 3, Node.js, Playwright und Chromium; siehe frühere Handbücher). Neue Suiten: `test_agents_server.py` mit realem HTTP und SQLite, `test_agents_ui.py` mit Chromium und simuliertem Speicher/Transport, `test_agents_flow.js` mit isoliertem Flow-Funktionstest. Ollama/Node-RED sind Testgegenstellen bzw. JavaScript-Funktion, keine echten installierten Laufzeiten. Die realen IndexedDB-, Safari-, iOS- und PWA-Akzeptanztests sowie ein unabhängiges Sicherheitsaudit sind weiterhin offen. Nicht mit vertraulichen Produktivdaten einsetzen, bevor lokale Speicherung, Recovery, Netzwerkgrenzen und Berechtigungen praktisch geprüft wurden.

Technische Referenz: `agent_gateway.py`, `agent-designer.js` (in der Haupt-HTML eingebettet), `NodeRED_Agents_Beispielflow.json`. Ältere Dokumentation und Tests sind absichtlich vollständig enthalten. Interner HTML-Dateiname bleibt `FORGE_Studio_1.0.html` für Server-/Testkompatibilität.

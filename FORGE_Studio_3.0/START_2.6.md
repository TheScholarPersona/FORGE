# FORGE Studio 2.6 — Intelligence Engine

**Development Preview.** Grundlage: vollständiges Release 2.5 Mind & Knowledge Graph. Keine Produktionsfreigabe, kein unabhängiges Sicherheitsaudit. Ollama und Node-RED sind optionale separate Dienste, nicht im ZIP enthalten. Die bisherigen Handbücher bleiben gültig; dieses Kapitel ergänzt die KI-Funktionen.

## 1. Installation und Upgrade

1. In 2.5 alle Geräte synchronisieren, separaten Datei-Abgleich ausführen, lokale ungesendete Arbeitsstände sichern. Verschlüsseltes Workspace-Backup und separates verschlüsseltes Dateibackup erstellen. Nach vollständigem Abgleich einen konsistenten SQLite-Snapshot exportieren. Wiederherstellung mit Testdaten prüfen.
2. Alte Clients schließen, alten Server stoppen. ZIP in separaten Ordner entpacken. Konsistenten Snapshot als `FORGE.sqlite` in den neuen Ordner kopieren. Nicht die laufende SQLite-Datei ohne WAL kopieren. Bestehende Token, Passwortdatei, Node-RED-Freigaben und TLS-Dateien bewusst übernehmen, geschützt und mit restriktiven Dateirechten. Alternativ JSON plus Dateibackup importieren, nicht beide Verfahren unkontrolliert kombinieren. Details siehe START_2.3.md bis START_2.5.md.
3. Ohne KI-Integration starten: `python3 FORGE_NodeRED.py --auth`. Browser: `http://127.0.0.1:8765/?mode=sqlite`. LAN wie bisher mit `--lan <private IP>` und HTTPS/CA-Vertrauen. Nicht öffentlich exponieren. Browser-Ursprung (Adresse, Port, Protokoll) beibehalten, damit der lokale Tresor erreichbar bleibt. Alle Clients aktualisieren. Neue PWA-Cache-ID, kein neues DB-Schema. Interner HTML-Dateiname bleibt `FORGE_Studio_1.0.html` für Server und Tests; Einzel-HTML ist bytegleich.
4. In der Hauptnavigation **FORGE Intelligence** öffnen. Im Einzelplatzmodus sind lokale Retrieval und JSON-Kontextexport möglich; Chat und Embeddings per Gateway benötigen den Server. Bisherige Offline-Embedding-Importe und der CLI-Adapter aus 2.5 bleiben erhalten.

## 2. Optional: lokales Ollama aktivieren

FORGE lädt keine Modelle herunter, installiert keine Runtime und nimmt keinen automatischen Kontakt zu einem Modell auf. Installiere Ollama selbst, lade gewünschte **lokale** Modelle zuvor bewusst herunter. `ollama list` zeigt installierte Modelle. Folgende Modellnamen sind Beispiele, keine Hardwareempfehlung. Ausreichend RAM und Kontextfenster erforderlich.

### Auf dem Mac, Terminal 1 (Ollama)

Wenn der Ollama-Dienst bereits läuft, nicht einen zweiten Server auf demselben Port starten. Beende ihn zuerst oder konfiguriere den vorhandenen Dienst. Cloud-Funktionen deaktivieren und auf Loopback beschränken. Die offizielle Dokumentation beschreibt `OLLAMA_NO_CLOUD=1` oder `disable_ollama_cloud: true` in `~/.ollama/server.json`; vorhandene Einstellungen nicht überschreiben. Bei macOS-App Umgebungsvariablen ggf. über `launchctl setenv` setzen und App neu starten. Kontrolliere den Logeintrag `Ollama cloud disabled: true`. Ein lokaler Modellserver ist eine separate Vertrauensgrenze; für sensible Daten zusätzlich dessen Netzwerkzugriffe blockieren und Offline-Betrieb verifizieren. Kein Cloud-Login oder Cloud-Modell verwenden.

```bash
OLLAMA_HOST=127.0.0.1:11434 OLLAMA_NO_CLOUD=1 ollama serve
```

Die Modelle müssen lokal vorhanden sein. Beispiel (bewusst vor dem Offline-Betrieb herunterladen): `ollama pull llama3.2` und `ollama pull embeddinggemma`. Keine Daten aus FORGE werden dabei übertragen. Bei knappem Speicher kleinere lokal installierte Modelle wählen. Die Chat-API kann bei zu kleinem Modell-Kontext Teile des Prompts abschneiden; lieber wenige präzise Quellen auswählen und Modellkontext passend konfigurieren (`OLLAMA_CONTEXT_LENGTH` oder Modellparameter). Das Gateway misst Zeichen, nicht Tokens. Kein automatisches Modell-Pulling.

### Terminal 2 (im FORGE-Ordner)

```bash
export FORGE_AI_ENABLE=1
export FORGE_AI_CHAT_MODELS='llama3.2'
export FORGE_AI_EMBED_MODELS='embeddinggemma'
# optional, Standard 11434:
export FORGE_AI_PORT=11434
python3 FORGE_NodeRED.py --auth
```

Mehrere Modelle per Komma ohne Leerzeichen freigeben. Modellnamen exakt wie in `ollama list`. Die Wahl ist austauschbar innerhalb des Ollama-API-Vertrags. Keine frei konfigurierbare externe Provider-URL. Der Gateway ist standardmäßig deaktiviert und funktioniert nur mit aktivierter FORGE-Serverauthentifizierung. Für LAN-Betrieb wie bisher HTTPS. Deaktivieren: Server mit `FORGE_AI_ENABLE=0` oder ohne die Variable neu starten. Das Modell kann nicht aus der UI installiert, geändert oder gestartet werden. `Gateway prüfen` liest ausschließlich die FORGE-Konfiguration und die ggf. freigegebenen Node-RED-Flows; es ist kein Live-Gesundheitstest für Ollama.

Ollama-Dokumentation: https://docs.ollama.com/api/chat , https://docs.ollama.com/api/embed , https://docs.ollama.com/faq (Abschnitte lokale Konfiguration, Cloud deaktivieren und Kontextfenster).

## 3. Bedienung: persönlicher KI-Chat und RAG

1. `FORGE Intelligence` > `Gateway prüfen`. Chatmodell und Assistent wählen. Frage eingeben.
2. `Quellen automatisch finden` führt eine **lokale** gewichtete Wortsuche auf dem vorhandenen Mind-Index aus. Titeltreffer zählen höher als Texttreffer, mehrere Wörter werden additiv gewichtet. Häufige Füllwörter werden ausgelassen. Die sechs besten Kandidaten werden vorausgewählt, bis zu 100 Treffer angezeigt. Alternativ bereits in FORGE Mind ausgewählte Quellen übernehmen. Maximal 12 Quellen markieren. Keine Anfrage an Ollama in diesem Schritt.
3. `KI-Anfrage prüfen` zeigt den vollständigen Auftrag (Modell, Modus, Frage, Quellen-ID, Titel, exakter Quellenauszug). Abbrechen sendet nichts. Erst `Freigeben und ausführen` sendet exakt diesen Auftrag an den lokalen Gateway. Die Quelle ist ein Snapshot zum Zeitpunkt der Vorschau, nicht eine dynamische Referenz; spätere Änderungen werden nicht unbemerkt in den bereits freigegebenen Auftrag übernommen.
4. Die Antwort erscheint im Dialogverlauf. Quellenmarker `[S1]`, `[S2]` usw. werden gegen die freigegebenen Quellen abgeglichen. Unbekannte Marker werden angezeigt, keine Behauptung wird dadurch verifiziert. Aufklappen zeigt den tatsächlich gesendeten Quellenauszug; `Aktuelle Quelle öffnen` führt zum heutigen Datensatz oder Dokument (kann inzwischen verändert sein). RAG-Antworten können falsch, unvollständig, halluziniert oder durch manipulierte Dokumente beeinflusst sein.
5. `Nachfrage vorbereiten` kopiert einen begrenzten Teil der letzten Frage und Antwort in das editierbare Fragefeld. Du ergänzt die neue Frage und prüfst sie erneut. Es gibt keine implizit mitgesendete Historie. Maximal zehn sichtbare Antworten pro Sitzung. Bei Verlassen des Bereichs, Neuladen, Sperren oder `Dialog löschen` werden die lokalen Chatdaten verworfen. Kein Chatverlauf in SQLite, IndexedDB, Delta-Journal oder Backup. RAM und externe Dienstlogs können Daten enthalten, keine sichere RAM-Löschung zugesichert. Bereits freigegebene und laufende Modellanfragen werden durch Verlassen nicht zwingend serverseitig abgebrochen; spätere Antworten werden nicht mehr angezeigt.

### Assistenten

- **Persönlicher KI-Chat:** frei formulierte Frage, modulübergreifende Quellen.
- **Executive Briefing:** automatische Vorauswahl aus Project Leadership OS-Datensätzen; Modell erhält eine Anweisung zur Trennung von Fakten, Risiken, Entscheidungen und Empfehlungen. Es ersetzt keine fachliche Analyse, Finanzberechnung oder Governance-Freigabe. Die Auswahl kann manuell erweitert werden.
- **Dokumentenzusammenfassung:** automatische Vorauswahl aus vorhandenen Dokumentversionen und ihren Indextexten. Binärdateien werden nicht an die KI übertragen. PDF-/Office-Textextraktion und OCR sind weiterhin externe Aufgaben wie in 2.4; bei leeren Indextexten vor der Analyse Text importieren.
- **Wissensverbindungen:** textliche Vorschläge für Quellbeziehungen mit Begründung und Referenzen. Kein automatisches Erzeugen oder Ändern von Kanten; geprüfte Vorschläge bei Bedarf manuell in FORGE Mind umsetzen.

`Kontext exportieren` exportiert denselben überprüften Auftrag als Klartext-JSON. Keine automatische externe Weitergabe. Auch im Einzelplatzmodus ohne KI-Modell verwendbar; `model` kann dort leer sein. Die frühere `forge-rag-context`-Schnittstelle aus 2.5 bleibt bestehen.

## 4. Embeddings und semantische Suche

Wähle Quellen und das freigegebene Embedding-Modell. `Embeddings erstellen` zeigt die exakten Texte (Titel + Zeilenumbruch + Mind-Indextext). Nach Bestätigung sendet FORGE einen Batch mit bis zu 12 Texten direkt an den Gateway. WebCrypto berechnet pro Quelle den SHA-256-Digest. Die Antwort wird in einem temporären Ergebnisbereich gehalten. **Erst `Vektoren ausdrücklich übernehmen`** schreibt die Vektoren in `mind.vectors`, nach erneutem Digest-Vergleich mit dem aktuellen Index und Validierung des gesamten Workspace. Geänderte Quellen werden abgelehnt. Bestehende Vektoren desselben Modells und derselben Quelle werden ersetzt; andere Modelle bleiben erhalten. Keine Hintergrundindexierung und kein automatischer Import. Bei zu langem Text wird der Auftrag abgelehnt statt gekürzt, da der Hash zum vollständigen Mind-Indextext passen muss. Alte Vektoren mit geändertem Text werden bei der semantischen Suche ausgeschlossen.

`Semantisch suchen` zeigt zunächst die Suchfrage zur Freigabe. Der lokale Modellserver berechnet den Anfragevektor. Kosinus-Ähnlichkeit wird anschließend lokal im Browser gegen gültige gespeicherte Vektoren desselben Modells berechnet. Treffer werden erneut nur vorausgewählt; die Chat-Anfrage erfordert eine separate Freigabe. Die gleiche Modellversion/Dimension verwenden; Änderung des Modells unter gleichem Namen kann eine Neuindexierung erfordern. Keine spezialisierte ANN-Datenbank, keine automatische Mischung von lexikalischem und semantischem Ranking. Das bereits in 2.5 unterstützte externe Vektor-Importformat bleibt kompatibel.

## 5. Node-RED (optional)

Die bestehende API und der Event Bus bleiben erhalten. Zusätzlich kann Intelligence einen **explizit freigegebenen** Chat-Auftrag über den bestehenden `/api/nodered/trigger`-Gateway an einen freigegebenen Flow übergeben. `Gateway prüfen` liest die Flow-Liste; `Node-RED-Auftrag prüfen` zeigt die vollständige Nutzlast einschließlich der ausgewählten Quellen. Diese manuelle Übergabe kann private Wiki-Inhalte enthalten, wenn der Benutzer sie bewusst freigibt. Maschinenzugriffe über die bestehende Quellen-API bleiben dagegen strikt an Tabellen- und Dokumentberechtigungen gebunden. Nur vertrauenswürdige Flows freigeben: Node-RED kann selbst externe Dienste ansprechen oder Daten ändern. FORGE kann dessen Verhalten nicht kontrollieren. Die Modell-API selbst ist nicht für das Node-RED-Bearer-Token freigegeben.

Der neue `NodeRED_Intelligence_Beispielflow.json` ist ein **Diagnoseflow**, keine autonome KI-Orchestrierung. Importiere ihn in eine abgesicherte Node-RED-Instanz, setze `FORGE_FLOW_TOKEN` gemäß NODERED_START_HIER.md und deploye. Ergänze in `nodered-config.json` unter `flows` (bestehende Schlüssel beibehalten):

```json
{"ai-review":"/forge/intelligence-review"}
```

Wähle `ai-review` in Intelligence und bestätige einen Testauftrag. Der Flow prüft Token und Struktur und liefert nur `accepted`, Modus, Quellenanzahl und `processed:false` zurück; er loggt keine Quellen, führt keine Aktionen aus und ruft keine KI auf. Der bestehende Gateway akzeptiert maximal 64 KiB JSON und wartet bis zu ca. drei Sekunden pro Socket-Operation. Längere Modelljobs benötigen eigene Flow-Architektur; der aktuelle UI-Aufruf übernimmt keine Flow-Antwort als Chat-Antwort. Der Diagnoseflow setzt keine Datenbankrechte und hat keine Schreibknoten.

## 6. Architektur und API

`intelligence-engine.js` — lokales Ranking, Quellensnapshots, Quellmarker. `intelligence-designer.js` — UI und Einzelfreigaben (in der Haupt-HTML eingebettet). `intelligence_gateway.py` — Python-Standardbibliothek, keine weiteren Runtime-Abhängigkeiten. In FORGE_Server.py nur zwei additive Routen; durch Vererbung auch im Node-RED-Server verfügbar. Keine Migration, keine neue SQLite-Tabelle, keine Änderung der Geschäftsregeln, Formula Engine, Dashboard, Dateisync, Event Bus oder Tresorlogik. Bestätigte Vektoren nutzen den bereits validierten Mind-Metadatensatz und dessen Delta-Sync, SQLite-Backups und optionalen verschlüsselten lokalen Tresor. Das serverseitige SQLite einschließlich der Vektoren und Journalwerte bleibt Klartext. Aktivierter Dateitresor schützt Dokument-BLOBs lokal, nicht deren Indextexte (Workspace-Tresor erforderlich).

| Route | Funktion |
| --- | --- |
| `GET /api/ai/status` | Aktivierungsstatus und erlaubte Modelle; keine Modellverbindung |
| `POST /api/ai/run` | operation `chat` oder `embed`; authentifizierter Workspace-Client, X-Forge-Write: 1; JSON |
| `POST /api/nodered/trigger` | Vorhandener freigegebener Flow; explizite Nutzlast |

Chat-Beispiel:

```json
{"operation":"chat","model":"llama3.2","mode":"executive","question":"Welche Risiken bestehen?","sources":[{"label":"S1","ref":"record:r1","title":"Risiko","excerpt":"Freigegebener Quelltext"}]}
```

Antwort: `{ "model": "…", "answer": "… [S1]", "citations": ["S1"], "unknownCitations": [] }`. Embedding: `{"operation":"embed","model":"embeddinggemma","inputs":["Text"]}` → `{ "model":"…", "embeddings":[[0.2,0.8]] }` (nur beispielhafte Zahlen, nicht echte Modellwerte). Strict keys; keine Tools, URL, system prompt, Provider-Optionen oder Schreibbefehle aus dem Browser. `400` ungültig/nicht zugelassen, `401` Login nötig, `403` deaktiviert/Origin/Write-Header, `413` Größe/Typ, `502` Modell nicht erreichbar/ungültige Antwort. Server liest maximal 400.000 Byte Anfrage und 2.000.000 Byte Modellantwort. Modelldienst erhält keine FORGE- oder Node-RED-Zugangsdaten. Keine Redirects, Proxys oder externe Hostwahl. `http.client` mit 45 Sekunden Socket-Timeout; kein garantierter Gesamtdeadline. Aufgrund des seriellen FORGE-HTTP-Servers kann eine laufende Modellanfrage währenddessen andere Serveranfragen (Sync/Node-RED) verzögern; kurze Testanfragen verwenden. Kein Streaming, Hintergrundjob, serverseitiger Chat-Speicher oder Tools. Es handelt sich um eine prototypische Einplatz-Vertrauensdomäne, nicht ein Multi-Tenant-ACL-System.

### Grenzen

| Ressource | Limit |
| --- | ---: |
| Frage | 6.000 Zeichen |
| RAG-Quellen | 12 |
| Quellenauszug (Client) | 6.000 Zeichen je Quelle |
| Gesamter RAG-Auszug | 32.000 Zeichen |
| Embedding-Batch | 12 Texte, je 12.000 / insgesamt 48.000 Zeichen |
| Vektoren / Dimension | 250 / 2–1.536 (wie 2.5) |
| Antwort | 32.000 Zeichen, max. 1.800 angeforderte Ausgabetokens |
| Chat-Sitzung | 10 Antworten, nur RAM |

Der Mind-Index selbst hat weiterhin seine Begrenzungen (10.000 Datensätze und gekürzte Feldwerte). Bei großen Kontexten kann die Zeichen- oder Modellgrenze greifen. Die lexikalische Suche ist heuristisch und garantiert nicht alle relevanten Quellen. Quellenmarker sind syntaktisch geprüft, keine Beweisführung.

## 7. Tests und offene Sicherheitsprüfungen

`python3 run_tests.py` startet bisherige und neue Tests (Python, Node.js, Playwright/Chromium, cryptography für frühere Testbrücken). In der Produktionslaufzeit werden diese Bibliotheken nicht benötigt. `TESTERGEBNISSE_2.6.txt` enthält die tatsächlichen Ausgaben. Die neuen Modelltests verwenden echte HTTP-Aufrufe an simulierte Loopback-Anbieter; Chromium-UI verwendet simulierten Browserspeicher und Provider-Transport. Die Node-RED-Funktion wurde mit Node.js und einer HTTP-Testgegenstelle geprüft, nicht mit einer laufenden Node-RED-Installation. Die frühere Akzeptanztest-Sammlung für echte IndexedDB/WebCrypto ist weiterhin enthalten.

Manuelle Abnahme: lokal installierten, cloud-deaktivierten Ollama-Dienst starten, FORGE mit `--auth` und Modellfreigaben starten, ausschließlich synthetische Quellen verwenden. `Gateway prüfen`, Frage auswählen, Vorschau abbrechen (keine Modellanfrage), wiederholen und freigeben. Antwortmarker prüfen; Embeddings erstellen, vor Freigabe keine Vektoren, anschließend speichern und semantisch suchen. App sperren/neu öffnen und prüfen, dass nur bestätigte Vektoren erhalten bleiben. SQLite-Backup, synchronisiertes zweites Gerät, getrennten Dateitresor, echten Node-RED-Flow und Serverneustart testen. Bei ausgeschaltetem Modellserver muss ein Fehler angezeigt werden, ohne Daten zu ändern. `test_intelligence_real_ollama.py` ist ein zusätzlicher optionaler Smoke-Test mit synthetischen Eingaben.

**Nicht geprüft:** echte Ollama-Modellqualität und Laufzeit, tatsächliche lokale Offline-Konfiguration des Modellservers, echte Safari-/iOS-/PWA-/IndexedDB-Persistenz, reale Node-RED-Laufzeit, umfassendes unabhängiges Sicherheitsaudit. Keine vollständige Ende-zu-Ende-Verschlüsselung. Keine Garantie gegen Prompt-Injection; die KI hat konstruktiv keine Tools oder Schreibrechte. Operator muss externe Dienste separat absichern. Die ursprüngliche optionale SQL.js-/AI-Generator-Funktion und Node-RED-Flows bleiben unverändert; die neue Intelligence-Engine verwendet keine externe URL, macht aber keine globalen Offline-Garantien für alle alten Funktionen. Nur Testdaten bis zur realen Abnahme.

Aktueller separater Akzeptanzversuch in 2.6: `test_primary_real_browser.py` scheiterte bereits beim Aufruf von localhost (`net::ERR_BLOCKED_BY_ADMINISTRATOR`); keine echte IndexedDB-Transaktion geprüft. Der fehlgeschlagene Akzeptanzversuch ist separat im Testprotokoll dokumentiert.

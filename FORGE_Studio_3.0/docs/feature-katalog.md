# Feature-Katalog FORGE Studio 3.0

Der Katalog zeigt, was FORGE kann: fachlich für Nutzer und Produktverantwortliche, technisch für die
Entwicklung. Er ist eine geprüfte Übersicht, kein Handbuch. Bedienungsdetails stehen weiterhin in
`START_*.md`.

## Stand (30.11.2026)

| | |
|---|---|
| Schritt 1: Katalog, Ansicht und Capability Map | **erledigt** |
| Schritt 2: Nachweise durch Tests (inkl. Browser-Tests) | **erledigt** bis auf den unten genannten Prüfbestand |
| Features | 91 in 15 Bereichen (6 Ebenen), 223 Akzeptanzkriterien |
| Davon nachgewiesen (Katalog) | **70** – jedes Kriterium hat einen im letzten Lauf bestandenen Test |
| Prüfbestand | 21 – 6 teilweise nachgewiesen, 15 ohne Nachweis |
| Kriterien mit bestandenem Test | 186 von 223 |
| Erkannte Bestandteile | 79, alle zugeordnet (46 Endpunkte, 18 Seiten, 12 Befehle, 3 Ereignisse) |
| Tests | 194 Testfälle: 102 Integration (HTTP + SQLite), 38 JS-Unit, 39 Browser (Playwright + Chromium), 15 Werkzeug; 3 übersprungen (brauchen Python 3.11 + cryptography) |
| `check --reports reports` | 0 Fehler, 8 Warnungen (per Review geklärt, siehe unten) |
| Bereiche `katalogisiert` | Nexus, Dokumententresor, FORGE Agents, Node-RED-Integration, Feature-Katalog |

## Aufrufen

Im Ordner `FORGE_Studio_3.0`, nur Python-Standardbibliothek (3.9 oder neuer):

```sh
python3 tests/run.py                                                     # alle Tests, JUnit-Berichte nach reports/
PYTHONPATH=tools python3 -m feature_catalog check --reports reports      # Exit-Code 1 bei Fehlern
PYTHONPATH=tools python3 -m feature_catalog build --reports reports      # erzeugt catalog/dist/
PYTHONPATH=tools python3 -m feature_catalog check --json                 # Befunde maschinenlesbar, ohne Testlauf
```

Ohne `--reports` prüft das Werkzeug nur statisch und sagt das in der Ausgabe; Nachweise gelten dann
nicht als bestanden geprüft. Der Testlauf braucht Python 3.9+ und Node.js 20+ (Node bringt den
JUnit-Reporter mit). Für die Browser-Tests einmalig:

```sh
cd tests/browser && npm ci && npx playwright install chromium
```

Ohne Playwright überspringt `tests/run.py` die Browser-Tests mit Hinweis; ihre Nachweise gelten dann
als nicht gelaufen. Der Mac darf während des Laufs (etwa 3 Minuten) nicht in den Ruhezustand gehen. Die CI (`.github/workflows/feature-katalog.yml` im Repository) nutzt Python 3.12
mit `cryptography`, damit auch die Tests der verschlüsselten Server-Backups laufen.

`build` schreibt nach `catalog/dist/`, alles eigenständig, ohne Server und ohne externe Ressourcen.
Die Dateien werden erzeugt und nicht eingecheckt:

| Datei | Inhalt |
|---|---|
| `feature-katalog.html` | Katalog mit Suche, Filtern, Prüfbestand, Befunden und technischen Details |
| `capability-map.html` | Gesamtbild aller Fähigkeiten: eine Ebene je Zeile, darin Bereiche, Gruppen und je Feature eine Kachel mit Nachweisstatus und Bedienwegen. Hervorheben nach Bedienweg, Rolle oder Nachweisstatus; ein Klick öffnet das Feature im Katalog |
| `catalog.json` | Alle Daten beider Seiten, maschinenlesbar |

Die Ebenen der Capability Map stehen in `catalog.yaml` unter `layers`; jeder Bereich nennt seine
Ebene mit `layer`.

## Aufbau

```
catalog/
  catalog.yaml              Bereiche, Gruppen, owns, Bedienwege, Rollen, Ausnahmen
  features/<bereich>.yaml   Features je Bereich (Dateiname = Bereichs-ID)
  review.yaml               Prüfbestand (Features ohne tragfähigen Nachweis)
tools/feature_catalog/
  yamlish.py                YAML-Leser (nutzt PyYAML/ruamel, falls installiert)
  schema.py, model.py       strenges Schema, unbekannte Felder sind Fehler
  discovery.py              erkennt Bestandteile im Code (liest nur, führt nichts aus)
  analysis.py               Prüfregeln
  reports.py                JUnit-Leser (unittest, pytest, node --test, Surefire/Failsafe)
  testbody.py               statische Prüfung des Testkörpers (Python per ast, JS per Klammerzählung)
  view.py, view_template.html  Ansicht und JSON
  map_template.html         Capability Map
  tests/                    Tests des Werkzeugs (Nachweise für den Bereich katalog)
tests/
  run.py                    führt alle Suiten aus und schreibt reports/*.xml
  support/forge.py          startet den echten Server in einer Ordnerkopie; Stand-ins für Ollama/Node-RED
  support/junit.py          unittest-Runner mit JUnit-XML (nur Standardbibliothek)
  integration/              HTTP-+-SQLite-Tests je Bereich
  unit/                     node:test-Tests der JS-Module (Formeln, Workflows, Suche, Mind, Tresore, Service Worker)
  browser/                  Playwright-Tests der Weboberfläche gegen den echten Server (package.json, support.js)
```

**Bedienwege:** `web`, `api` (HTTP-API für FORGE-Clients), `nodered`, `cli`, `apple`, `entwicklung`.

**Rollen** werden aus dem Code abgeleitet, nicht abgeschrieben: Endpunkte nach `if not self.machine()`
gehören zur Rolle `automation` (Node-RED-Token), übrige zu `nutzer` (Browser-Anmeldung), Befehle zu
`betrieb`.

**Erkennung:**

| Bestandteil | Quelle |
|---|---|
| Endpunkte | Vergleiche auf Pfade in `do_GET`/`do_POST`/`delta_post` von `FORGE_Server.py`, `FORGE_NodeRED.py`, `FORGE_Hardened.py`; Routen in `agent_gateway.handle` mit Präfix `/api/agents/` |
| Seiten | `ui.page==='…'` in `FORGE_Studio_1.0.html` |
| Befehle | `add_parser` in `platform_hardening.py`, Optionen von `FORGE_Server.py` |
| Ereignisse | `kind` in `append_events` von `FORGE_Server.py` |
| Jobs | keine – FORGE hat keinen Zeitplaner |

Abweichend von der allgemeinen Anleitung gibt es keine eingecheckte, per Test aktuell gehaltene
Exportdatei: Der Server ist reine Standardbibliothek ohne Router-Objekt, das sich exportieren ließe.
Die Erkennung liest deshalb den Code statisch per `ast`.

**Präfixregel für `owns`:** `/api/sync` passt auf `/api/sync` und `/api/sync/…`, nicht auf
`/api/syncx`. `/` steht nur für die Startseite. Ereignisse trennen am Punkt, Befehle am Doppelpunkt.

## Regeln für Features

- Ein Feature ist eine nutzbare Fähigkeit, nicht ein Endpunkt und nicht ein Modul.
- Jedes Feature hat mindestens ein Kriterium `kind: effekt`. Jede Regel mit Code in Backticks
  (z. B. `` (`409`) ``) braucht ein Kriterium `kind: regel` mit diesem `code`.
- Ein Feature ist erst nachgewiesen, wenn jedes Kriterium einen Test hat, der die Fähigkeit auslöst,
  Effekt oder Regel zusichert und im letzten Lauf bestanden hat. Ein grüner Test allein genügt nicht.
- Die Prüfung legt nie selbst Features an. Sie meldet nur.
- Der Produktivcode bleibt unverändert. Neu sind nur Katalog, Werkzeug, Doku und später Tests.

## Prüfregeln

| Code | Stufe | Bedeutung |
|---|---|---|
| SCHEMA | Fehler | YAML ungültig oder Schema verletzt |
| UNOWNED | Fehler | Bestandteil gehört keinem oder mehreren Bereichen |
| UNASSIGNED | Fehler (katalogisiert) / Hinweis (offen) | Bestandteil ohne Feature oder Ausnahme |
| UNKNOWN_ENDPOINT / _UIROUTE / _COMMAND / _EVENT / _JOB | Fehler | Verweis auf Entferntes |
| UNKNOWN_COMPONENT | Fehler | Quelldatei fehlt |
| UNKNOWN_DEPENDENCY | Fehler | `dependsOn` ins Leere |
| UNKNOWN_TEST | Fehler | Testfunktion bzw. Testtitel nicht in der Datei |
| EVIDENCE_MISSING | Fehler | Feature ohne Nachweis |
| ACCEPTANCE_MISSING | Fehler | kein Kriterium der Art `effekt` |
| RULE_WITHOUT_ACCEPTANCE | Fehler | Code aus `rules` ohne Kriterium `regel` mit `code` |
| EVIDENCE_UNLINKED | Fehler | Nachweis ohne gültiges `covers` |
| ACCEPTANCE_UNCOVERED | Fehler | Kriterium ohne (bestandenen) Nachweis |
| EVIDENCE_NO_ASSERTION | Fehler | Testkörper samt Helfern ohne Zusicherung |
| RULE_CODE_NOT_ASSERTED | Fehler | Regel-Kriterium mit `code`, kein abdeckender Test sichert den Code zu |
| EVIDENCE_STATUS_ONLY | Warnung | Test für ein Effekt-Kriterium prüft nur Status oder Existenz |
| EVIDENCE_UNRELATED | Warnung | Testkörper nennt keinen Endpunkt, keine Komponente, keinen Befehl des Features |
| EVIDENCE_FAILED / EVIDENCE_SKIPPED / EVIDENCE_NOT_RUN | Fehler | fehlgeschlagen / übersprungen / in keinem Bericht |
| ENDPOINT_UNTESTED | Warnung | kein Test ruft den Endpunkt mit Methode auf (`.get("/…")`, `request("POST", "/…")`) |

`UNKNOWN_UIROUTE` und `UNKNOWN_COMMAND` ergänzen die Anleitung, weil FORGE viele Fähigkeiten nur über
Seiten und Befehle anbietet. Prüfbestand-Einträge werden genauso ausgewertet (Ansicht zeigt ihre
Testergebnisse), ihre Befunde zählen aber nicht als Fehler.

## Nachweise

- **Integration:** Jeder Test startet den unveränderten `FORGE_Hardened.py` (bzw. den genannten Starter)
  in einer temporären Kopie mit eigener SQLite-Datei und spricht über HTTP mit ihm. Ollama und Node-RED
  sind externe Dienste und werden durch Stand-ins auf 127.0.0.1 ersetzt; geprüft wird, was FORGE an sie
  sendet und daraus macht.
- **Unit (JS):** Die Module der Weboberfläche (`formula-engine.js`, `factory-engine.js`, `nexus-engine.js`,
  `mind-engine.js`, `sync-core.js`, `backup-crypto.js`, `document-vault.js`, `security-vault.js`,
  `primary-storage.js`, `sw.js`) laufen in Node mit echtem WebCrypto. Ersetzt sind nur Browser-Speicher
  (IndexedDB, Cache Storage) durch transaktionale Doubles.
- **Browser (E2E):** Chromium bedient die echte Oberfläche gegen `FORGE_Hardened.py` mit Anmeldung,
  echter IndexedDB und echtem WebCrypto. Die Wirkung wird nach dem Neuladen, über Downloads oder die
  Server-API geprüft. Einrichtung der Ausgangsdaten über die API; Navigation zu einer Seite teils
  über die app-eigene Funktion `navigate()`, die geprüfte Aktion selbst immer per Klick und Formular.
- **Werkzeug:** Synthetische Mini-Kataloge und der echte Katalog.

Jeder Nachweis nennt mit `covers` die Kriterien, die er prüft. Die Zuordnung ist im Testnamen lesbar;
für die Durchsicht nach N7 liefert die Ansicht je Feature Test, Datei und Ergebnis.

**Per Review geklärte Warnungen** (`EVIDENCE_UNRELATED`, 8×):

- `sicherheit.anmeldung` (4): Die Anmeldung schützt jeden Endpunkt, das Feature führt keinen eigenen.
  Die Tests lösen den Schutz über `/api/workspace` aus und sichern 401, 403 und 400 zu.
- `anwendungen.json-backup` (1): Der Import-Knopf liegt in der Kopfleiste jeder Seite, nicht nur unter `settings`.
- `synchronisation.primaerspeicher` (1): Geprüft wird die Statusanzeige der Kopfleiste.
- `katalog.capability-map` (2): Die Tests prüfen die erzeugte `capability-map.html` bzw. die Ebenen-Regel
  im Schema; die Heuristik kennt nur die Quelldateien.

**Korrekturen an Kriterien aus Schritt 1** (beim Testen als ungenau erkannt):
`betrieb.system-health` lehnt ohne Anmeldung mit `401` ab (nicht `403`). `automatisierung.formelfeld`
prüft die Berechnung für einen Datensatz. `anwendungen.offline-html` bettet nur die SQLite-Engine ein,
keine Daten. `nexus.onboarding` leitet den Status nur für Betriebsart, Speicher und Tresore ab.
`nexus.startseite`: Im Servermodus läuft der Sync-Abgleich weiter; garantiert ist, dass keine KI-,
Agenten- oder Node-RED-Aufrufe entstehen. `ansichten.widget-formular-text`: Leadership-Register sind
wählbar, das Widget führt dann ins Fachmodul.

## Prüfbestand (21)

| Grund | Features |
|---|---|
| Teilweise nachgewiesen | SQLite-Austausch (Export im SQLCipher-Modus), semantische Suche (Ablehnung veralteter Vektoren beim Import), KI-Chat („Abbrechen sendet nichts“), Embeddings (Speichern in Mind), Konflikte lösen (Auswahl im Dialog), Server-Backups per CLI (laufen nur mit Python 3.11 + cryptography, also in der CI) |
| Braucht Netz zum CDN | SQLite im Einzelplatzmodus, Offline-HTML (beide laden `sql.js` von jsDelivr) |
| Noch kein Browser-Test | Graph der Datensatzbeziehungen, Application Factory (Blueprint, Module, HTML-App), Project Leadership OS (2), KI-Assistenten |
| Noch kein Test | Tresor-Rohdaten retten (`recover_vault.py`) |
| Umgebung | SQLCipher (Treiber fehlt) |
| Apple-App | alle vier Features: Swift-Tests nicht an JUnit angebunden, kein signierter Build |

Ein Feature wechselt in den Katalog, sobald jedes Kriterium einen bestandenen Nachweis hat: Block aus
`review.yaml` nach `features/<bereich>.yaml` verschieben und `area`, `state`, `reason` entfernen.

## Pflege

- Neue Fähigkeit → Feature mit Kriterien und Nachweis.
- Neuer Endpunkt, neue Seite, neuer Befehl → einem Feature zuordnen oder als begründete Ausnahme in
  `catalog.yaml` unter `exclusions` führen.
- Test umbenannt → Nachweis anpassen (`UNKNOWN_TEST`).
- Fähigkeit entfernt → Feature löschen; die ID nie wiederverwenden.
- Ohne tragfähigen Test → in `review.yaml` mit `state` und `reason`.
- Alle Features eines Bereichs nachgewiesen → `status: katalogisiert`.
- YAML: Werte mit `: ` in Anführungszeichen, mehrzeilig mit `|`. Der eingebaute Leser lehnt nicht
  unterstützte YAML-Syntax mit Zeilennummer ab, statt zu raten.

## Abnahme

- [x] `check --reports` ohne Fehler, Warnungen begründet.
- [x] Jeder Bestandteil zugeordnet; keine Ausnahmen nötig.
- [x] Jedes Feature hat Akzeptanzkriterien (mindestens ein Effekt, jede Regel mit Fehlercode).
- [x] Jedes Kriterium im Katalog hat einen Test, der die Fähigkeit auslöst, Effekt bzw. Regel zusichert und im letzten Lauf bestanden hat.
- [x] Prüfbestand: jeder Eintrag mit Grund.
- [x] Ansicht und Capability Map mit Suche, Filtern, Navigation, aufklappbarer Technik; CI-Artefakt eingerichtet.
- [x] Bereich `katalog` beschreibt das Werkzeug.
- [x] Produktivcode unverändert (neu: `catalog/`, `tools/`, `tests/`, `docs/`, `.gitignore`, CI-Workflow).
- [ ] 5 von 15 Bereichen `katalogisiert`; der Rest hat noch Einträge im Prüfbestand.
- [ ] CI-Lauf auf GitHub noch nicht ausgeführt (Repository ohne Commit und ohne Remote).
- [ ] Mutationstests (N9) nicht durchgeführt.

## Nächste Schritte

1. Browser-Tests für Datensatz-Graph, Application Factory, Leadership OS und KI-Prüfansicht.
2. Swift-Tests der Apple-App mit JUnit-Ausgabe (`xcodebuild test -resultBundlePath`, dann Konvertierung).
3. Test für `recover_vault.py` mit einem im Browser erzeugten Tresor-Rohexport.
4. Nach dem ersten grünen CI-Lauf `betrieb.serverbackup-cli` in den Katalog übernehmen.

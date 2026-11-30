# FORGE Studio 0.9 – Dashboard & Interface Designer

## Start und Upgrade

- Einzelplatz: `FORGE_Studio_0.9.html` im Browser öffnen. Daten werden zunächst im JSON-Browserspeicher gehalten; optionaler SQLite-WebAssembly-Modus wie bisher.
- Server: ZIP entpacken, im Ordner `python3 FORGE_Server.py` starten. Für den normalen Betrieb genügen Python 3 und die mitgelieferten Dateien. Für LAN-HTTPS die Anleitung unten beachten.
- Upgrade von 0.8: Alle Geräte synchronisieren, unabhängige JSON- und SQLite-Backups exportieren, den alten Server beenden. 0.9 separat entpacken, ein konsistentes Backup importieren bzw. die SQLite-Sicherung als FORGE.sqlite in den neuen Serverordner kopieren (bei ausgeschaltetem Server). Alle Geräte auf 0.9 aktualisieren, alte Tabs schließen. Ältere Clients sind für neue Dashboard-Metadaten nicht freigegeben. Lokale Browserdaten können bei neuer Datei/Adresse getrennt sein: nicht ohne Backup löschen.

## Eigene Seiten erstellen

1. In der Navigation unter **Eigene Seiten** den Dashboard-Designer öffnen. Eine neue Seite oder ein Beispiel-Dashboard erstellen (Beispiel nutzt die erste eigene Tabelle).
2. **Seite bearbeiten** aktiviert den Layout-Modus. **Seiteneinstellungen** ändern Name, Beschreibung, Navigation und optionalen Feldfilter. Seiten können in der Navigation ein-/ausgeblendet und nach oben/unten verschoben werden.
3. **Widget hinzufügen**: Titel, Widget-Typ, Breite (3/4/6/8/12 von 12 Spalten), Datenquelle und je nach Typ weitere Einstellungen auswählen.
4. Widgets über die Kopfzeile ziehen oder die Pfeile nutzen. Auf Touchgeräten sind die Pfeile der alternative Weg. Der Layout-Editor ordnet ein responsives Raster, kein pixelgenaues freies Layout.
5. **Fertig** beendet den Layout-Modus. Änderungen an Seiten und Widgets werden sofort über das Repository gespeichert. Das Löschen eines Widgets oder einer Seite löscht keine Quelldaten.

## Widget-Typen und Filter

- Kennzahlen: COUNT zählt Datensätze, SUM/AVG/MIN/MAX werten numerische Felder einschließlich numerischer Formelfelder aus. Leere oder fehlerhafte Werte werden übersprungen und angezeigt.
- Balken, Linien, Kreis: Gruppierungsfeld plus Aggregation auswählen. Datumsgruppen werden in Linien chronologisch dargestellt; andere Gruppen alphabetisch/numerisch. Keine automatische Zeitinterpolation. Balken/Linien zeigen maximal 30 Gruppen, Kreis maximal 12, mit Hinweis auf ausgelassene Gruppen. Kreis nur bei nichtnegativen Werten und positiver Summe; Prozentwerte beziehen sich auf dargestellte Gruppen. Exakte Werte über Diagrammwerte anzeigen.
- Eingebettete Ansichten: Standardansicht oder gespeicherte Ansicht aus Version 0.7 einbinden. Die sechs Darstellungen bleiben verfügbar. Datensatzdetails öffnen bzw. generische Datensätze bearbeiten. Eingebettete Kanban-Boards sind nicht verschiebbar; zum Verschieben den bestehenden Ansichtendesigner verwenden.
- Eingabeformular: direkt im Widget öffnen, Werte eingeben, Pflichtfelder beachten, speichern. Formelfelder zeigen Vorschau; Daten gehen in die gemeinsame Tabelle. Geschützte Leadership-Register werden nur über ihre Fachoberfläche bearbeitet.
- Text: Überschriften, Hinweise und Beschreibungen als Klartext.
- Globale Suche: filtert alle Datenwidgets der Seite nach angezeigten Feldwerten. Der zusätzliche exakte Feldfilter wirkt nur auf Widgets derselben Quelltabelle. Kein relationaler Filter-Durchgriff. Formulare und Texte bleiben ungefiltert. Standardfilter können im Layout-Modus gespeichert werden. Bestehende gespeicherte Ansichtsfilter werden zusätzlich angewandt.
- Gelöschte Quellen oder Ansichten führen zu einem Hinweis, nicht zum Löschen der Seite. Widget neu konfigurieren.

## Architektur und Prüfstatus

`dashboards` ist eine neue Workspace-Metadatenliste. Seiten/Widgets besitzen stabile IDs, referenzieren Tabellen/Felder/Ansichten und halten keine kopierten Berechnungsergebnisse. SQLite speichert die Definitionen in `forge_meta` (unverändertes SQL-Schema); JSON-Backups und Three-Way-Merge umfassen die Metadaten. Formeln werden weiterhin bei Bedarf berechnet. Server prüft Metadatenstruktur und Limits (100 Seiten, 60 Widgets pro Seite).

Die neun Testsuiten wurden in der Entwicklungsumgebung ausgeführt. Siehe TESTERGEBNISSE_0.9.md. Safari auf echten Apple-Geräten, echte PWA-Offline-Neustarts, WebAssembly-Erstaktivierung und vollständige Sicherheitsprüfung sind weiterhin offen. Lokale Offline-Kopien im Netzwerkbetrieb sind JSON-basiert. Keine öffentliche Portweiterleitung; dieses Paket ist ein Prototyp für private Nutzung.

---

# Bisherige Dokumentation (0.8 und frühere Versionen)

Die folgenden Abschnitte dienen als Referenz für weiterhin vorhandene Funktionen. Bei Versionsnummern und Upgrade-Hinweisen gelten die aktuellen Angaben oben.

# FORGE Studio 0.8 – Formula & Calculation Engine

Version 0.8 baut auf 0.7 auf. Bestehende Anwendungen, Project Leadership OS, Beziehungsdesigner, sechs Ansichten, SQLite-Server und Local-First-Abgleich bleiben erhalten. Neu sind berechnete Datenfelder mit einem eigenen, begrenzten Ausdrucksinterpreter. Es werden keine dynamischen JavaScript-Ausdrücke ausgeführt.

## Schnellstart

- Einzelplatz: `FORGE_Studio_0.8.html` im Browser öffnen. Der JSON-Browserspeicher ist sofort nutzbar. SQLite-WebAssembly ist weiterhin optional und muss beim ersten Mal geladen werden, falls nicht bereits eingebettet. Für Gerätesynchronisation das ZIP-Paket verwenden.
- Mac-Server: ZIP vollständig entpacken, im Ordner `python3 FORGE_Server.py` ausführen. `formula_validation.py` muss neben dem Server liegen. Keine zusätzlichen Python-Pakete für den normalen Betrieb nötig. LAN-HTTPS, iOS und PWA: siehe unten.
- Upgrade: Zunächst alle 0.7-Geräte synchronisieren, unabhängige JSON- und SQLite-Backups erstellen, alten Server stoppen. Version 0.8 in einem neuen Ordner verwenden. Nur ein konsistentes Backup übernehmen (oder JSON importieren). Alle Clients auf 0.8 aktualisieren und alte Tabs schließen, bevor das erste Formelfeld angelegt wird. Keine Browserdaten ohne Backup löschen. Alte Clients können den neuen Feldtyp nicht laden.

## Formeleditor

1. Eine eigene Anwendung und eine Tabelle öffnen (nicht die geschützten Leadership-Register).
2. Im Datenbankdesigner oder unter Datensätze auf **ƒx Formel** klicken.
3. Namen und Ergebnistyp (Zahl, Währung EUR, Text, Datum, Ja/Nein) wählen.
4. Über die Auswahl **Feld** eine stabile Feld-ID einfügen, Operatoren oder Funktionen wählen. Der Ausdruck ist frei editierbar. Die Vorschau zeigt zusätzlich eine lesbare Darstellung der direkten Feldreferenzen.
5. Unter **Relationale Lookups & Aggregationen** Tabellen und Felder per Namen wählen. Die Schaltflächen erzeugen die richtigen ID-Ausdrücke. Für ein Aggregat kann ein Referenzfeld gewählt werden, das auf die aktuelle Tabelle zurückverweist.
6. Einen vorhandenen Datensatz für die Live-Vorschau auswählen. Syntax und Abhängigkeiten werden auch ohne Datensatz geprüft.
7. Speichern. Ergebnisse erscheinen in Tabellen, Such- und Sortierfunktionen, CSV-Export, Formularen und konfigurierbaren Ansichten. Bei Formularänderungen zeigt das Ergebnisfeld einen temporären Entwurf; die übrigen Ansichten aktualisieren sich nach Speichern oder erfolgreichem Sync. Für Kalender und Timeline können Formelfelder mit Ergebnistyp Datum verwendet werden. Ein Formelfeld ist nicht direkt editierbar oder als verschiebbare Kanban-Gruppierung verwendbar.

## Formelsprache

Die tatsächlichen Ausdrücke verwenden `[Feld-ID]`, nicht `[Feldname]`. Beispiele mit sprechenden IDs sind schematisch; die Feldauswahl im Editor setzt die tatsächlich vorhandenen IDs ein. Dezimalpunkt, Kommas zwischen Argumenten, Text in doppelten Anführungszeichen. Funktionsnamen unabhängig von Groß-/Kleinschreibung.

| Funktion | Beispiel / Bedeutung |
|---|---|
| Rechenoperatoren | `+ - * / % ^` (Rest, Potenz), Klammern |
| Vergleiche | `= == != <> < > <= >=` |
| IF | `IF([budget] = 0, 0, [kosten] / [budget])` – nur gewählter Zweig wird berechnet |
| ABS, ROUND, FLOOR, CEIL, SQRT, POW | `ROUND(10 / 3, 2)` ergibt 3,33 |
| AND, OR, NOT | `AND([betrag] > 0, NOT([bezahlt]))` |
| COALESCE | `COALESCE([betrag], 0)` ersetzt NULL |
| TODAY, DATE | `TODAY()`, `DATE(2026, 12, 31)` |
| DAYS | `DAYS([ende], [start])` – Kalendertage Ende minus Start |
| ADD_DAYS | `ADD_DAYS([termin], 30)` |
| YEAR, MONTH, DAY | `MONTH([termin])` |
| LOOKUP | `LOOKUP([projektRef], "budgetID")` – Wert eines verknüpften Datensatzes |
| COUNT | `COUNT("aufgabenTabelle")` oder `COUNT("aufgabenTabelle", "projektRefID")` |
| SUM, AVG, MIN, MAX | `SUM("buchungenTabelle", "betragID", "projektRefID")` – letztes Argument optional |

`TRUE`, `FALSE`, `NULL` sind Konstanten. Aggregationen ohne Filter verwenden alle Zeilen der Zieltabelle; mit Filter nur Zeilen, deren Referenz auf die ID des aktuellen Datensatzes zeigt. COUNT zählt Zeilen, nicht nichtleere Werte. SUM ignoriert NULL und liefert bei leerer Menge 0; AVG/MIN/MAX ignorieren NULL und liefern bei leerer Menge NULL. Numerische Aggregate erwarten Zahlen. Text, Zahlen und Wahrheitswerte werden nicht stillschweigend vermischt (historische Zahlenstrings in Zahlenfeldern werden beim Lesen konvertiert). TODAY verwendet das lokale Kalenderdatum des Geräts bei der Berechnung. Datumsdifferenzen rechnen in Kalendertagen, nicht Stunden. Neuberechnung bei Datenstandswechsel sowie nächster Darstellung nach Datumswechsel; kein Hintergrund-Zeitplaner. Währung ist ein Ausgabeformat für JavaScript-Gleitkommazahlen, keine geprüfte Dezimalbuchhaltung.

## Datenhaltung und Sicherheit

- Formeln liegen als `type: "formula"`, `expression` und `resultType` in der Felddefinition (`forge_fields.definition`). Berechnete Zellen werden nie in `forge_values` abgelegt. JSON/SQLite-Backups und Sync enthalten die Formeln und Quelldaten; CSV enthält angezeigte Werte. Das SQL-Schema bleibt unverändert.
- Die JavaScript-Engine parst eine definierte Grammatik; der Python-Server prüft Grammatik, Referenzen und Abhängigkeiten ebenfalls, wertet aber keine Formeln aus. Zyklische Abhängigkeiten (auch über LOOKUP oder Aggregation) werden konservativ abgelehnt, selbst wenn ein IF-Zweig sie zur Laufzeit nicht ausführen würde. Schemaänderungen, die Referenzen ungültig machen, werden abgelehnt; zuerst die betroffenen Formeln anpassen oder löschen.
- Formeln sind auf 4000 Zeichen, 500 Tokens, 45 Verschachtelungsebenen, 100 Abhängigkeitsebenen und 100.000 Auswertungsschritte pro Zelle begrenzt. Keine freie JavaScript-Ausführung, keine Netzwerkaufrufe durch Formeln. Ungültige Syntax und fehlende Abhängigkeiten verhindern das Speichern; Laufzeitfehler in einzelnen Datensätzen werden als `#DIV/0!`, `#VALUE!`, `#REF!`, `#LIMIT!` usw. angezeigt. Die Live-Vorschau liefert Details. Ein Fehlerwert verändert nicht die Quelldaten.
- Project Leadership OS bleibt unverändert und geschützt. Keine generischen Formelfelder in dessen 20 Fachregistern. Kein Excel-Import, keine freie SQL-Ausführung, keine komplexen Mehrkriterien-Aggregate. Kein serverseitiges Ausführen oder Indizieren berechneter Felder. Für sehr große Datenbestände sind spätere Optimierungen notwendig.

## Tests

`node test_formula.js`, `python test_formula_ui.py`, `python test_views.py`, `python test_graph.py`, `python test_leadership.py`, `node test_merge.js`, `python test_client.py`, `python test_server.py`. Browser-Tests benötigen Playwright und Chromium; die bisherigen Testskripte verwenden `/usr/bin/chromium`, auf macOS ggf. den Pfad anpassen. Node.js nur für Entwicklungstests. Die Dateien `formula-engine.js`, `formula-designer.js`, `formula-designer.css` sind lesbare Quellcodeauszüge, bereits in der HTML-Datei enthalten. `formula_validation.py` ist die separate serverseitige Validierung und wird zur Laufzeit benötigt. Siehe TESTERGEBNISSE_0.8.md für Einschränkungen.

---

# Frühere Funktionen: Universal View Designer (0.7)

Diese Version übernimmt FORGE 0.6 mit dem integrierten Project Leadership OS und dem visuellen Beziehungsdesigner und ergänzt sechs konfigurierbare Datensatzansichten. Die zentrale Datenbank bleibt SQLite; die Arbeitskopie und der letzte gemeinsame Datenstand werden als JSON im LocalStorage des jeweiligen Browsers gespeichert. Das ist keine vollständige SQLite-Replikation auf den Endgeräten. Keine externe Bibliothek ist für den gemeinsamen Betrieb erforderlich.

## Neu in 0.7: Universal View Designer

1. In der Hauptnavigation **Ansichtendesigner** wählen, oder in einer generischen Tabelle auf **Ansichten** klicken.
2. Unter **Datenquelle** eine Tabelle wählen. Anschließend zwischen Tabelle, Kanban, Kalender, Galerie, Timeline und Graph wechseln.
3. **Konfigurieren** öffnet die Auswahl von Titel, Gruppierungsfeld, Datum/Start, optionalem Ende, Referenzfeld, Sortierung und sichtbaren Feldern. Die Suche wirkt auf alle sechs Ansichten. Sehr große Langtextfelder (über 10.000 Zeichen) werden bei der Suche übersprungen.
4. **Ansicht speichern** speichert die Definition mit Namen im gemeinsamen Workspace. Eine gespeicherte Ansicht auswählen, ändern und erneut speichern, um sie zu aktualisieren. Für eine zusätzliche Ansicht zuerst im Dropdown „Neue / temporäre Ansicht“ wählen. Löschen entfernt nur die Definition, keine Datensätze. Konfiguration und Filter werden gespeichert; aktueller Kalendermonat, Seitenzahl und nicht gespeicherte Entwürfe sind sitzungsbezogen.
5. Auf einen Datensatztitel klicken, um denselben Datensatz im bestehenden Formular zu bearbeiten. Es werden keine Kopien angelegt. Kanban: nach Auswahl, Ja/Nein, Text oder Referenz gruppieren; Karten per Drag-and-drop verschieben oder auf Touch-Geräten über „Verschieben“. Das Gruppierungsfeld wird tatsächlich aktualisiert. Pflichtfelder dürfen nicht geleert werden. Bei Kalender und Timeline erfolgt die Terminbearbeitung über das Formular.
6. Kalender zeigt einen Monat. Timeline zeigt drei Monate mit optionalem Enddatum; ohne Enddatum werden Einzeltermine dargestellt. Fehlende oder ungültige Datumswerte werden gezählt, aber nicht auf der Zeitachse platziert. Kein Gantt-Abhängigkeitsplaner.
7. Graph zeigt die direkten, tatsächlich gespeicherten Datensatzreferenzen (eingehend und ausgehend), nicht bloß die Tabellenstruktur. Pro Seite 30 Ausgangsdatensätze, maximal 80 Knoten und 160 Kanten. Ein Referenzfeld kann den Graph eingrenzen. Für die Tabellenstruktur weiterhin den Beziehungsdesigner verwenden.
8. Project Leadership OS bleibt im generischen Ansichtendesigner lesend. Datensatzdetails sind einsehbar; Änderungen erfolgen in der Fachoberfläche. Speichern einer Ansicht für ein bisher leeres Leadership-Modul initialisiert dessen kanonisches leeres Datenmodell. Spezielle Berichte und Geschäftslogik bleiben unverändert.

**Datenhaltung:** `views` ist eine zusätzliche Workspace-Metadatenliste mit stabilen IDs und Referenzen auf Tabellen- und Feld-IDs. SQLite speichert diese Definitionen in `forge_meta` zusammen mit den übrigen Workspace-Metadaten; das SQL-Schema bleibt unverändert. JSON- und SQLite-Backups enthalten die Ansichten. Die Sync Engine führt unabhängige Änderungen zusammen und meldet Konflikte am gleichen Konfigurationsfeld. Wird die Datenquelle gelöscht, wird die Ansicht bei der Clientvalidierung entfernt; gelöschte Feldreferenzen werden auf verfügbare Felder zurückgesetzt oder entfernt. Sicherungen aus 0.6 ohne `views` werden als leere Ansichtenliste geladen.

**Prüfung:** `test_views.py` testet alle sechs Ansichten, Bearbeitung, Suche, Kanban-Drag-and-drop und Dialog, Speicherung, SQLite-Rundlauf, Merge, Migration und geschützte Leadership-Ansichten mit Chromium und simuliertem LocalStorage. Die bisherigen `test_graph.py`, `test_leadership.py`, `test_merge.js`, `test_client.py` und `test_server.py` liefen ebenfalls erfolgreich. `view-designer.js` und `view-designer.css` sind lesbare Auszüge; zur Laufzeit sind beide direkt in der HTML-Datei eingebettet. Die Tests benötigen Python, Playwright/Chromium bzw. Node.js, nicht jedoch die produktive Anwendung.

**Grenzen:** Keine echten Safari-/iOS-Praxistests, keine vollständige Sicherheitsprüfung, keine neue lokale SQLite-Replikation. Die Serverversion nutzt weiterhin SQLite und lokale JSON-Kopien; die Einzeldatei verwendet zunächst LocalStorage, optional die bereits vorhandene SQLite-WebAssembly-Aktivierung. Die WASM-Aktivierung wurde hier nicht erneut getestet. Das Paket ist für den privaten Einsatz im lokalen Netz ausgelegt, nicht für öffentliches Hosting. Regelmäßige Backups sind erforderlich.

## Neu in 0.6: Visueller Beziehungsdesigner

- In der Hauptnavigation **Beziehungsdesigner** öffnen. Über den Anwendungsfilter zwischen allen Anwendungen, einzelnen Apps und Project Leadership OS wechseln. Das Diagramm basiert auf den tatsächlich vorhandenen Felddefinitionen; für ein noch nicht initialisiertes Leadership-Modul wird dessen leere Schema-Vorschau gezeigt.
- Karten am Kopf verschieben, mit der Scrollfläche navigieren, Zoom verändern oder **Einpassen** auswählen. Mit **Layout zurücksetzen** beginnt eine neue Anordnung. Die Kartenpositionen sind nur für die aktuelle Sitzung gültig und werden beim Wechsel des Anwendungsfilters zurückgesetzt. Sie werden nicht synchronisiert.
- Eine Karte auswählen, um sämtliche Felder, ausgehende Referenzen und eingehende Beziehungen im Inspector zu sehen. Das Beziehungsregister listet jedes Referenzfeld separat; parallele Kanten im Diagramm sind je Tabellenpaar und Richtung gebündelt. Die Suche hebt passende Tabellen bzw. Felder hervor.
- **Beziehung erstellen**: Quelltabelle, Feldname und Zieltabelle wählen. Dies erstellt ein optionales Referenzfeld im normalen FORGE-Repository. Die gespeicherten Datensätze bleiben unverändert; konkrete Verknüpfungen können anschließend im Datensatzformular gewählt werden. Ein Feld referenziert höchstens einen Zieldatensatz, mehrere Quelldatensätze dürfen dieselbe Referenz verwenden. Keine direkte n:m-Relation; eine Zwischentabelle ist möglich.
- Zum Bearbeiten oder Entfernen eines generischen Referenzfelds über den Inspector das Datenmodell öffnen. Fachregister des Project Leadership OS sind ausschließlich im Fachmodul bearbeitbar; auch die Beziehungserstellung bietet sie nicht als Quell- oder Zieltabellen an. So bleiben die bestehenden Fachregeln erhalten.
- Es wurde keine Datenbankmigration erzwungen. SQLite-Schema, Workspace-Format und lokale Synchronisationsspeicherschlüssel bleiben unverändert. Sicherungen aus 0.5 bleiben verwendbar.
- Prüfungen: Chromium mit simuliertem Browserspeicher (20 Leadership-Register, Inspector, Suche, Drag, Zoom, Beziehungserstellung, mobile Darstellung), realer SQLite-Rundlauf und Integritätsprüfung, bestehende Leadership-, Merge-, Client- und Server-Regressionstests. Kein Test auf echten Apple-Geräten; keine vollständige Sicherheitsprüfung. Die Offline-Arbeitskopie bleibt JSON-basiert.

## Wichtig vor dem Upgrade

1. In FORGE 0.7 alle Geräte synchronisieren und JSON- sowie SQLite-Backups erstellen. Nicht synchronisierte Arbeitskopien zusätzlich als JSON sichern. Alten Server stoppen, alte Version behalten.
2. 0.8 in einen **neuen Ordner** entpacken. Entweder das konsistente SQLite-Backup als `FORGE.sqlite` in diesen Ordner kopieren, bevor der Server erstmals gestartet wird, oder das FORGE-JSON-Backup nach Start importieren. Nicht beide Verfahren verwenden. Nie eine laufende SQLite-Datei kopieren.
3. Bei gleicher Adresse und gleichem Port bleibt der bisherige lokale Offline-Speicherschlüssel erhalten. Nur verwenden, wenn das Serverbackup zum zuletzt synchronisierten Datenstand passt; Konflikte bewusst prüfen. Alle Clients auf 0.8 aktualisieren und alte Tabs schließen. Ältere Clients nicht weiterverwenden: Sie kennen den neuen Feldtyp formula nicht. Öffne keine alten Versionen mit neuen Daten. Service Worker und Offline-Shell nach Update online neu laden; Browserdaten nicht ohne Sicherung löschen.
4. Optional den bisherigen TLS-Ordner ausschließlich lokal auf dem Mac übernehmen, wenn der eigenen CA weiterhin vertraut wird. Keine privaten Schlüssel übertragen.

## Project Leadership OS integrieren und bestehende Projektdaten übernehmen

- In FORGE auf der Übersicht oder in der Navigation **Project Leadership OS** öffnen. Die originale spezialisierte Oberfläche bleibt erhalten. Über **Zurück zu FORGE** gelangst du zum App-Baukasten.
- Aus dem ursprünglichen `principal-project-os(1).html` über Backup bzw. Einstellungen > JSON exportieren eine Projekt-OS-JSON-Datei erstellen. Die HTML-Datei selbst enthält keine persönlichen Browserdaten. Nichts wird automatisch aus dem alten Browserprofil übernommen.
- Im integrierten Fachmodul Einstellungen > JSON importieren auswählen und das alte **Project-OS-Backup** einlesen. Bestätigen. Der Import ersetzt nur die Leadership-Daten, nicht andere FORGE-Anwendungen. Mit einem kleinen Testprojekt beginnen und den Stand auf einem zweiten Gerät prüfen. Bei mehreren Geräten das Fachmodul zuerst auf einem Gerät initialisieren und synchronisieren, bevor weitere Geräte offline arbeiten.
- FORGE-Backup im äußeren Kopfbereich sichert dagegen den gesamten Workspace einschließlich Fachmodul. Das Modul-Backup bleibt kompatibel mit Schema 4 des ursprünglichen Project OS. Der vorherige Modulstand ist innerhalb einer Sitzung verfügbar; langfristige Wiederherstellung über unabhängige FORGE-Backups.
- Datenarchitektur: 20 reservierte Tabellen im normalen FORGE-SQL-Schema, stabile IDs mit `pl:`-Präfix, Verweise als relationale FORGE-Felder. App-Einstellungen und Widget-Auswahl liegen in der Anwendungsdefinition. Das Modul verwendet den gemeinsamen Repository-/Storage-Adapter und die vorhandene Sync Engine. Kein zweiter produktiver Datenbestand. Änderungen im Modul laufen durch die ursprüngliche Fachvalidierung und einen zusätzlichen kanonischen Codec. Das Modul ist bewusst nicht im generischen Designer bearbeitbar, damit Fachlogik, Baselines, Snapshots und Referenzregeln intakt bleiben. Die serverseitige Prüfung bleibt generisch; die Fachvalidierung geschieht in den 0.8-Clients.
- Die ursprüngliche Oberfläche läuft als eingebettetes gleichursprüngliches Modul (iframe/srcdoc). Es ist kein Sicherheits-Sandbox für fremden Code; nur der mitgelieferte geprüfte Integrationscode ist vorgesehen. Keine fremden HTML-Dateien ungeprüft einbetten. Der originale optionale Node-RED-Zugriff bleibt erhalten, muss separat konfiguriert und freigegeben werden; kein automatischer Aufruf. Slide Studio, AI-Handover und Reporting bleiben im Quellcode erhalten; deren vollständiger End-to-End-Test steht aus. Große PowerPoint-Vorlagen können die LocalStorage-Grenze erreichen (insbesondere im Sync-Modus mit Basis + Arbeitskopie). Bei Speicherfehlern wird eine Modulspeicherung nicht bestätigt. Originaldateien und Backups unabhängig aufbewahren.

## 1. Lokal auf dem Mac starten

ZIP in einen eigenen Ordner entpacken, z. B. `Dokumente/FORGE-06`. Die Dateien zusammenlassen. Im Terminal `cd ` eingeben (mit Leerzeichen), den Ordner hineinziehen und Return drücken.

```sh
python3 --version
python3 FORGE_Server.py
```

Python 3 (empfohlen 3.10 oder neuer) muss vorhanden sein; ansonsten über python.org installieren. Der Server öffnet `http://127.0.0.1:8765/?mode=sqlite`. Mit Ctrl+C stoppen. `FORGE.sqlite` entsteht im Programmordner. Der reine lokale HTTP-Modus ist nur über Loopback erreichbar und braucht keine Anmeldung.

## 2. Daten aus älteren Versionen übernehmen

Vorher in 0.2 ein JSON-Backup exportieren. In 0.8 im Browser auf Import klicken und Backup auswählen, prüfen und bestätigen. Auch kompatible FORGE-SQLite-Dateien können über Daten & Einstellungen importiert werden. Ein Import ersetzt den gesamten Workspace. Eine bestehende SQLite-Datei kann alternativ bei beendetem Server kopiert werden (nur konsistentes Backup, nicht eine laufende Datenbank kopieren). Alte Version und Backups aufbewahren.

## 3. iPhone und iPad im privaten WLAN anbinden

Mac, iPhone, iPad müssen im selben vertrauenswürdigen WLAN sein. Der Mac muss wach und der Server aktiv sein. Keine Portweiterleitung am Router einrichten, nicht ins öffentliche Internet stellen.

1. Lokalen Server mit Ctrl+C beenden.
2. Mac-IP in Systemeinstellungen > Netzwerk > WLAN > Details > TCP/IP nachsehen. Beispiel (ersetzen): `192.168.178.25`.
3. Im Terminal starten:

```sh
python3 FORGE_Server.py --lan 192.168.178.25
```

Das Programm benötigt für den HTTPS-Modus `openssl` (mit `openssl version` prüfen). Es generiert eine persönliche lokale Zertifizierungsstelle, ein Serverzertifikat und ein zufälliges Passwort. Es gibt keine unverschlüsselte WLAN-Option. Es bindet ausschließlich an die angegebene private IPv4-Adresse. Gegebenenfalls eingehende Verbindungen für Python in der macOS-Firewall erlauben.

4. Nur `TLS/FORGE_CA.crt` per AirDrop auf deine eigenen Geräte übertragen. Niemals `*.key`, den Ordner TLS oder die Passwortdatei weitergeben. Das Zertifikat vor der Installation mit der von dir erzeugten Datei abgleichen; es ist ein weitreichender Vertrauensanker. Nicht auf fremden oder verwalteten Geräten installieren. Auf dem Mac in Schlüsselbundverwaltung importieren und für SSL vertrauen. Auf iOS/iPadOS das empfangene Zertifikat als Profil installieren (Einstellungen > Allgemein > VPN und Geräteverwaltung bzw. Profil geladen); anschließend Einstellungen > Allgemein > Info > Zertifikatsvertrauenseinstellungen und volles Vertrauen für diese eigene CA aktivieren. Menünamen können je nach Version abweichen. Bei nicht vertrauenswürdigem Zertifikat nicht einfach Warnungen umgehen. Die CA entfernen, wenn sie nicht mehr gebraucht wird.
5. Auf allen Geräten in Safari die im Terminal ausgegebene HTTPS-URL öffnen, z. B. `https://192.168.178.25:8765/?mode=sqlite`.
6. Anmeldung: Benutzer `forge`, Passwort aus `FORGE_Passwort.txt` oder Terminal. Passwort sicher verwahren. Bei Bedarf bei beendetem Server die Passwortdatei löschen; beim nächsten Start wird ein neues erzeugt.
7. Auf iPhone/iPad über Teilen > Zum Home-Bildschirm. Öffne die installierte Web-App bei laufendem Server, melde dich an und warte, bis der Abgleich abgeschlossen ist. Browser und installierte Web-App können getrennte Speicherbereiche haben. Auf dem Mac kannst du Safari > Ablage > Zum Dock hinzufügen verwenden, sofern unterstützt.

Bei neuer Mac-IP Server mit neuer IP starten. Das Serverzertifikat wird beim Start erneuert; die CA bleibt erhalten. URL entsprechend ändern. **Eine neue IP, ein neuer Port oder ein anderes Protokoll bedeutet einen neuen Browserspeicher.** Vorher alle Änderungen synchronisieren und als JSON sichern. Eine feste DHCP-Zuordnung am Router ist sinnvoll. Für den Mac im Netzwerkmodus ebenfalls die gleiche HTTPS-Adresse wie auf iPhone/iPad verwenden. Zertifikatsvertrauen und Login im echten Safari müssen praktisch geprüft werden. Bei Schwierigkeiten zunächst den lokalen Mac-Modus nutzen.

## 4. Offline arbeiten und synchronisieren

1. Jedes Gerät zunächst online öffnen und anmelden. Kontrolliere, dass die Oberfläche „Synchronisiert“ anzeigt und unter Daten & Einstellungen die Offline-App-Shell aktiv ist.
2. WLAN am Testgerät abschalten. Einen **Testdatensatz** ändern und speichern. Die Statusanzeige soll „Offline · lokal gesichert“ bzw. ausstehende Änderungen anzeigen. Ein noch nicht abgesendetes Formular ist nicht gespeichert.
3. App schließen und offline wieder öffnen. Erst wenn dieser Test erfolgreich ist, solltest du dich auf die Offline-Funktion verlassen. Wenn der Browser den Service Worker oder lokalen Speicher nicht unterstützt oder löscht, ist Offline-Neustart nicht garantiert.
4. WLAN einschalten und den Mac-Server erreichbar machen. Offene Formulare speichern/schließen. Die App prüft ungefähr alle fünf Sekunden, bei Fokuswechsel und Wiederverbindung. Der Button „Aktualisieren“ löst den Abgleich manuell aus. Er funktioniert nicht bei offenem Formular.
5. Bei „Synchronisiert“ denselben Datensatz auf einem zweiten Gerät prüfen.

Der Service Worker speichert nur die Anwendungsoberfläche, niemals API-Antworten. Lokale Daten werden separat gespeichert. Der Server prüft weiterhin die Revision bei jedem Schreibzugriff (HTTP 409). Es wird ein vollständiger Workspace-Snapshot ausgetauscht, kein SQL-WAL und kein Änderungsstrom. Bei zeitgleicher Änderung unterschiedlicher Felder oder Datensätze werden die Werte anhand stabiler IDs zusammengeführt. Gleichzeitige Schema- und Datensatzänderungen werden konservativ als Konflikt behandelt. Die Auswahl der lokalen oder Server-Konfliktwerte gilt für alle angezeigten Konfliktstellen; konfliktfreie Änderungen bleiben soweit möglich erhalten.

### Konflikte

Öffne „Konflikte“, prüfe die aufgeführten Stellen und sichere beide Versionen mit dem Konflikt-Export (enthält Basis, lokal, Server und Konflikte). Entscheide dann bewusst, welche Konfliktwerte übernommen werden. Die App prüft vor der Auflösung erneut, ob sich die beiden Stände geändert haben. Kann eine kombinierte Datenstruktur nicht validiert werden, ist alternativ nach ausdrücklicher Bestätigung ein gesamter Stand wählbar; dies kann Änderungen der anderen Version verwerfen. Konflikt-JSON ist ein Diagnose-/Sicherungsformat; zum Wiederherstellen muss das einzelne `local`- oder `remote`-Workspace-Objekt als JSON-Datei gespeichert und importiert werden. Ein Import ersetzt den Workspace und wird anschließend synchronisiert.

### Speichergrenzen

Nur ein Fenster pro Gerät verwenden; die lokale Kopie ist an Browserprofil und Adresse gebunden. Eine Kopie plus Basis beanspruchen mehr Speicher als 0.3. Der verfügbare LocalStorage ist browserabhängig und eher klein; für größere Datenbestände ist IndexedDB/SQLite-OPFS nötig. Bei Speicherfehlern wird ein neuer Schreibzugriff nicht als gespeichert bestätigt. Offene Eingaben oder noch nicht synchronisierte Daten vor dem Löschen von Browserdaten immer exportieren. Die App synchronisiert nicht garantiert im Hintergrund, sondern bei geöffneter App. Das MacBook kann ausgeschaltet sein, solange nur lokal gearbeitet wird; der Abgleich wartet auf den Server. SQLite-Export aus dem Servermodus enthält nur bestätigte Serverdaten; bei ausstehenden Änderungen JSON-Backup exportieren.

## 5. Backups und Sicherheit

Vor jedem erfolgreichen Schreibversuch mit bestehendem Datenstand erstellt der Server einen konsistenten SQLite-Snapshot unter `Backups/`. Die letzten 20 bleiben erhalten. Das ist kein unabhängiges Backup: Kopiere regelmäßig exportierte SQLite- und JSON-Dateien auf ein separates, möglichst verschlüsseltes Medium. SQLite-Dateien und lokale Backups sind nicht verschlüsselt; FileVault und verschlüsselte Backup-Medien sind empfehlenswert. Keine hochsensiblen Daten im Prototyp ohne eigene Sicherheitsprüfung verwenden. Nur eine Serverinstanz pro Datenbank betreiben; nicht parallel mit anderen SQL-Werkzeugen schreiben. Die Datenbank nicht live über iCloud Drive synchronisieren. Für Fernzugriff später ein privates VPN mit geeigneter HTTPS-Konfiguration einrichten, nicht diesen Prototyp öffentlich exponieren.

## 6. Tests und Entwicklungsstand

Zusätzlich in 0.5: Project-OS-Cockpit, Projektanlage, Wiederöffnen, verknüpfte Aufgabe, Import eines Project-OS-JSONs bei Erhalt anderer FORGE-Apps, 20 Tabellen in echter SQLite-Datenbank mit Integritätsprüfung, unabhängige Moduländerungen und Konfliktfall, mobile Navigation in Chromium. UI-Tests nutzen simulierten Browserspeicher. Nicht alle fachlichen Originalfunktionen wurden erneut getestet. Die tatsächliche Nutzung in Safari, der vollständige echte PWA-Netzwerkpfad und Offline-Neustart bleiben offen. Keine Produktivfreigabe.


- JavaScript-Syntax, Python-Kompilierung, Drei-Wege-Merge (unabhängige Felder und Datensätze, konkurrierende Änderungen, Löschen/Bearbeiten, parallele Neuanlage, Schema-Konflikte, ältere Serverrevision) geprüft.
- HTTP-API, SQLite-Integrität, Export, Backup, Host-/Origin-Prüfung, konkurrierende Revisionen, HTTPS-Zertifikatskette und Anmeldung erfolgreich getestet.
- Zwei simulierte Browser-Clients in Chromium: Speichern in lokaler Kopie, Wiederöffnen, Zusammenführen und Konflikt-Dialog geprüft. Transport und Browser-Speicher waren dabei simuliert.
- Die Testumgebung blockiert direkte Chromium-Netzwerknavigation. Der echte Service-Worker-Offline-Neustart und Safari/iOS/iPadOS wurden nicht abschließend getestet. Keine Produktionsfreigabe oder Sicherheitsaudit.
- Kein echtes lokales SQLite auf den synchronisierenden Clients in dieser Version. Der separate HTML-Einzelplatzmodus enthält weiterhin die optionale sql.js-Aktivierung aus 0.2. Dieser Modus nutzt einen anderen Datenbestand und synchronisiert nicht.
- Nächster Schritt: praktische Tests auf den Apple-Geräten und Migration der lokalen Kopie auf IndexedDB bzw. SQLite/OPFS mit verlässlicher Persistenz. Erst danach sensible Daten einpflegen.

Die Dateien `sync-core.js` und `sync-client.js` sind Referenzmodule der 0.4-Synchronisation; die tatsächlich ausgeführte 0.5-Integration liegt in der HTML-Datei. `test_leadership.py` enthält die zusätzlichen Integrationsprüfungen. Sie werden zur Laufzeit nicht separat geladen. `test_merge.js`, `test_server.py`, `test_client.py` sind Entwicklungsprüfungen (Node.js bzw. Python, letzterer benötigt Playwright und Chromium). Zum normalen Betrieb wird nur Python 3 benötigt, für LAN-TLS zusätzlich openssl.

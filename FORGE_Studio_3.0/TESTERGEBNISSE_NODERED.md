# Node-RED Integration Edition · Prüfstand

- Originale FORGE-Regressionstests: 11/11 erfolgreich (einschließlich SQLite/HTTPS, simulierter Client-Synchronisation, Leadership, Formeln, Ansichten, Dashboard und Factory).
- Neuer Gateway-Test `python3 test_nodered.py`: erfolgreich, echte HTTP-Aufrufe und SQLite-Datei. Prüft Token/Origin, Standardverweigerung, Tabellenscope, Leserechte, Typprüfung, Revisionskonflikt, doppelte IDs, keine Löschung, Backups und Datenbankintegrität. Ausgehender Flow-Aufruf gegen einen simulierten Node-RED-HTTP-Endpunkt.
- `node test_nodered_flow.js`: erfolgreich, JSON-Struktur, Verbindungen und JavaScript-Syntax der Function-Nodes. Kein echter Node-RED-Deploy.
- Integrationspanel: Chromium mit simuliertem HTTP, Tabellenanzeige und bestätigter Flow-Ausführung erfolgreich, keine JavaScript-Laufzeitfehler.
- Nicht getestet: echte Node-RED-Runtime, Deploy der Beispielflows, neuer Gateway im LAN-HTTPS-Betrieb mit Node-RED, Safari/Apple-Geräte und umfassendes Security-Audit. Die TLS-Regression des ursprünglichen Servers wurde erfolgreich getestet.

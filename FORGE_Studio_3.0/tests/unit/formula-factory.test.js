'use strict';
// Formel-Engine und Workflow-Engine der Weboberfläche (dieselben Quellen wie im HTML eingebettet).
const test = require('node:test');
const assert = require('node:assert/strict');
const F = require('../../formula-engine.js');
const Factory = require('../../factory-engine.js');

const field = (id, type = 'number', extra = {}) => ({ id, name: id, type, ...extra });
const formula = (id, expression, resultType = 'number') => field(id, 'formula', { expression, resultType, required: false });

function projects() {
  const p = { id: 'projekte', name: 'Projekte', fields: [field('budget'), field('kosten'),
    formula('drittel', 'ROUND(10 / 3, 2)'), formula('quote', 'IF([budget] = 0, 0, [kosten] / [budget])'),
    formula('summe', 'SUM("buchungen", "betrag", "projekt")'), formula('anzahl', 'COUNT("buchungen", "projekt")')],
    records: [{ id: 'p1', values: { budget: 0, kosten: 50 } }, { id: 'p2', values: { budget: 200, kosten: 50 } }] };
  const b = { id: 'buchungen', name: 'Buchungen', fields: [field('projekt', 'relation', { target: 'projekte' }), field('betrag')],
    records: [{ id: 'b1', values: { projekt: 'p1', betrag: 100 } }, { id: 'b2', values: { projekt: 'p1', betrag: 50 } },
      { id: 'b3', values: { projekt: 'p1', betrag: null } }, { id: 'b4', values: { projekt: 'p2', betrag: 7 } }] };
  return { s: { apps: [{ id: 'a', name: 'Controlling', tables: [p, b] }] }, p };
}
const value = (s, table, row, id) => F.evaluator(s, '2026-11-29').get(table, table.records[row], table.fields.find(f => f.id === id));

// automatisierung.formelfeld
test('ROUND(10 / 3, 2) ergibt für einen Datensatz 3,33', () => {
  const { s, p } = projects();
  assert.equal(value(s, p, 0, 'drittel'), 3.33);
});

test('IF mit Budget 0 liefert 0 statt eines Fehlers', () => {
  const { s, p } = projects();
  assert.equal(value(s, p, 0, 'quote'), 0);
  assert.equal(value(s, p, 1, 'quote'), 0.25);
});

// automatisierung.lookup-aggregation
test('SUM über das Referenzfeld summiert die verknüpften Buchungen eines Projekts', () => {
  const { s, p } = projects();
  assert.equal(value(s, p, 0, 'summe'), 150);
  assert.equal(value(s, p, 1, 'summe'), 7);
});

test('COUNT zählt verknüpfte Zeilen auch mit leerem Wertfeld', () => {
  const { s, p } = projects();
  assert.equal(value(s, p, 0, 'anzahl'), 3);
});

// automatisierung.workflow
function orders(betrag, workflow) {
  return { format: 'forge-studio', version: 1, apps: [{ id: 'a', name: 'Vertrieb', tables: [{ id: 'auftraege', name: 'Aufträge',
    fields: [field('betrag'), field('pruefen', 'boolean'), field('titel', 'text')],
    records: [{ id: 'r1', values: { betrag, pruefen: false, titel: 'Auftrag' } }] }] }], workflows: workflow ? [workflow] : [] };
}
const checkLarge = { id: 'w1', name: 'Große Aufträge prüfen', enabled: true, trigger: 'update', op: 'gt', tableId: 'auftraege',
  conditionField: 'betrag', conditionValue: 1000, action: 'set', target: 'auftraege', values: { pruefen: true } };

test('Workflow bei Änderung setzt Prüfung, wenn der Betrag über 1000 steigt', () => {
  const before = orders(500, checkLarge), next = orders(1500, checkLarge);
  const result = Factory.run(before, next, { today: '2026-11-29' });
  assert.equal(result.changed, 1);
  assert.equal(next.apps[0].tables[0].records[0].values.pruefen, true);
});

test('Anlage-Workflow erzeugt beim erneuten Ausführen keinen zweiten Datensatz', () => {
  const followUp = { id: 'w2', name: 'Aufgabe anlegen', enabled: true, trigger: 'manual', op: 'always', tableId: 'auftraege',
    conditionField: '', conditionValue: null, action: 'create', target: 'aufgaben', values: { thema: 'Nachfassen' } };
  const s = orders(10, followUp);
  s.apps[0].tables.push({ id: 'aufgaben', name: 'Aufgaben', fields: [field('thema', 'text')], records: [] });
  assert.equal(Factory.run(structuredClone(s), s, { manual: 'w2' }).changed, 1);
  assert.equal(Factory.run(structuredClone(s), s, { manual: 'w2' }).changed, 0);
  const tasks = s.apps[0].tables[1].records;
  assert.equal(tasks.length, 1);
  assert.equal(tasks[0].values.thema, 'Nachfassen');
});

'use strict';
// Nexus-Suche und Cockpit sowie FORGE Mind (Index, Graph, Wiki, Timeline, Kontext, Semantik).
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { webcrypto } = require('node:crypto');
if (!globalThis.crypto) globalThis.crypto = webcrypto;
const N = require('../../nexus-engine.js');
const M = require('../../mind-engine.js');

const root = path.resolve(__dirname, '../..');
const record = (id, name, extra = {}) => ({ id, values: { name }, ...extra });
function workspace({ contracts = ['Wartungsvertrag Heizung', 'Mietvertrag Büro'], notes = [], edges = [], documents = [] } = {}) {
  return {
    format: 'forge-studio', version: 1,
    apps: [{ id: 'a', name: 'Verwaltung', tables: [{ id: 't', name: 'Verträge', fields: [{ id: 'name', name: 'Name', type: 'text' }, { id: 'kunde', name: 'Kunde', type: 'relation', target: 'k' }],
      records: contracts.map((c, i) => record('c' + i, c, { updatedAt: `2026-0${i + 1}-01T00:00:00Z` })) },
    { id: 'k', name: 'Kunden', fields: [{ id: 'name', name: 'Name', type: 'text' }], records: [record('k1', 'Stadtwerke')] }] }],
    documents, mind: { version: 1, notes, edges, vectors: [] },
  };
}

// nexus.universal-search
test('Suche mit zwei Begriffen liefert nur Einträge mit beiden Begriffen, Titeltreffer zuerst', () => {
  const s = workspace({ notes: [{ id: 'n1', title: 'Notiz', body: 'Heizung Wartung im Herbst', createdAt: '2026-01-01', updatedAt: '2026-01-01' }] });
  const hits = N.search(s, M.index(s), 'Wartung Heizung');
  assert.deepEqual(hits.map(h => h.id), ['record:c0', 'wiki:n1']);
  assert.ok(hits[0].score > hits[1].score);
});

test('Quelltyp-Filter liefert nur Treffer dieses Typs', () => {
  const s = workspace({ notes: [{ id: 'n1', title: 'Vertrag kündigen', body: '', createdAt: '2026-01-01', updatedAt: '2026-01-01' }] });
  const hits = N.search(s, M.index(s), 'vertrag', 'wiki');
  assert.deepEqual(hits.map(h => h.kind), ['wiki']);
});

test('Mehr als 60 passende Einträge werden auf genau 60 begrenzt', () => {
  const s = workspace({ contracts: Array.from({ length: 75 }, (_, i) => 'Vertrag Nummer ' + i) });
  assert.equal(N.search(s, M.index(s), 'vertrag', 'record').length, 60);
});

test('Ein geänderter Datensatz wird bei der nächsten Suche mit neuem Inhalt gefunden', () => {
  let state = workspace();
  const ctx = vm.createContext({ ForgeNexus: N, ForgeMind: M, S: () => state, document: { addEventListener() {} } });
  vm.runInContext(fs.readFileSync(path.join(root, 'nexus-ui.js'), 'utf8'), ctx);
  assert.equal(N.searchPrepared(vm.runInContext('nxIndex()', ctx), 'Glasfaser').length, 0);
  state = structuredClone(state);
  state.apps[0].tables[0].records[1].values.name = 'Glasfaservertrag';
  const hits = N.searchPrepared(vm.runInContext('nxIndex()', ctx), 'Glasfaser');
  assert.deepEqual(hits.map(h => h.id), ['record:c1']);
});

// nexus.executive-cockpit
const portfolio = () => ({ projects: [{ id: 'p1', name: 'Umzug', phase: 'Umsetzung', health: 'Rot' }, { id: 'p2', name: 'Website', phase: 'Planung', health: 'Grün' },
  { id: 'p3', name: 'Alt', phase: 'Abgeschlossen', health: 'Rot' }],
  tasks: [{ id: 't1', title: 'Kartons', status: 'Offen', due: '2026-11-20' }, { id: 't2', title: 'Kündigung', status: 'Erledigt', due: '2026-11-01' }],
  risks: [], decisions: [] });

test('Cockpit zählt zwei aktive Projekte, davon ein rotes', () => {
  const k = N.executive(portfolio(), '2026-11-29');
  assert.equal(k.projects, 2);
  assert.equal(k.red, 1);
});

test('Erledigte Aufgabe mit vergangener Fälligkeit ist nicht überfällig, offene schon', () => {
  const k = N.executive(portfolio(), '2026-11-29');
  assert.equal(k.overdue, 1);
  assert.deepEqual(k.items.filter(i => i.label.startsWith('Überfällig')).map(i => i.id), ['t1']);
});

// wissen.wissenssuche-graph
test('Wiki-Artikel mit Verweis erscheint als Backlink des Datensatzes', () => {
  const s = workspace({ notes: [{ id: 'n1', title: 'Heizungsprotokoll', body: 'Siehe [[record:c0]]', createdAt: '2026-01-01', updatedAt: '2026-01-01' }] });
  const ix = M.index(s);
  const backlinks = ix.edges.filter(e => e.to === 'record:c0').map(e => e.from);
  assert.deepEqual(backlinks, ['wiki:n1']);
});

test('Graph mit Tiefe 2 zeigt Nachbarn der Nachbarn, Tiefe 1 nicht', () => {
  const s = workspace({ notes: [{ id: 'n1', title: 'Notiz', body: '[[record:c0]]', createdAt: '2026-01-01', updatedAt: '2026-01-01' }] });
  s.apps[0].tables[0].records[0].values.kunde = 'k1';
  const ix = M.index(s);
  const one = M.neighborhood(ix, 'wiki:n1', 1).nodes.map(n => n.id).sort();
  const two = M.neighborhood(ix, 'wiki:n1', 2).nodes.map(n => n.id).sort();
  assert.deepEqual(one, ['record:c0', 'wiki:n1']);
  assert.deepEqual(two, ['record:c0', 'record:k1', 'wiki:n1']);
});

// wissen.beziehungen
test('Eigene Beziehung erscheint mit Bezeichnung im Graph beider Quellen', () => {
  const edge = { id: 'e1', from: 'record:c0', to: 'record:c1', label: 'widerspricht', createdAt: '2026-02-01T00:00:00Z' };
  const ix = M.index(workspace({ edges: [edge] }));
  for (const focus of ['record:c0', 'record:c1']) {
    const g = M.neighborhood(ix, focus, 1);
    assert.ok(g.edges.some(e => e.from === 'record:c0' && e.to === 'record:c1' && e.label === 'widerspricht'), focus);
  }
});

// wissen.wiki
test('Gespeicherter Wiki-Artikel wird über ein Wort aus seinem Text gefunden', () => {
  const ix = M.index(workspace({ notes: [{ id: 'n1', title: 'Jahresplanung', body: 'Budgetklausur im Januar', createdAt: '2026-01-01', updatedAt: '2026-01-01' }] }));
  assert.deepEqual(M.search(ix, 'budgetklausur').map(h => h.id), ['wiki:n1']);
});

// wissen.timeline
test('Später geänderter Artikel steht in der Zeitleiste vor einem früher geänderten', () => {
  const ix = M.index(workspace({ notes: [
    { id: 'alt', title: 'Alt', body: '', createdAt: '2026-01-01', updatedAt: '2026-03-01T00:00:00Z' },
    { id: 'neu', title: 'Neu', body: '', createdAt: '2026-01-01', updatedAt: '2026-10-01T00:00:00Z' }] }));
  const order = ix.timeline.filter(t => t.kind === 'wiki').map(t => t.source);
  assert.deepEqual(order, ['wiki:neu', 'wiki:alt']);
});

// wissen.rag-kontext
test('Kontextexport zweier Quellen enthält genau diese zwei mit Referenz, Auszug und Digest', () => {
  const v = (id, text) => ({ id, hash: (id === 'v1' ? 'a' : 'b').repeat(64), size: 1, name: id + '.txt', mime: 'text/plain', createdAt: '2026-01-01', text });
  const s = workspace({ documents: [{ id: 'd1', title: 'Handbuch', links: [], versions: [v('v1', 'Kapitel Sicherheit'), v('v2', 'Kapitel Betrieb')] }] });
  const out = M.context(M.index(s), ['version:v1', 'version:v2']);
  assert.deepEqual(out.map(x => [x.ref, x.excerpt, x.sha256]), [['version:v1', 'Kapitel Sicherheit', 'a'.repeat(64)], ['version:v2', 'Kapitel Betrieb', 'b'.repeat(64)]]);
});

// wissen.semantische-suche
test('Semantische Suche listet die ähnlichste Quelle zuerst', async () => {
  const s = workspace();
  const ix = M.index(s);
  const vectors = [];
  for (const [source, values] of [['record:c0', [1, 0, 0]], ['record:c1', [0, 1, 0]]])
    vectors.push({ id: 'x-' + source, source, model: 'embed:1', digest: await M.digest(ix.nodes.get(source)), values });
  const hits = await M.semantic(ix, vectors, 'embed:1', [0.9, 0.1, 0]);
  assert.deepEqual(hits.map(h => h.id), ['record:c0', 'record:c1']);
});

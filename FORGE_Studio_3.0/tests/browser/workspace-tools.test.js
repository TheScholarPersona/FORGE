'use strict';
// Beziehungsdesigner, lokaler Primärspeicher, Knowledge Center, Sicherungspunkte und Capability Map.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { execFileSync } = require('node:child_process');
const { chromium } = require('playwright');
const { ROOT, startServer, openForge, ready, act, click, fillDialog, submitDialog } = require('./support.js');

function seed() {
  return { format: 'forge-studio', version: 1, revision: 0, settings: {}, apps: [{ id: 'a-crm', name: 'CRM', tables: [
    { id: 't-kontakte', name: 'Kontakte', fields: [{ id: 'f-name', name: 'Name', type: 'text', required: true }, { id: 'f-notiz', name: 'Notiz', type: 'long' }],
      records: [{ id: 'r-anna', values: { 'f-name': 'Anna Beispiel', 'f-notiz': 'Rückruf wegen Wartungsvertrag' } },
        { id: 'r-ben', values: { 'f-name': 'Ben Muster', 'f-notiz': 'x'.repeat(6000) } }] },
    { id: 't-firmen', name: 'Firmen', fields: [{ id: 'f-firma', name: 'Firma', type: 'text' }], records: [{ id: 'r-acme', values: { 'f-firma': 'Acme GmbH' } }] }] }] };
}
async function session(t, workspace = seed()) {
  const server = await startServer();
  assert.equal((await server.api('POST', '/api/workspace', { workspace, baseRevision: null })).status, 200);
  const ui = await openForge(server);
  t.after(async () => { await ui.close(); await server.stop(); });
  return { server, ...ui };
}

// anwendungen.beziehungsdesigner
test('Beziehung erstellen legt ein Beziehungsfeld an und das Diagramm zeigt die Kante', async t => {
  const { page } = await session(t);
  await page.evaluate(() => navigate('graph'));
  const edges = await page.locator('path.graphedge').count();
  await click(page, 'graphconnect');
  await fillDialog(page, { source: 't-kontakte', name: 'Arbeitgeber', target: 't-firmen' });
  await submitDialog(page);
  const f = await page.evaluate(() => S().apps[0].tables[0].fields.find(x => x.name === 'Arbeitgeber'));
  assert.deepEqual([f.type, f.target], ['relation', 't-firmen']);
  await page.evaluate(() => navigate('graph'));
  assert.equal(await page.locator('path.graphedge').count(), edges + 1);
});

test('Leadership-Register werden als Quelle und Ziel einer neuen Beziehung nicht angeboten', async t => {
  const { page } = await session(t);
  await page.evaluate(() => change(s => s.apps.push(LeadershipCodec.encode(LeadershipDomain.blank())), 'Leadership initialisiert'));
  assert.ok(await page.evaluate(() => S().apps.some(a => a.id === 'forge:leadership:v1')));
  await page.evaluate(() => navigate('graph'));
  await click(page, 'graphconnect');
  for (const name of ['source', 'target']) {
    const values = await page.locator(`#dialogForm select[name="${name}"] option`).evaluateAll(o => o.map(x => x.value));
    assert.deepEqual(values.sort(), ['t-firmen', 't-kontakte'], name);
  }
});

// synchronisation.primaerspeicher
test('Gespeicherter Datensatz ist nach dem Neuladen vorhanden und der Status zeigt bestätigt', async t => {
  const { page } = await session(t);
  await page.evaluate(() => navigate('app', 'a-crm', 't-kontakte'));
  await click(page, 'newrecord');
  await fillDialog(page, { 'v_f-name': 'Clara Test' });
  await submitDialog(page);
  await page.locator('#topbar').getByText('IndexedDB · bestätigt').waitFor();
  await page.reload(); await ready(page);
  assert.ok(await page.evaluate(() => S().apps[0].tables[0].records.some(r => r.values['f-name'] === 'Clara Test')));
  // right after loading, the sync may write once; the status must settle on "bestätigt"
  await page.locator('#topbar').getByText('IndexedDB · bestätigt').waitFor();
});

// wissen.knowledge-center
async function handover(page, query) {
  await page.evaluate(() => navigate('knowledge'));
  await page.locator('#knowQuery').fill(query);
  await click(page, 'knowsearch');
  for (const box of await page.locator('#knowResults input[type=checkbox][data-know-id]').all()) await box.check();
  await click(page, 'knowhandover');
  return page.locator('#knowMD').inputValue();
}

test('Markdown-Übergabe zweier Datensätze enthält beide mit Feldnamen und Werten', async t => {
  const { page } = await session(t);
  const md = await handover(page, 'Kontakte');
  assert.match(md, /Anna Beispiel/);
  assert.match(md, /Ben Muster/);
  assert.match(md, /Notiz/);
  assert.match(md, /Rückruf wegen Wartungsvertrag/);
});

test('Feldwert mit 6000 Zeichen erscheint in der Übergabe auf 5000 Zeichen gekürzt', async t => {
  const { page } = await session(t);
  const md = await handover(page, 'Ben Muster');
  const run = md.match(/x+/g).sort((a, b) => b.length - a.length)[0];
  assert.equal(run.length, 5000);
});

// betrieb.sicherungspunkte
test('Erstellter Sicherungspunkt erscheint in der Liste und lässt sich als JSON exportieren', async t => {
  const { page } = await session(t);
  await page.evaluate(() => navigate('knowledge'));
  await click(page, 'knowsave');
  await page.locator('#knowArchive').getByText('Sicherungspunkt gespeichert.').waitFor();
  const [download] = await Promise.all([page.waitForEvent('download'), act(page, 'knowexport').first().click()]);
  const snapshot = JSON.parse(fs.readFileSync(await download.path(), 'utf8'));
  assert.equal(snapshot.apps[0].tables[0].records[0].values['f-name'], 'Anna Beispiel');
});

test('Nach dem sechsten Sicherungspunkt enthält die Liste fünf Einträge ohne den ältesten', async t => {
  const { page } = await session(t);
  await page.evaluate(() => navigate('knowledge'));
  const revisions = [];
  for (let i = 0; i < 6; i++) {
    await page.evaluate(n => change(s => { s.apps[0].name = 'CRM ' + n; }, 'Name'), i);
    await page.locator('#topbar').getByText('IndexedDB · bestätigt').waitFor();
    await page.evaluate(() => navigate('knowledge'));
    await click(page, 'knowsave');
    await page.locator('#knowArchive').getByText('Sicherungspunkt gespeichert.').waitFor();
    revisions.push((await act(page, 'knowexport').first().getAttribute('data-id')));
  }
  const ids = await act(page, 'knowexport').evaluateAll(b => b.map(x => x.dataset.id));
  assert.equal(ids.length, 5);
  assert.ok(!ids.includes(revisions[0]), 'ältester Punkt verdrängt');
  assert.ok(ids.includes(revisions[5]));
});

// katalog.capability-map
test('Capability Map enthält je Feature genau eine Kachel mit Link in den Katalog; Hervorheben blendet den Rest ab', async t => {
  const out = fs.mkdtempSync(path.join(os.tmpdir(), 'forge-map-'));
  t.after(() => fs.rmSync(out, { recursive: true, force: true }));
  execFileSync('python3', ['-m', 'feature_catalog', 'build', '--out', out], { cwd: ROOT, env: { ...process.env, PYTHONPATH: path.join(ROOT, 'tools') }, stdio: 'pipe' });
  const data = JSON.parse(fs.readFileSync(path.join(out, 'catalog.json'), 'utf8'));
  const browser = await chromium.launch(process.env.FORGE_CHROMIUM ? { executablePath: process.env.FORGE_CHROMIUM } : { channel: 'chromium' });
  t.after(() => browser.close());
  const page = await browser.newPage();
  await page.goto('file://' + path.join(out, 'capability-map.html'));
  const tiles = await page.locator('a.tile').evaluateAll(a => a.map(x => [x.dataset.id, x.getAttribute('href')]));
  assert.equal(tiles.length, data.features.length);
  assert.deepEqual(new Set(tiles.map(x => x[0])), new Set(data.features.map(f => f.id)));
  for (const [id, href] of tiles) assert.equal(href, 'feature-katalog.html#f-' + encodeURIComponent(id));
  await page.locator('#hl').selectOption('ch:nodered');
  const lit = await page.locator('a.tile:not(.dim)').evaluateAll(a => a.map(x => x.dataset.id).sort());
  assert.deepEqual(lit, data.features.filter(f => f.channels.includes('nodered')).map(f => f.id).sort());
});

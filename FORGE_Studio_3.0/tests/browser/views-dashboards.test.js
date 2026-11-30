'use strict';
// Universal View Designer und Dashboard-Designer in der echten Weboberfläche.
const test = require('node:test');
const assert = require('node:assert/strict');
const { startServer, openForge, ready, act, click, fillDialog, submitDialog } = require('./support.js');

const today = new Date().toISOString().slice(0, 10);
function seed(extra = []) {
  return { format: 'forge-studio', version: 1, revision: 0, settings: {}, apps: [{ id: 'a-crm', name: 'CRM', tables: [
    { id: 't-auf', name: 'Aufgaben', fields: [{ id: 'f-titel', name: 'Titel', type: 'text', required: true },
      { id: 'f-status', name: 'Status', type: 'select', options: ['Offen', 'Erledigt'] }, { id: 'f-datum', name: 'Datum', type: 'date' },
      { id: 'f-betrag', name: 'Betrag', type: 'number' }],
    records: [{ id: 'r1', values: { 'f-titel': 'Angebot schreiben', 'f-status': 'Offen', 'f-datum': today, 'f-betrag': 10 } },
      { id: 'r2', values: { 'f-titel': 'Rechnung prüfen', 'f-status': 'Erledigt', 'f-datum': 'kein-datum', 'f-betrag': 20 } },
      { id: 'r3', values: { 'f-titel': 'Notiz', 'f-status': 'Offen', 'f-datum': null, 'f-betrag': null } }, ...extra] }] }] };
}
async function session(t, workspace = seed()) {
  const server = await startServer();
  assert.equal((await server.api('POST', '/api/workspace', { workspace, baseRevision: null })).status, 200);
  const ui = await openForge(server);
  t.after(async () => { await ui.close(); await server.stop(); });
  return { server, ...ui };
}
const kind = (page, k) => page.locator(`[data-act="uvkind"][data-id="${k}"]`).click();
const shown = (page, id) => page.locator(`#content [data-act="uvedit"][data-id="${id}"]`).count();

// ansichten.sechs-darstellungen
test('Datensatz mit Datum im aktuellen Monat erscheint im Kalender am richtigen Tag', async t => {
  const { page } = await session(t);
  await page.evaluate(() => navigate('views'));
  await kind(page, 'calendar');
  const day = page.locator('.uv-day', { has: page.locator('[data-act="uvedit"][data-id="r1"]') });
  assert.equal(await day.count(), 1);
  assert.equal(await day.locator('span').first().innerText(), String(Number(today.slice(8))));
  assert.match(await day.getAttribute('class'), /today/);
});

test('Suchbegriff blendet in jeder Darstellung Datensätze ohne Treffer aus', async t => {
  const { page } = await session(t);
  await page.evaluate(() => navigate('views'));
  for (const k of ['table', 'kanban', 'gallery']) {
    await kind(page, k);
    await page.locator('#uvSearch').fill('Rechnung');
    await page.waitForTimeout(150);
    assert.equal(await shown(page, 'r1'), 0, k);
    assert.ok(await shown(page, 'r2') > 0, k);
  }
  await kind(page, 'calendar');
  await page.locator('#uvSearch').fill('Rechnung');
  await page.waitForTimeout(150);
  assert.equal(await shown(page, 'r1'), 0, 'calendar');
});

test('Datensatz mit ungültigem Datum wird gezählt, aber nicht auf der Zeitachse gezeigt', async t => {
  const { page } = await session(t);
  await page.evaluate(() => navigate('views'));
  await kind(page, 'calendar');
  // r2 has an invalid date, r3 none: both are counted, neither is placed
  assert.match(await page.locator('#content').innerText(), /2 ohne gültiges Datum/);
  assert.equal(await shown(page, 'r3'), 0);
  assert.equal(await shown(page, 'r2'), 0);
});

// ansichten.ansicht-speichern
test('Gespeicherte Kanban-Ansicht öffnet sich nach dem Neuladen mit derselben Gruppierung', async t => {
  const { page } = await session(t);
  await page.evaluate(() => navigate('views'));
  await kind(page, 'kanban');
  await click(page, 'uvsave');
  await fillDialog(page, { viewName: 'Aufgaben nach Status', group: 'f-status' });
  await submitDialog(page);
  await page.reload(); await ready(page);
  await page.evaluate(() => navigate('views'));
  await page.locator('#uvSaved').selectOption({ label: 'Aufgaben nach Status · Kanban' });
  await page.waitForTimeout(150);
  assert.equal(await page.locator('[data-act="uvkind"][data-id="kanban"]').getAttribute('aria-selected'), 'true');
  const saved = await page.evaluate(() => S().views.map(v => [v.name, v.kind, v.group]));
  assert.deepEqual(saved, [['Aufgaben nach Status', 'kanban', 'f-status']]);
});

// ansichten.kanban-verschieben
test('Nach dem Verschieben von Offen nach Erledigt hat der Datensatz den Status Erledigt', async t => {
  const { page } = await session(t);
  await page.evaluate(() => navigate('views'));
  await kind(page, 'kanban');
  await page.locator('[data-act="uvmove"][data-id="r1"]').click();
  await page.locator('#dialogForm select[name="target"]').selectOption({ label: 'Erledigt' });
  await submitDialog(page);
  await page.reload(); await ready(page);
  assert.equal(await page.evaluate(() => S().apps[0].tables[0].records.find(r => r.id === 'r1').values['f-status']), 'Erledigt');
});

// ansichten.dashboard-seiten / kennzahlen-diagramme / dashboard-filter
async function newPage(page, name) {
  await page.evaluate(() => navigate('dashboards'));
  await click(page, 'dashnew');
  await fillDialog(page, { name });
  await submitDialog(page);
}
async function addWidget(page, values) {
  await click(page, 'dashadd');
  await page.locator('#dashKind').selectOption(values.kind);
  const { kind: _k, ...rest } = values;
  await fillDialog(page, rest);
  await submitDialog(page);
}

test('Neue Seite mit Navigation erscheint in der Seitenleiste und behält ihre Widgets nach dem Neuladen', async t => {
  const { page } = await session(t);
  await newPage(page, 'Vertrieb');
  await addWidget(page, { kind: 'kpi', name: 'Aufgaben gesamt', tableId: 't-auf', agg: 'COUNT' });
  await page.reload(); await ready(page);
  const nav = page.locator('#sidebar [data-act="dashopen"]', { hasText: 'Vertrieb' });
  assert.equal(await nav.count(), 1);
  await nav.click();
  const card = page.locator('.dash-card', { hasText: 'Aufgaben gesamt' });
  assert.match(await card.innerText(), /\b3\b/);
});

test('SUM über 10, 20 und einen leeren Wert zeigt 30 und weist auf den übersprungenen Wert hin', async t => {
  const { page } = await session(t);
  await newPage(page, 'Zahlen');
  await addWidget(page, { kind: 'kpi', name: 'Summe', tableId: 't-auf', agg: 'SUM', field: 'f-betrag' });
  const text = await page.locator('.dash-card', { hasText: 'Summe' }).innerText();
  assert.match(text, /\b30\b/);
  assert.match(text, /1 leere\/fehlerhafte Zahlen übersprungen/);
});

test('Balkendiagramm mit 40 Gruppen zeigt 30 Gruppen', async t => {
  const many = Array.from({ length: 40 }, (_, i) => ({ id: 'g' + i, values: { 'f-titel': 'Gruppe ' + i, 'f-status': 'Offen', 'f-datum': null, 'f-betrag': i } }));
  const { page } = await session(t, seed(many));
  await newPage(page, 'Gruppen');
  await addWidget(page, { kind: 'bar', name: 'Je Titel', tableId: 't-auf', group: 'f-titel', agg: 'COUNT' });
  const card = page.locator('.dash-card', { hasText: 'Je Titel' });
  const bars = await card.locator('.dash-chart [data-group], .dash-chart .dash-bar, .dash-chart rect, .dash-chart li').count();
  assert.equal(bars, 30);
});

test('Formular-Widget speichert einen Datensatz in die Quelltabelle', async t => {
  const { page } = await session(t);
  await newPage(page, 'Erfassung');
  await addWidget(page, { kind: 'form', name: 'Neue Aufgabe', tableId: 't-auf' });
  await page.locator('.dash-card', { hasText: 'Neue Aufgabe' }).locator('[data-act="dashform"]').click();
  await page.locator('form[data-dash-form] [name="v_f-titel"]').fill('Aus dem Dashboard');
  await page.locator('form[data-dash-form] button[type=submit]').click();
  await page.reload(); await ready(page);
  assert.ok(await page.evaluate(() => S().apps[0].tables[0].records.some(r => r.values['f-titel'] === 'Aus dem Dashboard')));
});

test('Formular-Widget auf einem Leadership-Register öffnet das Fachmodul statt eines Formulars', async t => {
  const { page } = await session(t);
  await newPage(page, 'Projekte');
  await addWidget(page, { kind: 'form', name: 'Projekt erfassen', tableId: 'pl:t:projects' });
  assert.equal(await page.locator('form[data-dash-form]').count(), 0);
  await page.locator('.dash-card', { hasText: 'Projekt erfassen' }).locator('[data-act="leadership"]').first().click();
  assert.equal(await page.evaluate(() => ui.page), 'leadership');
});

test('Mit Feldfilter Status gleich Offen zählt eine COUNT-Kennzahl nur offene Datensätze', async t => {
  const { page } = await session(t);
  await newPage(page, 'Offene');
  await addWidget(page, { kind: 'kpi', name: 'Anzahl', tableId: 't-auf', agg: 'COUNT' });
  await click(page, 'dashsettings');
  await fillDialog(page, { filterField: 'f-status' });
  await submitDialog(page);
  await page.locator('#dashFilter').fill('Offen');
  await page.waitForTimeout(200);
  assert.match(await page.locator('.dash-card', { hasText: 'Anzahl' }).locator('.dash-kpi').innerText(), /^2$/);
});

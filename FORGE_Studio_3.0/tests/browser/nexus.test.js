'use strict';
// Nexus-Startseite, Vorlagen-Marketplace und Einrichtung in der echten Weboberfläche.
const test = require('node:test');
const assert = require('node:assert/strict');
const { startServer, openForge, ready, act, submitDialog } = require('./support.js');

async function session(t) {
  const server = await startServer();
  await server.api('POST', '/api/workspace', { workspace: { format: 'forge-studio', version: 1, revision: 0, settings: {}, apps: [] }, baseRevision: null });
  const ui = await openForge(server);
  t.after(async () => { await ui.close(); await server.stop(); });
  return { server, ...ui };
}

// nexus.startseite
test('Ein Klick auf eine Arbeitsbereichskarte öffnet das zugehörige Modul', async t => {
  const { page } = await session(t);
  await page.evaluate(() => navigate('home'));
  const card = page.locator('[data-act="nxdispatch"][data-id=\'["mind",null]\']').first();
  await card.click();
  assert.equal(await page.evaluate(() => ui.page), 'mind');
});

test('Beim Anzeigen der Startseite gehen keine Anfragen an KI, Agenten oder Node-RED, die Revision bleibt gleich', async t => {
  const { page, server, requests } = await session(t);
  const before = (await server.workspace()).revision;
  requests.length = 0;
  await page.evaluate(() => navigate('home'));
  await page.locator('.nx-hero').waitFor();
  await page.waitForTimeout(6000);  // covers one automatic sync cycle
  assert.deepEqual(requests.filter(u => /\/api\/(ai|agents|nodered|hardening\/ai)/.test(u)), []);
  assert.equal((await server.workspace()).revision, before);
});

// nexus.marketplace
async function install(page, id) {
  await page.evaluate(() => navigate('market'));
  await page.locator(`[data-act="nxtemplate"][data-id="${id}"]`).click();
  await submitDialog(page);
  await page.waitForFunction(() => ui.page === 'app');
}

test('Installierte Vorlage Inventar ergibt eine neue Anwendung mit Tabellen und Beispieldaten der Vorschau', async t => {
  const { page } = await session(t);
  await page.evaluate(() => navigate('market'));
  await page.locator('[data-act="nxtemplate"][data-id="inventory"]').click();
  const preview = await page.locator('#dialogForm').innerText();
  await submitDialog(page);
  await page.waitForFunction(() => ui.page === 'app');
  await page.reload(); await ready(page);
  const apps = await page.evaluate(() => S().apps.map(a => ({ name: a.name, tables: a.tables.map(t => [t.name, t.fields.length, t.records.length]) })));
  assert.equal(apps.length, 1);
  assert.equal(apps[0].name, 'Inventar');
  for (const [name, fields, records] of apps[0].tables)
    assert.ok(preview.includes(`${name} · ${fields} Felder · ${records} Beispieldatensätze`), preview);
  assert.ok(apps[0].tables[0][2] > 0);
});

test('Zweite Installation derselben Vorlage ergibt eine weitere Anwendung mit anderem Namen und anderen IDs', async t => {
  const { page } = await session(t);
  await install(page, 'inventory');
  await install(page, 'inventory');
  const apps = await page.evaluate(() => S().apps.map(a => ({ id: a.id, name: a.name, tables: a.tables.map(t => t.id), records: a.tables.flatMap(t => t.records.map(r => r.id)) })));
  assert.deepEqual(apps.map(a => a.name), ['Inventar', 'Inventar 2']);
  assert.notEqual(apps[0].id, apps[1].id);
  assert.equal(apps[0].tables.filter(x => apps[1].tables.includes(x)).length, 0);
  assert.equal(apps[0].records.filter(x => apps[1].records.includes(x)).length, 0);
});

// nexus.onboarding
test('Einrichtung zeigt sieben Schritte mit Betriebsart und Tresorstatus aus dem Betriebszustand', async t => {
  const { page } = await session(t);
  await page.evaluate(() => navigate('onboard'));
  const rows = page.locator('.nx-listrow');
  assert.equal(await rows.count(), 7);
  assert.match(await rows.nth(0).innerText(), /Servermodus erkannt/);
  assert.match(await rows.nth(2).innerText(), /Tresor nicht aktiv/);
});

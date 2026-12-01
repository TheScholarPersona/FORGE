'use strict';
// Workspace-Tresor in der echten Weboberfläche: Aktivieren, Sperren, Klartext bereinigen.
const test = require('node:test');
const assert = require('node:assert/strict');
const { startServer, openForge, ready, clickWhenIdle } = require('./support.js');

const PW = 'Workspace Tresor Passwort 2026';
const seed = () => ({ format: 'forge-studio', version: 1, revision: 0, settings: {}, apps: [{ id: 'a-crm', name: 'Vertrauliches CRM', tables: [
  { id: 't-kontakte', name: 'Kontakte', fields: [{ id: 'f-name', name: 'Name', type: 'text' }], records: [{ id: 'r-anna', values: { 'f-name': 'Anna Beispiel' } }] }] }] });

async function enabledVault(t) {
  const server = await startServer();
  await server.api('POST', '/api/workspace', { workspace: seed(), baseRevision: null });
  const ui = await openForge(server);
  t.after(async () => { await ui.close(); await server.stop(); });
  const { page } = ui;
  await page.evaluate(() => navigate('settings'));
  await clickWhenIdle(page, 'secenable');               // confirm() is accepted by the harness
  await page.locator('#vaultRepeat').waitFor({ timeout: 15000 });
  await page.locator('#vaultPassword').fill(PW);
  await page.locator('#vaultRepeat').fill(PW);
  await page.locator('#vaultForm button[type=submit]').click();
  await page.waitForFunction(() => typeof securityVault !== 'undefined' && !!securityVault && typeof S === 'function' && !!S(), null, { timeout: 30000 });
  await ready(page);
  return { server, ...ui };
}

// sicherheit.sperren-passwort
test('Nach Sperren zeigt das Fenster den Sperrbildschirm und keine Daten', async t => {
  const { page } = await enabledVault(t);
  assert.ok(await page.evaluate(() => S().apps.some(a => a.name === 'Vertrauliches CRM')));
  // FORGE refuses to lock while a sync or write is running; wait like a user for the idle status.
  await page.locator('#topbar').getByText('Synchronisiert').waitFor({ timeout: 15000 });
  await clickWhenIdle(page, 'seclock');
  await page.locator('#vaultForm').waitFor({ timeout: 15000 });
  assert.equal(await page.locator('#vaultRepeat').count(), 0);
  const visible = await page.evaluate(() => document.body.innerText);
  assert.doesNotMatch(visible, /Vertrauliches CRM|Anna Beispiel/);
});

// sicherheit.klartext-bereinigen
test('Nach der Bereinigung enthält LocalStorage keinen Klartext-Workspace mehr', async t => {
  const { page } = await enabledVault(t);
  await page.evaluate(() => { for (const k of primaryKeys()) localStorage.setItem(k, JSON.stringify({ alt: 'Anna Beispiel' })); });
  assert.ok(await page.evaluate(() => primaryKeys().some(k => localStorage.getItem(k))));
  await page.evaluate(() => navigate('settings'));
  // securityPurge() refuses (toast only) while a sync or write is running; start it only once FORGE is idle.
  await clickWhenIdle(page, 'secpurge');
  await page.waitForFunction(() => primaryKeys().every(k => localStorage.getItem(k) === null), null, { timeout: 10000 });
  const all = await page.evaluate(() => Object.keys(localStorage).map(k => localStorage.getItem(k)).join('\n'));
  assert.doesNotMatch(all, /Anna Beispiel/);
});

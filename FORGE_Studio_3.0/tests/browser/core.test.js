'use strict';
// Anwendungen und Datenmodell in der echten Weboberfläche (Chromium, gehärteter Server, echte IndexedDB).
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const { startServer, openForge, ready, act, click, fillDialog, submitDialog } = require('./support.js');

const seed = () => ({ format: 'forge-studio', version: 1, revision: 0, settings: {}, apps: [{ id: 'a-crm', name: 'CRM', tables: [
  { id: 't-kontakte', name: 'Kontakte', fields: [{ id: 'f-name', name: 'Name', type: 'text', required: true }, { id: 'f-ort', name: 'Ort', type: 'text' }],
    records: [{ id: 'r-anna', values: { 'f-name': 'Anna Beispiel', 'f-ort': 'Köln' } }] }] }] });

async function session(t, workspace = seed()) {
  const server = await startServer();
  if (workspace) assert.equal((await server.api('POST', '/api/workspace', { workspace, baseRevision: null })).status, 200);
  const ui = await openForge(server);
  t.after(async () => { await ui.close(); await server.stop(); });
  return { server, ...ui };
}
const appNames = page => page.evaluate(() => S().apps.map(a => a.name));
async function reload(page) { await page.reload(); await ready(page); }
async function openTable(page, tab = 'data') { await page.evaluate(t => navigate('app', 'a-crm', 't-kontakte', t), tab); }

// anwendungen.anwendung-verwalten
test('Neue Anwendung erscheint nach dem Neuladen mit ihrem Namen in der Übersicht', async t => {
  const { page } = await session(t);
  await act(page, 'newapp').first().click();
  await fillDialog(page, { name: 'Fuhrpark' });
  await submitDialog(page);
  await reload(page);
  assert.ok((await appNames(page)).includes('Fuhrpark'));
  await assert.doesNotReject(page.locator('#sidebar').getByText('Fuhrpark', { exact: true }).waitFor());
});

test('Nach dem Löschen ist die Anwendung samt Tabellen nicht mehr vorhanden', async t => {
  const { page } = await session(t);
  await page.evaluate(() => navigate('app', 'a-crm'));
  await click(page, 'editapp');
  await click(page, 'delapp');
  await submitDialog(page);
  await reload(page);
  assert.deepEqual(await appNames(page), []);
  assert.equal(await page.evaluate(() => S().apps.flatMap(a => a.tables).some(t => t.id === 't-kontakte')), false);
});

// anwendungen.tabellen-felder
test('Auswahlfeld mit drei Optionen bietet beim Erfassen genau diese Optionen an', async t => {
  const { page } = await session(t);
  await openTable(page, 'schema');
  await click(page, 'newfield');
  await fillDialog(page, { name: 'Status', type: 'select' });
  await page.locator('#dialogForm textarea[name="options"]').fill('Neu\nAktiv\nArchiviert');
  await submitDialog(page);
  const id = await page.evaluate(() => S().apps[0].tables[0].fields.find(f => f.name === 'Status').id);
  await openTable(page);
  await click(page, 'newrecord');
  const options = await page.locator(`#dialogForm select[name="v_${id}"] option:not([value=""])`).allTextContents();
  assert.deepEqual(options, ['Neu', 'Aktiv', 'Archiviert']);
});

// anwendungen.datensaetze
test('Erfasster Datensatz ist nach dem Neuladen mit allen Werten lesbar', async t => {
  const { page } = await session(t);
  await openTable(page);
  await click(page, 'newrecord');
  await fillDialog(page, { 'v_f-name': 'Bernd Muster', 'v_f-ort': 'Bonn' });
  await submitDialog(page);
  await reload(page);
  const rec = await page.evaluate(() => S().apps[0].tables[0].records.find(r => r.values['f-name'] === 'Bernd Muster'));
  assert.deepEqual(rec.values, { 'f-name': 'Bernd Muster', 'f-ort': 'Bonn' });
  await openTable(page);
  await page.locator('#rows').getByText('Bernd Muster').waitFor();
});

test('Ohne Wert im Pflichtfeld wird der Datensatz nicht gespeichert', async t => {
  const { page } = await session(t);
  await openTable(page);
  await click(page, 'newrecord');
  await fillDialog(page, { 'v_f-ort': 'Bonn' });
  await page.locator('#dialogForm [name="v_f-name"]').evaluate(e => e.removeAttribute('required'));  // bypass the browser hint, test FORGE's own check
  await submitDialog(page);
  assert.match(await page.locator('#dialogError').innerText(), /Pflichtfeld fehlt: Name/);
  assert.equal(await page.evaluate(() => S().apps[0].tables[0].records.length), 1);
});

// anwendungen.csv-export
test('CSV einer Tabelle mit zwei Datensätzen hat Kopfzeile und zwei Datenzeilen', async t => {
  const ws = seed();
  ws.apps[0].tables[0].records.push({ id: 'r-ben', values: { 'f-name': 'Ben', 'f-ort': 'Bonn' } });
  const { page } = await session(t, ws);
  await openTable(page);
  const [download] = await Promise.all([page.waitForEvent('download'), click(page, 'csv')]);
  const lines = fs.readFileSync(await download.path(), 'utf8').replace(/^﻿/, '').split('\r\n');
  assert.deepEqual(lines, ['"Name";"Ort"', '"Anna Beispiel";"Köln"', '"Ben";"Bonn"']);
});

// anwendungen.json-backup
test('Exportiertes und importiertes Backup ergibt dieselben Anwendungen und Datensätze', async t => {
  const { page } = await session(t);
  await page.evaluate(() => navigate('settings'));
  const [download] = await Promise.all([page.waitForEvent('download'), act(page, 'export').first().click()]);
  const file = await download.path();
  const exported = JSON.parse(fs.readFileSync(file, 'utf8'));
  assert.equal(exported.apps[0].tables[0].records[0].values['f-name'], 'Anna Beispiel');
  await click(page, 'reset');
  await submitDialog(page);
  assert.deepEqual(await appNames(page), []);
  await page.locator('#importFile').setInputFiles(file);
  await submitDialog(page);
  await reload(page);
  assert.deepEqual(await page.evaluate(() => S().apps.map(a => [a.name, a.tables[0].records.map(r => r.values['f-name'])])), [['CRM', ['Anna Beispiel']]]);
});

test('JSON-Datei mit falschem Format wird abgelehnt, ohne den Workspace zu verändern', async t => {
  const { page } = await session(t);
  const before = await page.evaluate(() => JSON.stringify(S().apps));
  await page.locator('#importFile').setInputFiles({ name: 'fremd.json', mimeType: 'application/json', buffer: Buffer.from('{"format":"anderes-programm","daten":[]}') });
  await page.locator('#toasts').getByText(/./).first().waitFor();
  assert.equal(await page.locator('#dialogForm').count(), 0);
  assert.equal(await page.evaluate(() => JSON.stringify(S().apps)), before);
});

// anwendungen.workspace-zuruecksetzen
test('Nach bestätigtem Zurücksetzen zeigt die Übersicht keine Anwendungen mehr', async t => {
  const { page } = await session(t);
  await page.evaluate(() => navigate('settings'));
  await click(page, 'reset');
  await submitDialog(page);
  await reload(page);
  assert.deepEqual(await appNames(page), []);
});

test('Bei Abbruch des Zurücksetzens bleiben alle Anwendungen erhalten', async t => {
  const { page } = await session(t);
  await page.evaluate(() => navigate('settings'));
  await click(page, 'reset');
  await act(page, 'close').last().click();
  await reload(page);
  assert.deepEqual(await appNames(page), ['CRM']);
});

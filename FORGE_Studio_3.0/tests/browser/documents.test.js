'use strict';
// Dokumententresor in der echten Weboberfläche: echte WebCrypto- und IndexedDB-Implementierung von Chromium.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const { startServer, openForge, act, click, submitDialog } = require('./support.js');

const PW = 'Dateitresor Testpasswort 2026';
const seed = () => ({ format: 'forge-studio', version: 1, revision: 0, settings: {}, apps: [{ id: 'a-crm', name: 'CRM', tables: [
  { id: 't-kontakte', name: 'Kontakte', fields: [{ id: 'f-name', name: 'Name', type: 'text' }], records: [{ id: 'r-anna', values: { 'f-name': 'Anna Beispiel' } }] }] }] });

async function session(t) {
  const server = await startServer();
  await server.api('POST', '/api/workspace', { workspace: seed(), baseRevision: null });
  const ui = await openForge(server);
  t.after(async () => { await ui.close(); await server.stop(); });
  await ui.page.evaluate(() => navigate('documents'));
  await click(ui.page, 'docunlock');
  await ui.page.locator('#dialogForm [name="pw"]').fill(PW);
  await ui.page.locator('#dialogForm [name="create"]').check();
  await submitDialog(ui.page);
  await ui.page.waitForFunction(() => !!documentVault);
  return { server, ...ui };
}
const file = (name, text, mimeType = 'text/plain') => ({ name, mimeType, buffer: Buffer.from(text) });
async function addDocument(page, title, upload, links = []) {
  await click(page, 'docnew');
  await page.locator('#dialogForm [name="title"]').fill(title);
  if (links.length) await page.locator('#dialogForm select[name="links"]').selectOption(links);
  await page.locator('#dialogForm input[name="file"]').setInputFiles(upload);
  await submitDialog(page);
  await page.waitForFunction(t => (S().documents || []).some(d => d.title === t), title);
}

// dokumente.dokument-hinzufuegen
test('Abgelegte Textdatei erscheint mit Titel, Größe und automatischem Indextext und ist mit dem Datensatz verknüpft', async t => {
  const { page } = await session(t);
  await addDocument(page, 'Wartungsprotokoll', file('protokoll.txt', 'Heizung am 3. März gewartet.'), [JSON.stringify(['t-kontakte', 'r-anna'])]);
  const d = await page.evaluate(() => S().documents[0]);
  assert.equal(d.title, 'Wartungsprotokoll');
  assert.deepEqual(d.links, [{ tableId: 't-kontakte', recordId: 'r-anna' }]);
  assert.equal(d.versions[0].size, Buffer.byteLength('Heizung am 3. März gewartet.'));
  assert.equal(d.versions[0].text, 'Heizung am 3. März gewartet.');
  await page.locator('#content').getByText('Wartungsprotokoll').first().waitFor();
});

// dokumente.versionen
test('Nach Neue Version hat das Dokument zwei Versionen, beide lassen sich herunterladen', async t => {
  const { page } = await session(t);
  await addDocument(page, 'Vertrag', file('vertrag-v1.txt', 'Fassung eins'));
  const id = await page.evaluate(() => S().documents[0].id);
  await page.locator(`[data-act="docversion"][data-id="${id}"]`).click();
  await page.locator('#dialogForm input[name="file"]').setInputFiles(file('vertrag-v2.txt', 'Fassung zwei'));
  await submitDialog(page);
  await page.waitForFunction(() => S().documents[0].versions.length === 2);
  const contents = [];
  for (const v of await page.evaluate(() => S().documents[0].versions.map(x => x.id))) {
    const [download] = await Promise.all([page.waitForEvent('download'), page.locator(`[data-act="docdownload"][data-id="${v}"]`).click()]);
    contents.push(fs.readFileSync(await download.path(), 'utf8'));
  }
  assert.deepEqual(contents, ['Fassung eins', 'Fassung zwei']);
});

// dokumente.suche-download
test('Eine HTML-Datei wird als Download angeboten und nicht im Browserfenster gerendert', async t => {
  const { page, context } = await session(t);
  const html = '<html><body><h1 id="aktiv">Aktiver Inhalt</h1><script>window.ausgefuehrt=true</script></body></html>';
  await addDocument(page, 'Webseite', file('seite.html', html, 'text/html'));
  const v = await page.evaluate(() => S().documents[0].versions[0].id);
  const pages = context.pages().length, url = page.url();
  const [download] = await Promise.all([page.waitForEvent('download'), page.locator(`[data-act="docdownload"][data-id="${v}"]`).click()]);
  assert.equal(fs.readFileSync(await download.path(), 'utf8'), html);
  assert.equal(context.pages().length, pages);
  assert.equal(page.url(), url);
  assert.equal(await page.locator('#aktiv').count(), 0);
  assert.equal(await page.evaluate(() => window.ausgefuehrt === true), false);
});

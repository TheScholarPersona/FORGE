'use strict';
// Drei-Wege-Abgleich, verschlüsselte Backups, Datei- und Workspace-Tresor, lokaler Primärspeicher.
// Echtes WebCrypto von Node; nur der Browser-Speicher ist durch transaktionale Speicher-Doubles ersetzt.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { webcrypto } = require('node:crypto');
if (!globalThis.crypto) globalThis.crypto = webcrypto;
const Backup = require('../../backup-crypto.js');
const Docs = require('../../document-vault.js');
const Vault = require('../../security-vault.js');
const { PrimaryStore } = require('../../primary-storage.js');

const root = path.resolve(__dirname, '../..');
const clone = x => x === undefined ? undefined : structuredClone(x);
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

// --- synchronisation.konflikte-loesen -----------------------------------
const sync = vm.createContext({ structuredClone });
vm.runInContext(fs.readFileSync(path.join(root, 'sync-core.js'), 'utf8') + '\nthis.merge=mergeWorkspace;', sync);
const base = () => ({ format: 'forge-studio', version: 1, revision: 3, settings: {}, apps: [{ id: 'a', name: 'CRM', tables: [{ id: 't', name: 'Kontakte',
  fields: [{ id: 'name', name: 'Name', type: 'text' }, { id: 'ort', name: 'Ort', type: 'text' }],
  records: [{ id: 'r1', values: { name: 'Anna', ort: 'Köln' } }, { id: 'r2', values: { name: 'Ben', ort: 'Bonn' } }] }] }] });
const rows = s => s.apps[0].tables[0].records;

test('Änderungen verschiedener Felder desselben Datensatzes werden ohne Konflikt zusammengeführt', () => {
  const local = base(), remote = base();
  rows(local)[0].values.name = 'Anna Lokal';
  rows(remote)[0].values.ort = 'Berlin';
  remote.revision++;
  const out = sync.merge(base(), local, remote);
  assert.equal(out.conflicts.length, 0);
  assert.equal(JSON.stringify(rows(out.merged)[0].values), JSON.stringify({ name: 'Anna Lokal', ort: 'Berlin' }));
});

test('Löschen gegen Bearbeiten ergibt einen Konflikt statt eines stillen Verlusts', () => {
  const local = base(), remote = base();
  local.apps[0].tables[0].records = [rows(local)[1]];
  rows(remote)[0].values.ort = 'Hamburg';
  remote.revision++;
  const out = sync.merge(base(), local, remote);
  assert.ok(out.conflicts.length > 0);
});

// --- sicherheit.verschluesseltes-backup -----------------------------------
const PASS = 'Langes Backup-Passwort 2026';
test('Verschlüsseltes Backup ergibt mit richtigem Passwort denselben Workspace', async () => {
  const raw = JSON.stringify(base());
  const sealed = await Backup.encrypt(raw, PASS);
  assert.ok(!JSON.stringify(sealed).includes('Anna'));
  assert.equal(await Backup.decrypt(sealed, PASS), raw);
});

test('Backup mit verändertem Chiffretext oder falschem Passwort wird abgelehnt', async () => {
  const sealed = await Backup.encrypt(JSON.stringify(base()), PASS);
  await assert.rejects(Backup.decrypt(sealed, 'Falsches Passwort 2026'));
  const tampered = clone(sealed);
  const key = Object.keys(tampered).find(k => typeof tampered[k] === 'string' && tampered[k].length > 40);
  tampered[key] = (tampered[key][0] === 'A' ? 'B' : 'A') + tampered[key].slice(1);
  await assert.rejects(Backup.decrypt(tampered, PASS));
});

// --- dokumente.* (Dateitresor) ----------------------------------------------
class FileRows {
  constructor() { this.rows = new Map(); }
  async get(id) { return clone(this.rows.get(id)); }
  async all() { return clone([...this.rows.values()]); }
  async initialize(rows) { if (this.rows.size) throw Error('not empty'); this.rows = new Map(rows.map(x => [x.id, clone(x)])); }
  async put(meta, row) { assert.deepEqual(meta, this.rows.get('meta')); if (this.rows.has(row.id)) return false; this.rows.set(row.id, clone(row)); return true; }
  close() {}
}
const DOC_PASS = 'Dateitresor Passwort 24';
const bytes = s => new TextEncoder().encode(s);

test('Dateitresor mit demselben Passwort wieder geöffnet zeigt die abgelegte Datei', async () => {
  const io = new FileRows();
  const v = await Docs.unlock(io, DOC_PASS, true);
  const { hash } = await v.put(bytes('Mietvertrag'));
  v.close();
  const again = await Docs.unlock(io, DOC_PASS);
  assert.deepEqual(await again.get(hash), bytes('Mietvertrag'));
});

test('Mit falschem Passwort bleibt der Dateitresor gesperrt und unverändert', async () => {
  const io = new FileRows();
  const v = await Docs.unlock(io, DOC_PASS, true);
  await v.put(bytes('Inhalt'));
  const before = await io.all();
  await assert.rejects(Docs.unlock(io, 'Falsches Passwort 2026'));
  assert.deepEqual(await io.all(), before);
});

test('Eine Datei über 10 MiB wird abgelehnt', async () => {
  const v = await Docs.unlock(new FileRows(), DOC_PASS, true);
  await assert.rejects(v.put(new Uint8Array(Docs.MAX + 1)), /10 MiB/);
});

test('Identische Bytes belegen den Speicher nur einmal', async () => {
  const io = new FileRows();
  const v = await Docs.unlock(io, DOC_PASS, true);
  const a = await v.put(bytes('gleich')), b = await v.put(bytes('gleich'));
  assert.equal(a.created, true);
  assert.equal(b.created, false);
  assert.equal(a.hash, b.hash);
  assert.equal((await io.all()).filter(r => r.id === a.hash).length, 1);
});

test('Suche nach einem Wort aus dem Indextext findet das Dokument; Download liefert die Originalbytes', async () => {
  const v = await Docs.unlock(new FileRows(), DOC_PASS, true);
  const raw = bytes('Wartungsprotokoll Heizung');
  const { hash } = await v.put(raw);
  const documents = [{ id: 'd1', title: 'Protokoll', links: [], versions: [{ id: 'v1', hash, size: raw.length, name: 'p.txt', mime: 'text/plain', createdAt: '2026-01-01', text: 'Heizung gewartet' }] },
    { id: 'd2', title: 'Rechnung', links: [], versions: [{ id: 'v2', hash, size: raw.length, name: 'r.txt', mime: 'text/plain', createdAt: '2026-01-01', text: 'Betrag' }] }];
  assert.deepEqual(Docs.search(documents, 'heizung').map(d => d.id), ['d1']);
  assert.deepEqual(await v.get(hash), raw);
});

test('Dateibackup ergibt nach Import in einen leeren Tresor alle Dateien mit gleichem Hash', async () => {
  const v = await Docs.unlock(new FileRows(), DOC_PASS, true);
  const a = await v.put(bytes('Eins')), b = await v.put(bytes('Zwei'));
  const restored = await Docs.restore(new FileRows(), DOC_PASS, await v.backup());
  assert.deepEqual(await restored.get(a.hash), bytes('Eins'));
  assert.deepEqual(await restored.get(b.hash), bytes('Zwei'));
});

test('Dateibackup mit verändertem Chiffretext wird abgelehnt', async () => {
  const v = await Docs.unlock(new FileRows(), DOC_PASS, true);
  const { hash } = await v.put(bytes('Vertraulich'));
  const backup = await v.backup();
  const row = backup.rows.find(r => r.id === hash);
  row.cipher = (row.cipher[0] === 'A' ? 'B' : 'A') + row.cipher.slice(1);
  const target = new FileRows();
  await assert.rejects(async () => { const r = await Docs.restore(target, DOC_PASS, backup); await r.get(hash); });
});

// --- sicherheit.workspace-tresor / sperren-passwort ---------------------------
function vaultRows() {
  const rows = new Map();
  const io = {
    get: async k => clone(rows.get(k)),
    async casMany(changes) { for (const c of changes) if (!same(rows.get(c.key), c.expected)) throw Error('CAS conflict'); for (const c of changes) if (c.next !== undefined) rows.set(c.key, clone(c.next)); },
    async cas(k, expected, next) { await this.casMany([{ key: k, expected, next }]); return clone(next); },
  };
  return { rows, io, legacy: { getItem: () => null, setItem() {} } };
}
const W1 = 'Workspace Passwort eins', W2 = 'Workspace Passwort zwei';
const KEYS = ['forge.shared.offline.v4'];
async function enabledVault() {
  const f = vaultRows();
  f.rows.set(KEYS[0], { key: KEYS[0], rev: 1, raw: '{"kunde":"Vertrauliche GmbH"}' });
  const v = await Vault.migrate(f.io, KEYS, f.legacy, W1, () => {});
  return { f, v };
}

test('Nach Aktivierung enthält der Speicher keinen Klartext; entsperrt sind die Daten lesbar', async () => {
  const { f, v } = await enabledVault();
  assert.ok(!JSON.stringify([...f.rows]).includes('Vertrauliche GmbH'));
  assert.equal((await v.get(KEYS[0])).raw, '{"kunde":"Vertrauliche GmbH"}');
});

test('Mit falschem Passwort bleibt der Workspace gesperrt und die Daten unverändert', async () => {
  const { f } = await enabledVault();
  const before = JSON.stringify([...f.rows]);
  await assert.rejects(Vault.unlock(f.io, KEYS, 'Falsches Passwort 1234'));
  assert.equal(JSON.stringify([...f.rows]), before);
});

test('Nach dem Passwortwechsel öffnet nur noch das neue Passwort den Tresor', async () => {
  const { f, v } = await enabledVault();
  await v.rotate(W1, W2);
  await assert.rejects(Vault.unlock(f.io, KEYS, W1));
  assert.equal((await (await Vault.unlock(f.io, KEYS, W2)).get(KEYS[0])).raw, '{"kunde":"Vertrauliche GmbH"}');
});

test('Passwortwechsel mit falschem alten Passwort wird abgelehnt', async () => {
  const { f, v } = await enabledVault();
  await assert.rejects(v.rotate('Falsches Passwort 1234', W2));
  await Vault.unlock(f.io, KEYS, W1);
});

// --- synchronisation.primaerspeicher ---------------------------------------------
function primaryRows(legacyValues = {}) {
  const rows = new Map(), old = new Map(Object.entries(legacyValues));
  const io = { async get(k) { return clone(rows.get(k)); },
    async cas(k, expected, next) { if (!same(rows.get(k), expected)) throw Error('CAS conflict'); rows.set(k, clone(next)); return clone(next); } };
  return { rows, old, io, legacy: { getItem: k => old.get(k) ?? null, setItem: (k, v) => old.set(k, v) } };
}

test('Ändert ein zweites Fenster denselben Eintrag, meldet das erste einen Fehler statt zu überschreiben', async () => {
  const f = primaryRows(), key = 'forge.studio.v1';
  const a = new PrimaryStore(f.io, f.legacy), b = new PrimaryStore(f.io, f.legacy);
  await a.init([key], () => {});
  await b.init([key], () => {});
  a.setItem(key, 'Stand A');
  await a.flush();
  b.setItem(key, 'Stand B');
  await assert.rejects(b.flush());
  assert.equal(f.rows.get(key).raw, 'Stand A');
});

test('Ein LocalStorage-Stand wird nur übernommen, wenn IndexedDB noch leer ist', async () => {
  const key = 'forge.studio.v1';
  const empty = primaryRows({ [key]: '{"alt":true}' });
  const first = new PrimaryStore(empty.io, empty.legacy);
  await first.init([key], (k, v) => JSON.parse(v));
  assert.equal(first.getItem(key), '{"alt":true}');
  assert.equal(first.migrated, 1);
  const filled = primaryRows({ [key]: '{"alt":true}' });
  filled.rows.set(key, { key, rev: 4, raw: '{"neu":true}' });
  const second = new PrimaryStore(filled.io, filled.legacy);
  await second.init([key], (k, v) => JSON.parse(v));
  assert.equal(second.getItem(key), '{"neu":true}');
  assert.equal(second.migrated, 0);
});

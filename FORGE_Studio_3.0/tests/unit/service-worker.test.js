'use strict';
// Echter Service Worker (sw.js) mit nachgebildeter Browser-Cache-API und Netzwerk.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const root = path.resolve(__dirname, '../..');
const ORIGIN = 'http://127.0.0.1:8765';

function worker(network) {
  const stores = new Map(), handlers = {};
  const caches = {
    async open(name) {
      if (!stores.has(name)) stores.set(name, new Map());
      const m = stores.get(name);
      return { async put(k, r) { m.set(String(k), r); }, async match(k) { const r = m.get(String(k)); return r ? r.clone() : undefined; } };
    },
    async keys() { return [...stores.keys()]; },
    async delete(name) { return stores.delete(name); },
  };
  const self = { location: new URL(ORIGIN), addEventListener: (t, h) => { handlers[t] = h; }, skipWaiting: async () => {}, clients: { claim: async () => {} } };
  const ctx = vm.createContext({ self, caches, fetch: (...a) => network(...a), URL, Response, Error });
  vm.runInContext(fs.readFileSync(path.join(root, 'sw.js'), 'utf8'), ctx);
  async function dispatch(type, event) { const waits = []; handlers[type]({ ...event, waitUntil: p => waits.push(p), respondWith: p => { event.responded = p; } }); await Promise.all(waits); }
  return { stores, dispatch };
}
const html = () => new Response('<html>FORGE</html>', { headers: { 'content-type': 'text/html' } });

test('Nach einem Online-Start lädt die Oberfläche bei getrenntem Netz aus dem Cache', async () => {
  let online = true;
  const sw = worker(async () => { if (!online) throw new TypeError('offline'); return html(); });
  await sw.dispatch('install', {});
  online = false;
  const event = { request: { url: ORIGIN + '/?mode=sqlite', method: 'GET', mode: 'navigate' } };
  await sw.dispatch('fetch', event);
  const r = await event.responded;
  assert.equal(r.status, 200);
  assert.equal(await r.text(), '<html>FORGE</html>');
});

test('Der Cache enthält nie eine Antwort eines /api/-Pfads', async () => {
  const sw = worker(async () => html());
  await sw.dispatch('install', {});
  const event = { request: { url: ORIGIN + '/api/workspace', method: 'GET', mode: 'cors' } };
  await sw.dispatch('fetch', event);
  assert.equal(event.responded, undefined);
  const keys = [...sw.stores.values()].flatMap(m => [...m.keys()]);
  assert.deepEqual(keys, ['/?mode=sqlite']);
  assert.ok(keys.every(k => !k.includes('/api/')));
});

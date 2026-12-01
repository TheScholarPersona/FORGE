'use strict';
// Browser test harness: real FORGE_Hardened.py in a temp copy + Playwright Chromium with real browser storage.
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const net = require('node:net');
const { spawn } = require('node:child_process');
const { chromium } = require('playwright');

const ROOT = path.resolve(__dirname, '../..');
const SKIP = new Set(['catalog', 'tools', 'tests', 'docs', 'AppleRuntime', 'Backups', 'TLS', 'reports', 'node_modules', '__pycache__',
  'FORGE.sqlite', 'FORGE_Passwort.txt', 'FORGE_NodeRED_API.token', 'FORGE_NodeRED_FLOW.token', '.forge-server.lock']);
const PYTHON = process.env.FORGE_PYTHON || 'python3';
// Safety net: never leave servers behind, even if a test aborts before its cleanup hook.
const running = new Set(), browsers = new Set(), stops = new Set();
process.on('exit', () => { for (const p of running) try { p.kill('SIGKILL'); } catch { /* already gone */ } });
// Root-level hook: whatever a test left open is closed when the file's tests are done.
require('node:test').after(async () => {
  for (const b of browsers) await b.close().catch(() => {});
  for (const stop of stops) await stop().catch(() => {});
});

function freePort() {
  return new Promise((resolve, reject) => {
    const s = net.createServer();
    s.listen(0, '127.0.0.1', () => { const { port } = s.address(); s.close(() => resolve(port)); });
    s.on('error', reject);
  });
}

function copyApp() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'forge-browser-'));
  for (const name of fs.readdirSync(ROOT)) {
    if (SKIP.has(name) || name.startsWith('.')) continue;
    const src = path.join(ROOT, name);
    if (fs.statSync(src).isFile()) fs.copyFileSync(src, path.join(dir, name));
  }
  return dir;
}

async function waitPort(port, proc) {
  for (let i = 0; i < 200; i++) {
    if (proc.exitCode !== null) throw new Error('FORGE server exited: ' + proc.output);
    const ok = await new Promise(r => { const c = net.connect(port, '127.0.0.1', () => { c.end(); r(true); }); c.on('error', () => r(false)); });
    if (ok) return;
    await new Promise(r => setTimeout(r, 50));
  }
  throw new Error('FORGE server did not open its port');
}

/** Starts the hardened server; returns {url, password, api(), stop()}. */
async function startServer({ env = {}, script = 'FORGE_Hardened.py' } = {}) {
  const dir = copyApp(), port = await freePort();
  const cleanEnv = Object.fromEntries(Object.entries(process.env).filter(([k]) => !k.startsWith('FORGE_')));
  const proc = spawn(PYTHON, [path.join(dir, script), '--port', String(port), '--no-browser', '--auth'], { cwd: dir, env: { ...cleanEnv, ...env } });
  proc.output = '';
  proc.stdout.on('data', d => { proc.output += d; });
  proc.stderr.on('data', d => { proc.output += d; });
  proc.unref(); proc.stdout.unref?.(); proc.stderr.unref?.();  // never keep the test process alive
  await waitPort(port, proc);
  const password = fs.readFileSync(path.join(dir, 'FORGE_Passwort.txt'), 'utf8').trim();
  const auth = 'Basic ' + Buffer.from('forge:' + password).toString('base64');
  const url = `http://127.0.0.1:${port}`;
  async function api(method, route, body) {
    const r = await fetch(url + route, { method, headers: { Authorization: auth, 'Content-Type': 'application/json', 'X-Forge-Write': '1' },
      body: body === undefined ? undefined : JSON.stringify(body) });
    const text = await r.text();
    return { status: r.status, json: text ? JSON.parse(text) : null };
  }
  running.add(proc);
  let stopped = false;
  async function stop() {
    if (stopped) return;
    stopped = true;
    stops.delete(stop);
    // A process killed by a signal keeps exitCode === null; check signalCode too, never wait forever.
    if (proc.exitCode === null && proc.signalCode === null) {
      const exited = new Promise(r => proc.once('exit', r));
      proc.kill('SIGTERM');
      await Promise.race([exited, new Promise(r => setTimeout(r, 5000))]);
      if (proc.exitCode === null && proc.signalCode === null) proc.kill('SIGKILL');
    }
    running.delete(proc);
    fs.rmSync(dir, { recursive: true, force: true });
  }
  stops.add(stop);
  return { url, port, dir, password, api, stop, workspace: async () => (await api('GET', '/api/workspace')).json };
}

/** Opens FORGE in Chromium against the server, logged in, with real IndexedDB. */
async function openForge(server, { viewport = { width: 1400, height: 950 } } = {}) {
  // Full Chromium in new headless mode; FORGE_CHROMIUM may point to another Chromium build.
  const browser = await chromium.launch(process.env.FORGE_CHROMIUM ? { executablePath: process.env.FORGE_CHROMIUM } : { channel: 'chromium' });
  browsers.add(browser);
  browser.on('disconnected', () => browsers.delete(browser));
  const context = await browser.newContext({ httpCredentials: { username: 'forge', password: server.password }, viewport, acceptDownloads: true });
  const page = await context.newPage();
  page.setDefaultTimeout(8000);
  const errors = [], requests = [];
  page.on('pageerror', e => errors.push(String(e)));
  page.on('request', r => requests.push(r.url()));
  page.on('dialog', d => d.accept());
  await page.goto(server.url + '/?mode=sqlite');
  await page.locator('#content').waitFor();
  await ready(page);
  return { browser, context, page, errors, requests, close: () => browser.close() };
}

/** Waits until the app has rendered and the local store has no pending writes. */
async function ready(page) {
  // S() throws while the app is still initialising (e.g. right after unlocking the vault): treat as "not ready yet".
  await page.waitForFunction(() => {
    try { return typeof S === 'function' && !!S() && document.querySelector('#content').children.length > 0; } catch { return false; }
  }, null, { timeout: 20000 });
  await settled(page);
}

/**
 * Waits for a confirmed save: no IndexedDB transaction pending (forgeStore.flush() resolved after the
 * transaction's oncomplete), no server sync and no vault operation running. Changes are committed synchronously
 * to the in-memory state but written to IndexedDB asynchronously, so a reload or a storage read before this
 * point can see the previous state. Fails immediately on a storage fault instead of waiting for the timeout.
 */
async function settled(page, timeout = 20000) {
  const handle = await page.waitForFunction(() => {
    try {
      if (forgeStore.fault) return 'Speicherfehler: ' + forgeStore.fault.message;
      return !forgeStore.pending && !refreshing && !securityBusy && !repo.adapter.busy && 'ok';
    } catch { return false; }  // app still initialising
  }, null, { timeout });
  const state = await handle.jsonValue();
  if (state !== 'ok') throw new Error(state);
  // flush() awaits the write queue and throws if a write failed; it resolves at once when nothing is queued.
  await page.evaluate(() => forgeStore.flush());
}

/**
 * Clicks a [data-act] button whose action FORGE refuses while busy (vault enable, lock, purge: securityReady()
 * shows "Zuerst laufende Prozesse und Eingaben abschließen." if the 5-second background sync started in the
 * meantime). Waits for the idle state, clicks, then waits until `done` (a page function) is true. If FORGE
 * answered with that refusal instead, it waits for the next idle state and clicks again, like a user would.
 * Any other outcome (another error toast, no reaction) fails with the timeout; the expected result is unchanged.
 */
async function clickWhenIdle(page, name, done, { attempts = 5, timeout = 20000 } = {}) {
  for (let attempt = 1; ; attempt++) {
    await settled(page, timeout);
    // toast() replaces the toast element, so any element other than the current one is a new message.
    await page.evaluate(() => { window.__forgeToastBefore = document.querySelector('#toasts .toast'); });
    await act(page, name).first().click();
    // A string expression (evaluated by the DevTools protocol, not by eval in the page) so it can embed `done`.
    const outcome = await (await page.waitForFunction(`(() => {
      if ((${done})()) return 'done';
      const t = document.querySelector('#toasts .toast');
      return !!t && t !== window.__forgeToastBefore && /Zuerst laufende Prozesse/.test(t.textContent) && 'busy';
    })()`, null, { timeout })).jsonValue();
    if (outcome === 'done') return;
    if (attempt >= attempts) throw new Error(`FORGE blieb für "${name}" ${attempts}-mal beschäftigt`);
  }
}

/** Reloads only after the last change is confirmed as saved, then waits until the app is ready again. */
async function reload(page) {
  await settled(page);
  await page.reload();
  await ready(page);
}

const act = (page, name) => page.locator(`[data-act="${name}"]`);
async function click(page, name, nth = 0) { await act(page, name).nth(nth).click(); }

/** Fills the open dialog form: {name: value}; select fields by option label or value. */
async function fillDialog(page, values) {
  const form = page.locator('#dialogForm');
  await form.waitFor();
  for (const [name, value] of Object.entries(values)) {
    const el = form.locator(`[name="${name}"]`).first();
    const tag = await el.evaluate(e => e.tagName.toLowerCase() + ':' + (e.type || ''));
    if (tag.startsWith('select')) {
      const byLabel = await el.locator('option', { hasText: String(value) }).count();
      await el.selectOption(byLabel ? { label: String(value) } : String(value));
    } else if (tag.endsWith(':checkbox')) await el.setChecked(!!value);
    else await el.fill(String(value));
  }
}
async function submitDialog(page) {
  await page.locator('#dialogForm button[type=submit]').click();
}

/** Waits until the client has pushed its state to the server (revision visible over the API). */
async function synced(page, server, predicate, timeout = 15000) {
  const end = Date.now() + timeout;
  while (Date.now() < end) {
    const r = await act(page, 'refresh').first();
    if (await r.count()) await r.click().catch(() => {});
    const ws = await server.workspace();
    if (ws && predicate(ws)) return ws;
    await page.waitForTimeout(400);
  }
  throw new Error('Server state not reached');
}

module.exports = { ROOT, startServer, openForge, ready, settled, reload, clickWhenIdle, act, click, fillDialog, submitDialog, synced };

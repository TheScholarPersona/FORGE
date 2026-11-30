'use strict';
// Actual Chromium + IndexedDB at a disposable localhost origin. No storage mocks.
// Requires playwright, its Chromium browser, Node, and Python for the shared fixture.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const http=require('node:http'),{execFileSync}=require('node:child_process'),{performance}=require('node:perf_hooks');
const {chromium}=require('playwright');
const fixture=JSON.parse(execFileSync(process.env.FORGE_PYTHON||'python3',[
 '-c','import json; from capacity_fixture import build_state; print(json.dumps(build_state(),ensure_ascii=False))'
],{cwd:__dirname,maxBuffer:64*1024*1024,encoding:'utf8'}));
const reportArg=process.argv.indexOf('--report'),reportPath=reportArg<0?null:path.resolve(process.argv[reportArg+1]);
const results={status:'RUNNING',mode:'standalone HTML, real IndexedDB, Chromium headless',records:25000,notes:1000,timings_ms:{},checks:[],errors:[]};
const html=fs.readFileSync(path.join(__dirname,'FORGE_Studio_1.0.html'));
const server=http.createServer((req,res)=>{if(req.url!=='/'){res.writeHead(404);res.end();return}res.writeHead(200,{'Content-Type':'text/html; charset=utf-8','Cache-Control':'no-store'});res.end(html)});
let browser;
async function main(){
 await new Promise((resolve,reject)=>{server.once('error',reject);server.listen(0,'127.0.0.1',resolve)});
 browser=await chromium.launch({headless:true});results.browser=browser.version();
 const context=await browser.newContext({viewport:{width:1440,height:1000}}),page=await context.newPage();
 page.setDefaultTimeout(30000);page.on('pageerror',e=>results.errors.push(String(e)));page.on('dialog',d=>d.accept());
 // Block outside services, while preserving all real storage and localhost requests.
 await context.route('**/*',route=>new URL(route.request().url()).hostname==='127.0.0.1'?route.continue():route.abort());
 const ready=()=>page.waitForFunction(()=>typeof repo!=='undefined'&&!!repo&&forgeStore.primary&&forgeStore.pending===0&&!forgeStore.fault);
 let t=performance.now();await page.goto('http://127.0.0.1:'+server.address().port+'/',{waitUntil:'domcontentloaded'});await ready();results.timings_ms.empty_start=performance.now()-t;
 results.timings_ms.fixture_commit=await page.evaluate(async state=>{
  const t=performance.now();const ok=change(s=>{s.apps=[...s.apps.filter(a=>a.id===LEAD_ID),...state.apps];s.mind=state.mind},'Testbestand',false);
  if(!ok)throw Error(repo.warning||'Fixture commit rejected');await forgeStore.flush();return performance.now()-t;
 },fixture);
 assert.equal(await page.evaluate(()=>S().mind.notes.length),1000);
 assert.equal(await page.evaluate(()=>S().apps.find(a=>a.id==='capacity-app').tables[0].records.length),25000);
 results.checks.push('large fixture durably committed to real IndexedDB');
 t=performance.now();await page.reload({waitUntil:'domcontentloaded'});await ready();results.timings_ms.large_reload=performance.now()-t;
 assert.equal(await page.evaluate(()=>S().mind.notes[999].body.length),4000);
 t=performance.now();await page.locator('#nxQuery').fill('Wert 24999');await page.locator('#nxKind').selectOption('record');await page.locator('#nxQuery').press('Enter');
 await page.locator('#nxResults .nx-listrow').first().waitFor();assert((await page.locator('#nxResults').innerText()).includes('Wert 24999'));results.timings_ms.first_search_ui=performance.now()-t;
 assert((await page.locator('#nxResults').innerText()).includes('25.000'));
 t=performance.now();await page.locator('#nxQuery').fill('Notiz 999');await page.locator('#nxKind').selectOption('wiki');await page.locator('#nxQuery').press('Enter');
 await page.getByText('Notiz 999',{exact:true}).waitFor();results.timings_ms.cached_search_ui=performance.now()-t;
 results.checks.push('last indexed record and last wiki found through actual search UI');
 await page.locator('#sidebar [data-act="home"]').click();
 await page.locator('#sidebar [data-act="app"][data-id="capacity-app"]').click();
 await page.locator('#sidebar [data-act="table"][data-id="capacity-table"]').click();
 await page.locator('#rows [data-act="editrecord"][data-id="r0"]').click();
 await page.locator('#dialogForm [name="v_f0"]').fill('Browser geändert');
 t=performance.now();await page.locator('#dialogForm button[type="submit"]').click();await ready();results.timings_ms.record_edit_durable_ui=performance.now()-t;
 assert.equal(await page.evaluate(()=>S().apps.find(a=>a.id==='capacity-app').tables[0].records[0].values.f0),'Browser geändert');
 await page.reload({waitUntil:'domcontentloaded'});await ready();
 assert.equal(await page.evaluate(()=>S().apps.find(a=>a.id==='capacity-app').tables[0].records[0].values.f0),'Browser geändert');
 results.checks.push('record edited in UI, durable after reload');
 await page.locator('#nxQuery').fill('Notiz 999');await page.locator('#nxKind').selectOption('wiki');await page.locator('#nxQuery').press('Enter');
 await page.locator('#nxResults [data-act="nxresult"]').first().click();
 await page.locator('#dialogForm [data-act="mindedit"]').click();
 await page.locator('#dialogForm [name="title"]').fill('Browser-Notiz');
 await page.locator('#dialogForm button[type="submit"]').click();await ready();
 await page.reload({waitUntil:'domcontentloaded'});await ready();assert.equal(await page.evaluate(()=>S().mind.notes[999].title),'Browser-Notiz');
 results.checks.push('wiki edited in UI, durable after reload');
 await context.setOffline(true);
 const offline=await page.evaluate(async()=>{const ok=change(s=>s.mind.notes[999].title='Offline-Notiz','Offline',false);await forgeStore.flush();return ok});
 assert(offline);await context.setOffline(false);await page.reload({waitUntil:'domcontentloaded'});await ready();
 assert.equal(await page.evaluate(()=>S().mind.notes[999].title),'Offline-Notiz');
 results.checks.push('offline edit persisted in IndexedDB and survived reconnect/reload (no PWA cold-start claim)');
 await page.setViewportSize({width:390,height:844});
 assert(await page.locator('#nxQuery').isVisible());assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
 results.checks.push('mobile-width home layout has no horizontal overflow');
 assert.equal(await page.evaluate(()=>!!forgeStore.fault),false);assert.deepEqual(results.errors,[]);
 results.storage=await page.evaluate(()=>navigator.storage.estimate());results.status='PASS';
 await context.close();
}
main().catch(e=>{results.status='FAIL';results.failure=String(e.stack||e);process.exitCode=1}).finally(async()=>{
 await browser?.close();await new Promise(resolve=>server.close(resolve));
 for(const k of Object.keys(results.timings_ms))results.timings_ms[k]=+results.timings_ms[k].toFixed(2);
 if(reportPath)fs.writeFileSync(reportPath,JSON.stringify(results,null,2)+'\n');console.log(JSON.stringify(results,null,2));
});

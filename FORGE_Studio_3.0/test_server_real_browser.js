'use strict';
// Real hardened HTTP server, SQLite, IndexedDB and persistent Chromium service worker.
// Every database, secret and browser profile is disposable synthetic test state.
const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),net=require('node:net');
const {spawn,execFileSync}=require('node:child_process'),crypto=require('node:crypto');
const assert=require('node:assert/strict'),{performance}=require('node:perf_hooks');
const {chromium}=require('playwright');
const python=process.env.FORGE_PYTHON||'python3';
const reportIndex=process.argv.indexOf('--report');
const reportPath=reportIndex<0?null:path.resolve(process.argv[reportIndex+1]);
const temp=fs.mkdtempSync(path.join(os.tmpdir(),'forge-server-browser-'));
const profile=path.join(temp,'profile'),password=crypto.randomBytes(32).toString('base64url');
const report={status:'RUNNING',records:25000,notes:1000,checks:[],timings_ms:{},errors:[],
 application_sha256:crypto.createHash('sha256').update(fs.readFileSync(path.join(__dirname,'FORGE_Studio_1.0.html'))).digest('hex'),
 service_worker_sha256:crypto.createHash('sha256').update(fs.readFileSync(path.join(__dirname,'sw.js'))).digest('hex')};
let server,ctxA,browserB,ctxB,lastPage,port,stage='setup',serverLog;
const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));
function mark(name){report.checks.push(name);console.log('PASS '+name)}
function step(name){stage=name;console.log('TEST '+name)}
async function poll(fn,timeout=60000){const end=Date.now()+timeout;while(Date.now()<end){if(await fn())return;await delay(100)}throw Error('Timed out: '+stage)}
async function stopServer(){if(!server||server.exitCode!==null)return;const child=server;await new Promise((resolve,reject)=>{const timer=setTimeout(()=>{child.kill('SIGKILL');reject(Error('Server failed to stop'))},10000);child.once('exit',()=>{clearTimeout(timer);resolve()});child.kill('SIGTERM')});server=null}
const authorization='Basic '+Buffer.from('forge:'+password).toString('base64');
async function api(route){const response=await fetch('http://127.0.0.1:'+port+route,{headers:{Authorization:authorization},signal:AbortSignal.timeout(30000)});assert.equal(response.status,200,route);return response.json()}
async function startServer(){
 const env=Object.fromEntries(Object.entries(process.env).filter(([key])=>!key.startsWith('FORGE_')));
 server=spawn(python,[path.join(temp,'observe_server.py'),'--port',String(port),'--no-browser'],{cwd:temp,env,stdio:['ignore',serverLog,serverLog]});
 await poll(async()=>{if(server.exitCode!==null)throw Error(fs.readFileSync(path.join(temp,'server.log'),'utf8'));try{await api('/api/hardening/health');return true}catch{return false}},30000);
}
function monitor(page){lastPage=page;page.setDefaultTimeout(45000);page.on('pageerror',error=>report.errors.push(String(error)));page.on('dialog',dialog=>dialog.accept());return page}
const url=()=>`http://127.0.0.1:${port}/?mode=sqlite`;
const ready=page=>page.waitForFunction(()=>typeof repo!=='undefined'&&!!repo&&forgeStore.primary&&forgeStore.pending===0&&!forgeStore.fault);
const idle=page=>page.waitForFunction(()=>!refreshing&&!repo.adapter.busy&&forgeStore.pending===0);
async function settled(page){await ready(page);await idle(page)}
async function sync(page){await page.bringToFront();await idle(page);await page.locator('#topbar [data-act="refresh"]').click();await idle(page)}
async function acknowledged(page){await page.waitForFunction(()=>!refreshing&&!repo.adapter.busy&&!repo.adapter.conflict&&!repo.adapter.envelope.outbox&&repo.adapter.envelope.base?.revision===S().revision&&forgeStore.pending===0)}
async function edit(page,field,value){
 await page.bringToFront();await idle(page);
 await page.locator('#sidebar [data-act="app"][data-id="capacity-app"]').click();
 await page.locator('#sidebar [data-act="table"][data-id="capacity-table"]').click();
 await page.locator('#rows [data-act="editrecord"][data-id="r0"]').click();
 await page.locator(`#dialogForm [name="v_${field}"]`).fill(value);
 await page.locator('#dialogForm button[type="submit"]').click();
 await page.waitForFunction(()=>forgeStore.pending===0);
}
async function persistent(offline=false){
 const context=await chromium.launchPersistentContext(profile,{headless:true,httpCredentials:{username:'forge',password},viewport:{width:1440,height:1000},serviceWorkers:'allow'});
 if(offline)await context.setOffline(true);
 return context;
}
async function main(){
 for(const name of ['FORGE_Server.py','FORGE_Hardened.py','FORGE_NodeRED.py','platform_hardening.py','delta_sync.py','formula_validation.py','factory_validation.py','intelligence_gateway.py','agent_gateway.py','FORGE_Studio_1.0.html','sw.js','manifest.webmanifest','icon-192.png','icon-512.png'])fs.copyFileSync(path.join(__dirname,name),path.join(temp,name));
 fs.writeFileSync(path.join(temp,'FORGE_Passwort.txt'),password+'\n',{mode:0o600});
 // Non-invasive test observer: only count selected cell commits, no mocked I/O.
 // TEST_CELL_COMMIT: any single-cell commit; TEST_TARGETED_SYNC: answered without reading the whole workspace.
fs.writeFileSync(path.join(temp,'observe_server.py'),`import FORGE_Server as core\nimport FORGE_Hardened as hard\noriginal=core._commit_cell\ndef observe(*args,**kwargs):\n result=original(*args,**kwargs)\n if result is not None:print('TEST_CELL_COMMIT',flush=True)\n return result\ncore._commit_cell=observe\ntargeted=core.Handler.cell_sync\ndef observe_sync(*args,**kwargs):\n result=targeted(*args,**kwargs)\n if result:print('TEST_TARGETED_SYNC',flush=True)\n return result\ncore.Handler.cell_sync=observe_sync\nhard.main()\n`);
 execFileSync(python,['-c','import sqlite3,sys; import FORGE_Server as c; from capacity_fixture import build_state; db=sqlite3.connect(sys.argv[1]); c.write(db,build_state()); db.close()',path.join(temp,'FORGE.sqlite')],{cwd:__dirname});
 const probe=net.createServer();await new Promise(resolve=>probe.listen(0,'127.0.0.1',resolve));port=probe.address().port;await new Promise(resolve=>probe.close(resolve));
 serverLog=fs.openSync(path.join(temp,'server.log'),'a');await startServer();
 step('authenticated server startup and first UI edit');
 ctxA=await persistent();report.browser=ctxA.browser().version();
 let a=monitor(ctxA.pages()[0]||await ctxA.newPage());
 let started=performance.now();await a.goto(url(),{waitUntil:'domcontentloaded'});await settled(a);report.timings_ms.large_server_start=performance.now()-started;
 await a.waitForFunction(()=>!!navigator.serviceWorker.controller);
 const first=await api('/api/workspace');assert.equal(first.apps[0].tables[0].records.length,25000);assert.equal(first.mind.notes.length,1000);
 started=performance.now();await edit(a,'f0','Browser A');await sync(a);await acknowledged(a);
 await poll(async()=>(await api('/api/workspace')).apps[0].tables[0].records[0].values.f0==='Browser A');report.timings_ms.first_edit_to_server=performance.now()-started;
 mark('UI edit persisted through authenticated hardened server with 25k records / 1k notes');

 step('two independent browser clients and explicit conflict resolution');
 browserB=await chromium.launch({headless:true});ctxB=await browserB.newContext({httpCredentials:{username:'forge',password},serviceWorkers:'allow'});
 const b=monitor(await ctxB.newPage());await b.goto(url(),{waitUntil:'domcontentloaded'});await settled(b);await acknowledged(b);
 await ctxA.setOffline(true);await ctxB.setOffline(true);
 await edit(a,'f0','Konflikt A');await edit(b,'f0','Konflikt B');
 await ctxA.setOffline(false);await sync(a);await acknowledged(a);
 await poll(async()=>(await api('/api/workspace')).apps[0].tables[0].records[0].values.f0==='Konflikt A');
 await ctxB.setOffline(false);await sync(b);await b.waitForFunction(()=>!!repo.adapter.conflict);
 assert.equal((await api('/api/workspace')).apps[0].tables[0].records[0].values.f0,'Konflikt A');
 assert.equal(await b.evaluate(()=>S().apps.find(a=>a.id==='capacity-app').tables[0].records[0].values.f0),'Konflikt B');
 await b.locator('#topbar [data-act="conflicts"]').click();
 const choices=b.locator('#dialogForm input[type="radio"][value="local"]');assert(await choices.count()>0);
 for(let i=0;i<await choices.count();i++)await choices.nth(i).check();
 await b.locator('#dialogForm button[type="submit"]').click();await acknowledged(b);
 await poll(async()=>(await api('/api/workspace')).apps[0].tables[0].records[0].values.f0==='Konflikt B');
 mark('independent clients retain both conflicting values until explicit UI choice');

 step('same-profile stale window cannot overwrite newer IndexedDB state');
 await a.reload({waitUntil:'domcontentloaded'});await settled(a);await sync(a);await acknowledged(a);
 const stale=monitor(await ctxA.newPage());await stale.goto(url(),{waitUntil:'domcontentloaded'});await settled(stale);
 await ctxA.setOffline(true);await edit(a,'f1','Gewinner');
 // A stale window may already be locked by a focus/background storage check.
 if(!await stale.evaluate(()=>!!forgeStore.fault))await edit(stale,'f1','Veraltet');
 await stale.waitForFunction(()=>!!forgeStore.fault);assert(await stale.locator('#primaryEmergency').isVisible());await stale.close();
 lastPage=a;
 await ctxA.setOffline(false);await a.reload({waitUntil:'domcontentloaded'});await settled(a);
 assert.equal(await a.evaluate(()=>S().apps.find(a=>a.id==='capacity-app').tables[0].records[0].values.f1),'Gewinner');
 await sync(a);await acknowledged(a);
 await poll(async()=>(await api('/api/workspace')).apps[0].tables[0].records[0].values.f1==='Gewinner');
 mark('same-profile stale window is blocked; newer local work survives reload and sync');

 step('server restart preserves data and resumes UI sync');
 await stopServer();await startServer();await edit(a,'f2','Nach Neustart');await sync(a);await acknowledged(a);
 await poll(async()=>(await api('/api/workspace')).apps[0].tables[0].records[0].values.f2==='Nach Neustart');
 mark('server restart retains SQLite data and accepts subsequent UI edit');

 step('offline PWA cold start after complete browser process restart');
 await ctxB.close();ctxB=null;await browserB.close();browserB=null;
 const beforeOffline=await api('/api/workspace');
 await a.waitForFunction(()=>!!navigator.serviceWorker.controller);await ctxA.close();ctxA=null;await stopServer();
 ctxA=await persistent(true);a=monitor(ctxA.pages()[0]||await ctxA.newPage());
 started=performance.now();await a.goto(url(),{waitUntil:'domcontentloaded'});await ready(a);report.timings_ms.offline_cold_start=performance.now()-started;
 assert.equal(await a.evaluate(()=>S().apps.find(a=>a.id==='capacity-app').tables[0].records[0].values.f2),'Nach Neustart');
 await edit(a,'f3','Kaltstart offline');await ctxA.close();ctxA=null;
 ctxA=await persistent(true);a=monitor(ctxA.pages()[0]||await ctxA.newPage());
 await a.goto(url(),{waitUntil:'domcontentloaded'});await ready(a);
 assert.equal(await a.evaluate(()=>S().apps.find(a=>a.id==='capacity-app').tables[0].records[0].values.f3),'Kaltstart offline');
 mark('cached PWA shell and unsynced IndexedDB work survive two offline browser process restarts');
 await startServer();await ctxA.setOffline(false);await sync(a);await acknowledged(a);
 let final=await api('/api/workspace');
 assert.equal(final.revision,beforeOffline.revision+1);assert.equal(final.apps[0].tables[0].records[0].values.f3,'Kaltstart offline');
 await a.reload({waitUntil:'domcontentloaded'});await settled(a);await sync(a);await acknowledged(a);
 assert.equal((await api('/api/workspace')).revision,final.revision);
 mark('reconnect uploads offline edit once; reload causes no duplicate revision');

 step('final complete fixture and integrity checks');
 const values=['Konflikt B','Gewinner','Nach Neustart','Kaltstart offline'];
 const rows=final.apps.find(app=>app.id==='capacity-app').tables[0].records;assert.equal(rows.length,25000);
 for(let i=0;i<rows.length;i++)for(let j=0;j<10;j++)assert.equal(rows[i].values['f'+j],i===0&&j<4?values[j]:`Wert ${i} ${j}`);
 assert.equal(final.mind.notes.length,1000);for(let i=0;i<1000;i++){assert.equal(final.mind.notes[i].title,'Notiz '+i);assert.equal(final.mind.notes[i].body,'Ä'.repeat(4000))}
 assert.equal((await api('/api/hardening/health')).integrity,'ok');assert.deepEqual(report.errors,[]);
 const observedLog=fs.readFileSync(path.join(temp,'server.log'),'utf8');report.observed_cell_commits=(observedLog.match(/TEST_CELL_COMMIT/g)||[]).length;assert(report.observed_cell_commits>0);
report.observed_targeted_syncs=(observedLog.match(/TEST_TARGETED_SYNC/g)||[]).length;assert(report.observed_targeted_syncs>0);
 mark('complete fixture preserved, server integrity OK, targeted cell writer observed, no JS runtime errors');
 if(reportPath){await a.locator('#sidebar [data-act="home"]').click();await a.screenshot({path:path.join(path.dirname(reportPath),'SERVER_BROWSER_DESKTOP.png'),fullPage:true})}
 report.status='PASS';
}
main().catch(async error=>{report.status='FAIL';report.stage=stage;report.failure=String(error.stack||error);process.exitCode=1;try{report.last_ui=await lastPage.evaluate(()=>({page:typeof ui!=='undefined'?ui.page:null,message:typeof repo!=='undefined'&&repo?repo.adapter.message:null,fault:typeof forgeStore!=='undefined'?forgeStore.fault?.message:null,conflicts:typeof repo!=='undefined'&&repo?repo.adapter.conflict?.conflicts?.length:null,syncTrace:window.syncTestTrace}))}catch{}}).finally(async()=>{
 try{await ctxB?.close();await browserB?.close();await ctxA?.close();await stopServer()}catch(e){report.cleanup_error=String(e);report.status='FAIL';process.exitCode=1}
 if(serverLog!==undefined)fs.closeSync(serverLog);
 for(const key in report.timings_ms)report.timings_ms[key]=+report.timings_ms[key].toFixed(2);
 if(reportPath)fs.writeFileSync(reportPath,JSON.stringify(report,null,2)+'\n');
 console.log(JSON.stringify(report,null,2));fs.rmSync(temp,{recursive:true,force:true});
});

'use strict';
// Actual Swift file engine, simulated WK message transport and Node WebCrypto.
// No native save/share dialog or device runtime is exercised here.
const assert=require('node:assert/strict'),cp=require('node:child_process'),fs=require('node:fs');
const os=require('node:os'),path=require('node:path'),rl=require('node:readline'),crypto=require('node:crypto');
const root=path.resolve(__dirname,'../..'),exe=path.resolve(process.argv[2]);
const reportIndex=process.argv.indexOf('--report'),reportPath=reportIndex<0?null:path.resolve(process.argv[reportIndex+1]);
if(!globalThis.crypto)Object.defineProperty(globalThis,'crypto',{value:crypto.webcrypto});
globalThis.FORGE_NATIVE_HOST=1;
const N=require(path.join(root,'native-bridge.js')),V=require(path.join(root,'security-vault.js'));
const D=require(path.join(root,'delta-sync.js')),{recover}=require(path.join(root,'recover_vault.js'));
const dir=fs.mkdtempSync(path.join(os.tmpdir(),'forge-native-export-')),exportsRoot=path.join(dir,'exports');
const report={status:'RUNNING',transport:'simulated WK handler; actual Swift file engine',checks:[]};
let child,lines,hook,finished=[],partCount=0,maxPart=0,maxWire=0;
function start(){
 child=cp.spawn(exe,['--export-rpc',exportsRoot],{stdio:['pipe','pipe','inherit']});
 lines=rl.createInterface({input:child.stdout,crlfDelay:Infinity})[Symbol.asyncIterator]();
 globalThis.webkit={messageHandlers:{forgeNative:{postMessage:async message=>{
  const wire=JSON.stringify(message);maxWire=Math.max(maxWire,Buffer.byteLength(wire));
  if(message.op==='exportPart'){partCount++;maxPart=Math.max(maxPart,Buffer.from(message.data,'base64').length)}
  const result=await rpc(message);
  if(message.op==='exportFinish'){
   assert(result.testPath && fs.existsSync(result.testPath));finished.push({...result});
   delete result.testPath;delete result.testID;
  }
  return hook?await hook(message,result):result;
 }}}};
}
async function rpc(message){
 child.stdin.write(JSON.stringify(message)+'\n');
 const line=await lines.next();if(line.done)throw Error('Swift process closed');
 const reply=JSON.parse(line.value);if(reply.error)throw Error(reply.error);return reply.result;
}
async function stop(kill=false){
 if(!child||child.exitCode!==null||child.signalCode!==null)return;
 const exited=new Promise(resolve=>child.once('exit',resolve));
 if(kill)child.kill('SIGKILL');else child.stdin.end();await exited;child=null;
}
function empty(){assert.deepEqual(fs.readdirSync(exportsRoot),[])}
async function main(){
 start();await rpc({op:'exportInfo'});empty();
 const controller=new AbortController();controller.abort();
 await assert.rejects(N.exportFile('aborted.json','{}','application/json',{signal:controller.signal}),/abgebrochen/);empty();
 const block=new Blob([new Uint8Array(5*1024*1024)]),abort=new AbortController();let count=0;
 hook=async(message,result)=>{if(message.op==='exportPart'&&++count===3)abort.abort();return result};
 await assert.rejects(N.exportFile('partial.bin',block,'application/octet-stream',{signal:abort.signal}),/abgebrochen/);
 empty();assert.equal(finished.length,0);assert.equal(N.exporting(),false);
 report.checks.push('abort before start and after three real chunks removes unfinished file; nothing published');
 hook=(message,result)=>message.op==='exportPart'?{...result,received:result.received-1}:result;
 await assert.rejects(N.exportFile('bad-ack.bin',block,'application/octet-stream'),/Exportbestätigung/);empty();
 report.checks.push('incorrect acknowledgement cancels the actual native transfer');
 let release,entered;
 const gate=new Promise(resolve=>{release=resolve}),waiting=new Promise(resolve=>{entered=resolve});
 hook=async(message,result)=>{if(message.op==='exportInfo'){entered();await gate}return result};
 const first=N.exportFile('one.bin',new Blob([]),'application/octet-stream');await waiting;
 await assert.rejects(N.exportFile('two.bin','x','text/plain'),/bereits/);release();await first;hook=null;
 assert.equal(fs.statSync(finished[0].testPath).size,0);await rpc({op:'testRelease',id:finished.pop().testID});empty();
 report.checks.push('parallel JavaScript exports rejected; empty file completes and lease cleanup removes source');

 const state=JSON.parse(cp.execFileSync(process.env.FORGE_PYTHON||'python3',['-c',
  'import json;from capacity_fixture import build_state;print(json.dumps(build_state(),ensure_ascii=False))'],{cwd:root,maxBuffer:64*1024*1024,encoding:'utf8'}));
 const local=structuredClone(state);local.revision=1;local.apps[0].tables[0].records[0].values.f0='Pending exported edit';
 const request={device:'11111111-1111-4111-8111-111111111111',name:'Export capacity',changeId:'22222222-2222-4222-8222-222222222222',stream:'33333333-3333-4333-8333-333333333333',token:'44444444-4444-4444-8444-444444444444',baseRevision:0,patch:D.diff(state,local)};
 const pending=JSON.stringify({version:1,base:state,local,outbox:{request,remoteAtSend:state,localAtSend:local}});
 const key='forge.shared.offline.v4',password='export-capacity-password-123',rows=new Map([[key,{key,rev:0,raw:pending}]]);
 const io={get:async key=>rows.get(key),getMany:async keys=>keys.map(key=>rows.get(key)),async casMany(changes){
  for(const c of changes)assert.deepEqual(rows.get(c.key),c.expected);
  for(const c of changes)if(c.next!==undefined)rows.set(c.key,c.next);
 }};
 const vault=await V.migrate(io,[key],{getItem:()=>null},password,()=>{});
 const bundle=JSON.stringify(await V.exportCipher(io,[key])),size=Buffer.byteLength(bundle);
 assert(size>32*1024*1024);const hash=crypto.createHash('sha256').update(bundle).digest('hex');
 partCount=0;maxPart=0;maxWire=0;
 assert.equal(await N.exportFile('FORGE-Großbackup.json',bundle,'application/json'),true);
 const file=finished.pop();assert.equal(file.size,size);assert.equal(file.sha256,hash);
 assert.equal(fs.statSync(file.testPath).size,size);assert.equal(partCount,Math.ceil(size/1048576));
 assert(maxPart<=1048576);assert(maxWire<1400000);
 const destination=path.join(dir,'saved-recovery.json');fs.writeFileSync(destination,'existing destination');
 await rpc({op:'testCopy',id:file.testID,destination});
 assert.equal(crypto.createHash('sha256').update(fs.readFileSync(destination)).digest('hex'),hash);
 await rpc({op:'testRelease',id:file.testID});empty();
 report.bytes=size;report.sha256=hash;report.parts=partCount;report.max_decoded_part_bytes=maxPart;report.max_request_json_bytes=maxWire;
 report.records=25000;report.notes=1000;
 report.checks.push('large encrypted pending-outbox backup exported through real Swift files; atomic replacement and full SHA-256 match');
 const restored=await recover(JSON.parse(fs.readFileSync(destination,'utf8')),password);
 assert.equal(JSON.parse(restored['recovery-raw.json']).raw[key],pending);
 assert.deepEqual(JSON.parse(restored['workspace-local.json']),local);
 report.checks.push('independent recovery of saved large backup matches complete envelope, pending change ID and workspace');vault.close();

 const active=await rpc({op:'exportBegin',name:'crashed.bin',size:2097152});
 const chunk=Buffer.alloc(1048576,37);
 await rpc({op:'exportPart',id:active.id,offset:0,data:chunk.toString('base64'),sha256:crypto.createHash('sha256').update(chunk).digest('hex')});
 const orphan=fs.readdirSync(exportsRoot)[0];assert(fs.existsSync(path.join(exportsRoot,orphan,'.partial')));
 await stop(true);fs.mkdirSync(path.join(exportsRoot,'unrelated-folder'));
 start();await rpc({op:'exportInfo'});
 assert.deepEqual(fs.readdirSync(exportsRoot),['unrelated-folder']);fs.rmdirSync(path.join(exportsRoot,'unrelated-folder'));
 await assert.rejects(rpc({op:'exportFinish',id:active.id,partsDigest:'0'.repeat(64)}));empty();
 report.checks.push('SIGKILL during export; next process removes dead-owner partial files, preserves unrelated folder and rejects old token');
 await stop();
 let legacyCalls=0;
 globalThis.webkit={messageHandlers:{forgeNative:{postMessage:async message=>{
  if(message.op==='exportInfo')throw Error('old app');
  assert.equal(message.op,'export');assert.equal(Buffer.from(message.data,'base64').toString(),'Ä small backup');legacyCalls++;return true;
 }}}};
 assert.equal(await N.exportFile('old.json','Ä small backup','application/json'),true);
 await assert.rejects(N.exportFile('large.bin',new Blob([new Uint8Array(32*1024*1024+1)]),'application/octet-stream'),/aktualisierte/);
 assert.equal(legacyCalls,1);report.checks.push('legacy host retains small Unicode export and explicitly rejects files above 32 MiB');
 report.status='PASS';report.native_max_bytes=256*1024*1024;
}
main().catch(error=>{report.status='FAIL';report.failure=String(error.stack||error);process.exitCode=1}).finally(async()=>{
 try{await stop()}finally{fs.rmSync(dir,{recursive:true,force:true})}
 if(reportPath)fs.writeFileSync(reportPath,JSON.stringify(report,null,2)+'\n');console.log(JSON.stringify(report,null,2));
});

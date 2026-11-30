'use strict';
// Native storage capacity using the actual Swift/SQLite RPC executable.
// Node supplies WebCrypto; this is not a WebKit, Keychain or device test.
const assert=require('node:assert/strict'),cp=require('node:child_process'),fs=require('node:fs');
const os=require('node:os'),path=require('node:path'),rl=require('node:readline'),crypto=require('node:crypto');
const root=path.resolve(__dirname,'../..'),exe=path.resolve(process.argv[2]);
const reportIndex=process.argv.indexOf('--report'),reportPath=reportIndex<0?null:path.resolve(process.argv[reportIndex+1]);
if(!globalThis.crypto)Object.defineProperty(globalThis,'crypto',{value:crypto.webcrypto});
globalThis.FORGE_NATIVE_HOST=1;
const N=require(path.join(root,'native-bridge.js')),P=require(path.join(root,'primary-storage.js')),V=require(path.join(root,'security-vault.js'));
const D=require(path.join(root,'delta-sync.js'));
const {recover}=require(path.join(root,'recover_vault.js'));
const state=JSON.parse(cp.execFileSync(process.env.FORGE_PYTHON||'python3',['-c',
 'import json;from capacity_fixture import build_state;print(json.dumps(build_state(),ensure_ascii=False))'],{cwd:root,maxBuffer:64*1024*1024,encoding:'utf8'}));
const dir=fs.mkdtempSync(path.join(os.tmpdir(),'forge-native-capacity-'));
const limits=JSON.parse(cp.execFileSync(exe,['--limits'],{encoding:'utf8'}));
const report={status:'RUNNING',records:25000,notes:1000,limits,bytes:{},checks:[]};
let child,lines;
function start(mode){
 child=cp.spawn(exe,['--rpc',path.join(dir,mode+'.sqlite'),mode],{stdio:['pipe','pipe','inherit']});
 lines=rl.createInterface({input:child.stdout,crlfDelay:Infinity})[Symbol.asyncIterator]();
 globalThis.webkit={messageHandlers:{forgeNative:{postMessage:async message=>{
  if(message.op==='hello')return 1;
  child.stdin.write(JSON.stringify(message)+'\n');
  const line=await lines.next();if(line.done)throw Error('Swift process closed');
  const reply=JSON.parse(line.value);if(reply.error)throw Error(reply.error);return reply.result;
 }}}};
}
async function stop(){if(!child||child.exitCode!==null)return;const exited=new Promise(resolve=>child.once('exit',resolve));child.stdin.end();await exited;child=null}
const legacy={getItem:()=>null,setItem(){}};
async function main(){
 const raw=JSON.stringify(state);report.bytes.local_workspace=Buffer.byteLength(raw);
 start('local');let io=await N.backend();let store=new P.PrimaryStore(io,legacy);
 const local='forge.studio.v1';await store.init([local],()=>{});store.setItem(local,raw);await store.flush();
 let vault=await V.migrate(io,[local],legacy,'capacity-local-password-123',()=>{});
 report.bytes.local_ciphertext=Buffer.byteLength((await io.get(local)).raw);
 assert(report.bytes.local_ciphertext<limits.inline);vault.close();await stop();
 start('local');io=await N.backend();vault=await V.unlock(io,[local],'capacity-local-password-123');
 assert.equal((await vault.get(local)).raw,raw);vault.close();await stop();
 report.checks.push('large local workspace encrypted in actual native SQLite and reopened across process restart');

 const key='forge.shared.offline.v4',envelope=JSON.stringify({version:1,base:state,local:state});
 report.bytes.server_envelope=Buffer.byteLength(envelope);
 start('server');io=await N.backend();store=new P.PrimaryStore(io,legacy);await store.init([key],()=>{});
 store.setItem(key,envelope);await store.flush();
 const confirmed=await io.get(key);assert.equal(confirmed.raw,envelope);
 vault=await V.migrate(io,[key],legacy,'capacity-server-password-123',()=>{});
 assert.equal((await vault.get(key)).raw,envelope);
 report.bytes.server_ciphertext=Buffer.byteLength((await io.get(key)).raw);
 assert(report.bytes.server_ciphertext>limits.inline && report.bytes.server_ciphertext<=limits.logical);
 report.checks.push('legacy-size inline server envelope atomically promoted to encrypted chunked storage');

 const localState=structuredClone(state);localState.revision=1;localState.apps[0].tables[0].records[0].values.f0='Pending native edit';
 const request={device:'11111111-1111-4111-8111-111111111111',name:'Native capacity',changeId:'22222222-2222-4222-8222-222222222222',stream:'33333333-3333-4333-8333-333333333333',token:'44444444-4444-4444-8444-444444444444',baseRevision:0,patch:D.diff(state,localState)};
 const pending=JSON.stringify({version:1,base:state,local:localState,outbox:{request,remoteAtSend:state,localAtSend:localState}});
 report.bytes.server_outbox=Buffer.byteLength(pending);assert(report.bytes.server_outbox>limits.inline);
 store=new P.PrimaryStore(vault,legacy);await store.init([key],()=>{});store.setItem(key,pending);await store.flush();assert(!store.fault);
 report.bytes.server_outbox_ciphertext=Buffer.byteLength((await io.get(key)).raw);
 assert(report.bytes.server_outbox_ciphertext>limits.inline && report.bytes.server_outbox_ciphertext<=limits.logical);
 // Reject stale expected data against the actual chunked store.
 const stale=await io.get(key);
 await vault.rotate('capacity-server-password-123','capacity-rekey-password-456');
 await assert.rejects(io.cas(key,stale,{...stale,rev:stale.rev+1,raw:'stale overwrite'}));
 await stop();start('server');io=await N.backend();
 await assert.rejects(V.unlock(io,[key],'capacity-server-password-123'));
 vault=await V.unlock(io,[key],'capacity-rekey-password-456');
 const reopened=JSON.parse((await vault.get(key)).raw);assert.deepEqual(reopened,JSON.parse(pending));
 assert.equal(reopened.outbox.request.changeId,request.changeId);
 assert.deepEqual(D.apply(reopened.outbox.remoteAtSend,reopened.outbox.request.patch),localState);
 report.checks.push('large encrypted outbox and exact pending change ID survive atomic rekey and native process restart');
 report.checks.push('stale chunk CAS and old password rejected; persisted patch reconstructs local draft');
 const bundle=await V.exportCipher(io,[key]),restored=await recover(bundle,'capacity-rekey-password-456');
 assert.equal(JSON.parse(restored['recovery-raw.json']).raw[key],pending);
 assert.deepEqual(JSON.parse(restored['workspace-local.json']),localState);
 report.bytes.recovery_bundle=Buffer.byteLength(JSON.stringify(bundle));
 report.checks.push('consistent ciphertext-only bundle independently recovers the complete pending envelope and local workspace');
 const stats=JSON.parse(cp.execFileSync(process.env.FORGE_PYTHON||'python3',['-c',
  'import sqlite3,json,sys;d=sqlite3.connect(sys.argv[1]);print(json.dumps(dict(parts=d.execute("SELECT count(*) FROM primary_chunk_parts").fetchone()[0],largest_part=d.execute("SELECT max(length(payload)) FROM primary_chunk_parts").fetchone()[0],generations=d.execute("SELECT count(DISTINCT generation) FROM primary_chunk_parts").fetchone()[0],heads=d.execute("SELECT count(*) FROM primary_chunk_heads").fetchone()[0],integrity=d.execute("PRAGMA integrity_check").fetchone()[0],foreign_keys=d.execute("PRAGMA foreign_key_check").fetchall())))',path.join(dir,'server.sqlite')],{encoding:'utf8'}));
 assert(stats.largest_part<=limits.chunk);assert.equal(stats.generations,stats.heads);assert.equal(stats.integrity,'ok');assert.deepEqual(stats.foreign_keys,[]);report.physical_storage=stats;
 vault.close();await stop();
 report.checks.push('all physical chunks bounded to 1 MiB, no obsolete generations, SQLite integrity and foreign keys OK');
 report.status='PASS';
 report.capacity_readiness={large_local_encrypted:'PASS storage-only',large_server_encrypted:'PASS storage-only',large_server_outbox:'PASS storage-only; WebKit/device acceptance pending'};
}
main().catch(error=>{report.status='FAIL';report.failure=String(error.stack||error);process.exitCode=1}).finally(async()=>{
 try{await stop()}finally{fs.rmSync(dir,{recursive:true,force:true})}
 if(reportPath)fs.writeFileSync(reportPath,JSON.stringify(report,null,2)+'\n');console.log(JSON.stringify(report,null,2));
});

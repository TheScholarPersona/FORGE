'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'sync-client.js'),'utf8');
const helper=source.slice(source.indexOf('// Keep the confirmed choice'),source.indexOf('function resolveConflict('));
assert(helper.includes('function requestConflictResolution'));
const snapshot=()=>({local:{revision:2,value:'local'},remote:{revision:2,value:'remote'}});
function scenario(){
 const timers=[],calls=[],messages=[],ctx={repo:{adapter:{busy:false,conflict:snapshot()}},refreshing:false,
  setTimeout:fn=>timers.push(fn),refreshServer:(...args)=>calls.push(args),toast:(...args)=>messages.push(args),structuredClone};
 vm.createContext(ctx);vm.runInContext(fs.readFileSync(path.join(__dirname,'sync-core.js'),'utf8')+'\n'+helper,ctx);
 return {ctx,timers,calls,messages,run:()=>{assert(timers.length);timers.shift()()}};
}
{
 const s=scenario();s.ctx.refreshing=true;
 vm.runInContext("requestConflictResolution(['local'])",s.ctx);s.run();assert.equal(s.calls.length,0);
 // A completed background refresh can replace the conflict object without changing its snapshots.
 s.ctx.repo.adapter.conflict=snapshot();s.ctx.refreshing=false;s.run();
 assert.deepEqual(JSON.parse(JSON.stringify(s.calls)),[[true,['local']]]);assert.equal(s.messages.length,0);
}
for(const change of ['remote','local','cleared']){
 const s=scenario();s.ctx.repo.adapter.busy=true;
 vm.runInContext("requestConflictResolution(['remote'])",s.ctx);s.run();
 s.ctx.repo.adapter.busy=false;
 if(change==='cleared')s.ctx.repo.adapter.conflict=null;else s.ctx.repo.adapter.conflict[change].value='changed';
 s.run();assert.equal(s.calls.length,0);assert.equal(s.messages.length,1);
}
{
 const s=scenario();vm.runInContext("requestConflictResolution('allremote')",s.ctx);s.run();
 assert.deepEqual(JSON.parse(JSON.stringify(s.calls)),[[true,'allremote']]);
}
const html=fs.readFileSync(path.join(__dirname,'FORGE_Studio_1.0.html'),'utf8');
assert.equal(html.split(helper).length-1,1);
assert.equal(html.split(fs.readFileSync(path.join(__dirname,'advanced-sync.js'),'utf8')).length-1,1);
assert.deepEqual(fs.readFileSync(path.join(__dirname,'FORGE_Studio_1.0.html')),fs.readFileSync(path.join(__dirname,'AppleRuntime/Resources/FORGE.html')));
console.log('PASS confirmed choices wait for active refresh; changed/cleared conflicts require renewed review; web/Apple source parity');

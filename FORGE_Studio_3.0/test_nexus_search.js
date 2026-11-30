'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const N=require('./nexus-engine.js');

// Release 3.0 behavior is the oracle, including Unicode, ties and slice limits.
function legacy(s,ix,q,kind='',limit=60){
 const ts=String(q).normalize('NFKC').toLocaleLowerCase('de').split(/[^\p{L}\p{N}]+/u).filter(Boolean).slice(0,20);
 if(!ts.length)return [];
 const out=[];
 for(const n of [...N.catalog(s),...ix.nodes.values()]){
  if(n.kind==='missing'||kind&&n.kind!==kind)continue;
  const a=String(n.title||'').normalize('NFKC').toLocaleLowerCase('de'),b=String(n.text||'').normalize('NFKC').toLocaleLowerCase('de');
  if(ts.every(t=>a.includes(t)||b.includes(t)))out.push({...n,score:ts.reduce((k,t)=>k+(a.includes(t)?5:0)+(b.includes(t)?1:0),0)});
 }
 return out.sort((a,b)=>b.score-a.score||String(a.title).localeCompare(String(b.title))||a.id.localeCompare(b.id)).slice(0,limit);
}
const s={apps:[{id:'a',name:'Nord Äpfel',tables:[{id:'t',name:'Fristen',fields:[{name:'Termin'}]}]}],views:[],dashboards:[]};
const kinds=['record','wiki','document','version','missing'];
const titles=['ÄPFEL','A\u0308pfel','Ｖｅｒｔｒａｇ','Vertrag','Frist','Gleich','Straße'];
const ix={nodes:new Map(Array.from({length:240},(_,i)=>['n'+i,{id:'n'+i,kind:kinds[i%5],title:titles[i%7],text:i%3?'Projekt Frist Äpfel':'Andere Notiz',recordId:'r'+i}]))};
for(const node of ix.nodes.values())Object.freeze(node);
const before=JSON.stringify([s,[...ix.nodes]]),prepared=N.prepare(s,ix);
for(const q of ['', '!!!','Äpfel','A\u0308pfel','vertrag','Ｖｅｒｔｒａｇ','projekt frist','straße','fristen termin','Gleich','kein Treffer',Array(25).fill('frist').join(' ')])
 for(const kind of ['',...kinds,'table','app','module','unknown'])
  for(const limit of [0,1,5,60,500,-1,2.5]){
   const expected=legacy(s,ix,q,kind,limit);
   assert.deepEqual(N.searchPrepared(prepared,q,kind,limit),expected);
   assert.deepEqual(N.search(s,ix,q,kind,limit),expected);
  }
assert.equal(JSON.stringify([s,[...ix.nodes]]),before);
const original=String.prototype.normalize;let normalizations=0;
try{
 String.prototype.normalize=function(...args){normalizations++;return original.apply(this,args)};
 for(let i=0;i<5;i++)N.searchPrepared(prepared,'Projekt');
}finally{String.prototype.normalize=original}
assert.equal(normalizations,5,'Repeated searches should normalize only their queries');
const hit=N.searchPrepared(prepared,'Projekt')[0];hit.title='External edit';
assert.notEqual(N.searchPrepared(prepared,'Projekt')[0].title,'External edit');

// Run the real UI cache function without browser storage or a model service.
let state={apps:[],nodes:new Map([['wiki:x',{id:'wiki:x',kind:'wiki',title:'Alt',text:''}]])},builds=0;
const context=vm.createContext({ForgeNexus:N,ForgeMind:{index:s=>{builds++;return {nodes:s.nodes}}},S:()=>state,document:{addEventListener(){}}});
vm.runInContext(fs.readFileSync(require.resolve('./nexus-ui.js'),'utf8'),context);
const first=vm.runInContext('nxIndex()',context);
assert.equal(vm.runInContext('nxIndex()',context),first);assert.equal(builds,1);
state={apps:[],nodes:new Map([['wiki:y',{id:'wiki:y',kind:'wiki',title:'Neu',text:''}]])};
const next=vm.runInContext('nxIndex()',context);
assert.notEqual(next,first);assert.equal(builds,2);
assert.equal(N.searchPrepared(next,'Alt','wiki').length,0);assert.equal(N.searchPrepared(next,'Neu','wiki')[0].id,'wiki:y');
state={apps:[],nodes:new Map()};
const goodIndexer=context.ForgeMind.index;
context.ForgeMind.index=()=>{throw Error('Index failure')};
assert.throws(()=>vm.runInContext('nxIndex()',context),/Index failure/);
context.ForgeMind.index=goodIndexer;
assert.notEqual(vm.runInContext('nxIndex()',context),next,'Failed builds must not mark the new state as cached');

// Both shipped runtimes must contain the current reference sources exactly once.
const path=require('node:path'),root=__dirname;
const html=fs.readFileSync(path.join(root,'FORGE_Studio_1.0.html'),'utf8');
for(const file of ['nexus-engine.js','nexus-ui.js']){
 const source=fs.readFileSync(path.join(root,file),'utf8');
 assert.equal(html.split(source).length-1,1,file+' is not synchronized');
}
assert.deepEqual(fs.readFileSync(path.join(root,'FORGE_Studio_1.0.html')),fs.readFileSync(path.join(root,'AppleRuntime/Resources/FORGE.html')));
console.log('PASS cached search: legacy equivalence, Unicode, ranking, filters, limits, no source mutation, one normalization/query, UI cache invalidation/retry, embedded web/Apple parity');

'use strict';
// node benchmark_search.js [path/to/original/nexus-engine.js]
const {performance}=require('node:perf_hooks'),path=require('node:path');
const N=require('./nexus-engine.js'),baseline=process.argv[2]?require(path.resolve(process.argv[2])):N;
const state={apps:[]};
const index={nodes:new Map(Array.from({length:10000},(_,i)=>['record:'+i,{
 id:'record:'+i,kind:'record',title:'Projekt Äpfel '+i,
 text:('Aufgaben, Verträge und wichtige Fristen. ').repeat(12)+(i%2?'Priorität Rot':'Priorität Gelb')
}]))};
const start=performance.now(),prepared=N.prepare(state,index),prepareMs=performance.now()-start;
const queries=['Projekt','Fristen','Priorität Rot','Äpfel','keine Treffer'];
function measure(search){
 for(const q of queries)search(q);
 const times=[];
 for(let i=0;i<25;i++){const t=performance.now();search(queries[i%queries.length]);times.push(performance.now()-t)}
 return times.sort((a,b)=>a-b)[Math.floor(times.length/2)];
}
for(const q of queries)require('node:assert/strict').deepEqual(N.searchPrepared(prepared,q),baseline.search(state,index,q));
console.log(JSON.stringify({records:10000,queries:25,prepare_ms:+prepareMs.toFixed(2),baseline_median_ms:+measure(q=>baseline.search(state,index,q)).toFixed(2),prepared_median_ms:+measure(q=>N.searchPrepared(prepared,q)).toFixed(2)}));

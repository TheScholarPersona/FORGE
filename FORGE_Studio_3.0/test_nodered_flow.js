// Structural and syntax checks; not a deployed Node-RED runtime test.
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const f=JSON.parse(fs.readFileSync('NodeRED_Beispielflows.json','utf8'));
const ids=new Set(f.map(n=>n.id));assert.equal(ids.size,f.length);
for(const n of f){for(const id of (n.wires||[]).flat())assert(ids.has(id));if(n.type==='function')new vm.Script('(function(msg,env,node){'+n.func+'})')}
console.log('PASS example flow structure, wiring and Function node JS syntax (not deployed)');

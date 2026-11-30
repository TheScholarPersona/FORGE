// Three-way merge, independent of UI and storage. Missing keys represent deletions.
const cloneSync=x=>x===undefined?undefined:structuredClone(x);
function syncEqual(a,b){if(a===b)return true;if(a===undefined||b===undefined||a===null||b===null||typeof a!==typeof b)return false;if(typeof a!=='object')return false;if(Array.isArray(a)!==Array.isArray(b))return false;const ak=Object.keys(a),bk=Object.keys(b);return ak.length===bk.length&&ak.every(k=>Object.hasOwn(b,k)&&syncEqual(a[k],b[k]));}
function syncContent(s){if(s===null)return null;const c=structuredClone(s);delete c.revision;delete c.updatedAt;for(const a of c.apps)for(const t of a.tables)for(const r of t.records)delete r.updatedAt;return c;}
function mergeWorkspace(base,local,remote,prefer=null){
 const conflicts=[];const plain=x=>x!==null&&typeof x==='object'&&!Array.isArray(x);const ids=x=>Array.isArray(x)&&x.every(y=>plain(y)&&typeof y.id==='string');
 const fail=(p,b,l,r)=>{const choice=Array.isArray(prefer)?prefer[conflicts.length]:prefer;conflicts.push({path:p,base:cloneSync(b),local:cloneSync(l),remote:cloneSync(r)});return cloneSync(choice==='remote'?r:l)};
 function m(b,l,r,p){
  if(syncEqual(l,r))return cloneSync(l);if(syncEqual(b,l))return cloneSync(r);if(syncEqual(b,r))return cloneSync(l);
  if(plain(b)&&plain(l)&&plain(r)){
   const out=Object.create(null);
   // Concurrent schema and record edits need review; don't silently lose fields/values.
   if(Array.isArray(b.fields)&&Array.isArray(b.records)&&((!syncEqual(b.fields,l.fields)&&!syncEqual(b.records,r.records))||(!syncEqual(b.fields,r.fields)&&!syncEqual(b.records,l.records))))return fail(p,b,l,r);
   for(const k of [...new Set([...Object.keys(b),...Object.keys(l),...Object.keys(r)])].sort()){
    if(k==='updatedAt'){out[k]=[l[k],r[k]].filter(x=>typeof x==='string').sort().at(-1)||b[k];continue;}
    const v=m(Object.hasOwn(b,k)?b[k]:undefined,Object.hasOwn(l,k)?l[k]:undefined,Object.hasOwn(r,k)?r[k]:undefined,p+'/'+k);if(v!==undefined)out[k]=v;
   }return out;
  }
  if(ids(b)&&ids(l)&&ids(r)){
   const bm=new Map(b.map(x=>[x.id,x])),lm=new Map(l.map(x=>[x.id,x])),rm=new Map(r.map(x=>[x.id,x]));
   const common=b.map(x=>x.id).filter(k=>lm.has(k)&&rm.has(k));const lo=l.map(x=>x.id).filter(k=>common.includes(k)),ro=r.map(x=>x.id).filter(k=>common.includes(k));
   const lc=!syncEqual(common,lo),rc=!syncEqual(common,ro);if(lc&&rc&&!syncEqual(lo,ro))return fail(p+' [Reihenfolge]',b,l,r);
   const order=[...(lc?l:r).map(x=>x.id),...l.map(x=>x.id),...r.map(x=>x.id)];return [...new Set(order)].map(k=>m(bm.get(k),lm.get(k),rm.get(k),p+'/'+((lm.get(k)?.name||rm.get(k)?.name||k)+' ['+k+']'))).filter(x=>x!==undefined);
  }
  return fail(p,b,l,r);
 }
 if(base===null){if(remote===null)return {merged:cloneSync(local),conflicts};if(syncEqual(syncContent(local),syncContent(remote)))return {merged:cloneSync(remote),conflicts};return {merged:fail('Workspace (Ersteinrichtung)',base,local,remote),conflicts};}
 if(remote===null||remote.revision<base.revision)return {merged:fail('Server zurückgesetzt / ältere Revision',base,local,remote),conflicts};
 const b=cloneSync(base),l=cloneSync(local),r=cloneSync(remote);delete b.revision;delete l.revision;delete r.revision;const merged=m(b,l,r,'Workspace');merged.revision=remote.revision;return {merged,conflicts};
}

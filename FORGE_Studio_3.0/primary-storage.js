/* FORGE 2.1: IndexedDB primary snapshot storage. No dependency or network access. */
'use strict';
const ForgePrimary=(()=>{
 const DB='forge-primary-v1', STORE='workspaces';
 function openDB(){return new Promise((resolve,reject)=>{
  let done=false;const req=indexedDB.open(DB,1),timer=setTimeout(()=>fail(Error('IndexedDB-Öffnung: Zeitüberschreitung')),8000);
  function fail(e){if(!done){done=true;clearTimeout(timer);reject(e)}}
  req.onupgradeneeded=()=>{if(!req.result.objectStoreNames.contains(STORE))req.result.createObjectStore(STORE,{keyPath:'key'})};
  req.onblocked=()=>fail(Error('IndexedDB durch anderes Fenster blockiert'));
  req.onerror=()=>fail(req.error||Error('IndexedDB nicht verfügbar'));
  req.onsuccess=()=>{if(done){req.result.close();return}done=true;clearTimeout(timer);resolve(req.result)};
 })}
 function transaction(db,mode,work){return new Promise((resolve,reject)=>{
  let tx,result,problem;try{try{tx=db.transaction(STORE,mode,mode==='readwrite'?{durability:'strict'}:undefined)}catch{tx=db.transaction(STORE,mode)}}catch(e){reject(e);return}
  const timer=setTimeout(()=>{problem=Error('IndexedDB-Transaktion: Zeitüberschreitung');try{tx.abort()}catch{}},15000);
  const abort=e=>{problem=e;try{tx.abort()}catch{}};
  tx.oncomplete=()=>{clearTimeout(timer);resolve(result)};tx.onabort=()=>{clearTimeout(timer);reject(problem||tx.error||Error('IndexedDB-Transaktion abgebrochen'))};
  try{work(tx.objectStore(STORE),v=>result=v,abort)}catch(e){abort(e)};
 })}
 const same=(a,b)=>a===undefined||b===undefined?a===b:a.key===b.key&&a.rev===b.rev&&a.raw===b.raw;
 function validRow(r,key){if(!r||r.key!==key||!Number.isSafeInteger(r.rev)||r.rev<0||!(r.raw===null||typeof r.raw==='string'))throw Error('Ungültiger IndexedDB-Speicherstand: '+key);return r}
 async function backend(){if(typeof ForgeNative!=='undefined'&&ForgeNative.active())return ForgeNative.backend();const db=await openDB();return {
  get(key){return transaction(db,'readonly',(s,ok)=>{const r=s.get(key);r.onsuccess=()=>ok(r.result)})},
  cas(key,expected,next){return transaction(db,'readwrite',(s,ok,abort)=>{const r=s.get(key);r.onsuccess=()=>{try{if(!same(r.result,expected))throw Error('Anderes Fenster oder Speicherstand geändert. Arbeitsstand exportieren und neu laden.');s.put(next);ok(next)}catch(e){abort(e)}}})},
  getMany(keys){return transaction(db,'readonly',(s,ok)=>{const rows=[];let i=0;function step(){if(i===keys.length){ok(rows);return}const r=s.get(keys[i++]);r.onsuccess=()=>{rows.push(r.result);step()}}step()})},
  casMany(changes){return transaction(db,'readwrite',(s,ok,abort)=>{let i=0;function step(){if(i===changes.length){ok(true);return}const c=changes[i++],r=s.get(c.key);r.onsuccess=()=>{try{if(!same(r.result,c.expected))throw Error('Anderes Fenster oder Speicherstand geändert.');if(c.next!==undefined)s.put(c.next);step()}catch(e){abort(e)}}}step()})},
  close(){db.close()},onVersionChange(fn){db.onversionchange=()=>{db.close();fn()}}
 }}
 class PrimaryStore{
  constructor(io,legacy,notify=()=>{}){this.io=io;this.legacy=legacy;this.notify=notify;this.primary=true;this.rows=new Map();this.cache=new Map();this.pending=0;this.fault=null;this.tail=Promise.resolve();this.migrated=0;this.markerWarnings=[];io.onVersionChange?.(()=>this.fail(Error('IndexedDB-Version geändert. Arbeitsstand sichern und neu laden.')))}
  marker(key){return 'forge.primary.migrated:'+key}
  async init(keys,validate){for(const key of keys){let r=await this.io.get(key);if(r===undefined){if(this.legacy.getItem(this.marker(key)))throw Error('Primärspeicher fehlt trotz Migrationsmarkierung. Kein automatischer Rückgriff auf veraltete Daten.');const raw=this.legacy.getItem(key);if(raw!==null)validate(key,raw);try{r=await this.io.cas(key,undefined,{key,rev:0,raw});if(raw!==null)this.migrated++}catch(e){r=await this.io.get(key);if(r===undefined)throw e}}this.cache.set(key,r?.raw??null);validRow(r,key);if(r.raw!==null)validate(key,r.raw);this.rows.set(key,r);try{this.legacy.setItem(this.marker(key),'1')}catch{this.markerWarnings.push(key)}}return this}
  getItem(key){if(!this.cache.has(key))throw Error('Speicherschlüssel nicht initialisiert: '+key);return this.cache.get(key)}
  assertWritable(){if(this.fault)throw Error('Speichern gesperrt: '+this.fault.message+' JSON sichern und neu laden.')}
  fail(e){if(!this.fault)this.fault=e instanceof Error?e:Error(String(e));this.notify(this)}
  setItem(key,raw){this.assertWritable();if(!this.cache.has(key)||typeof raw!=='string')throw Error('Ungültiger Speicherschreibzugriff');if(this.cache.get(key)===raw)return;this.cache.set(key,raw);this.pending++;this.notify(this);
   this.tail=this.tail.then(async()=>{this.assertWritable();const prev=this.rows.get(key);const next={key,rev:prev.rev+1,raw};validRow(next,key);await this.io.cas(key,prev,next);this.rows.set(key,next)}).catch(e=>{this.fail(e)}).finally(()=>{this.pending--;this.notify(this)});
  }
  async flush(){while(this.pending){const p=this.tail;await p}this.assertWritable()}
  async check(){for(;;){await this.flush();let again=false;for(const [key,row] of this.rows){let actual;try{actual=await this.io.get(key)}catch(e){this.fail(e);throw e}if(this.pending||!same(this.rows.get(key),row)){again=true;break}if(!same(actual,row)){const e=Error('Ein anderes Fenster hat IndexedDB geändert. Arbeitsstand exportieren und neu laden.');this.fail(e);throw e}}if(!again&&!this.pending){this.assertWritable();return}}}
  exportRaw(){return Object.fromEntries(this.cache)}
 }
 return {backend,PrimaryStore,DB,STORE};
})();
if(typeof module!=='undefined'&&module.exports)module.exports=ForgePrimary;

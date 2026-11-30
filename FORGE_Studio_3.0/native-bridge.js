/* FORGE 2.8 – optional native primary-row transport. No bridge in normal browser. */
globalThis.FORGE_NATIVE_RUNTIME_VERSION=1;
const ForgeNative=(()=>{
 const handler=()=>globalThis.webkit?.messageHandlers?.forgeNative;
 const active=()=>globalThis.FORGE_NATIVE_HOST===1;
 async function call(op){if(!active()||!handler())throw Error('Native Bridge nicht erreichbar');return await handler().postMessage(op)}
 async function backend(){if(await call({op:'hello'})!==1)throw Error('Native Bridge inkompatibel');return {
  async get(key){return (await call({op:'getMany',keys:[key]}))[0]??undefined},
  async getMany(keys){return (await call({op:'getMany',keys})).map(r=>r??undefined)},
  async cas(key,expected,next){await call({op:'casMany',changes:[{key,expected:expected??null,next}]});return next},
  async casMany(changes){await call({op:'casMany',changes:changes.map(c=>({key:c.key,expected:c.expected??null,next:c.next??null}))});return true},
  close(){},onVersionChange(){}
 }}
 let exporting=false;
 const hex=bytes=>Array.from(bytes,x=>x.toString(16).padStart(2,'0')).join('');
 async function exportFile(name,content,mime,options={}){
  if(exporting)throw Error('Ein Export wird bereits übertragen');
  exporting=true;let id;
  const check=()=>{if(options.signal?.aborted)throw Error('Export abgebrochen')};
  const base64=bytes=>{const parts=[];for(let i=0;i<bytes.length;i+=16384)parts.push(String.fromCharCode(...bytes.subarray(i,i+16384)));return btoa(parts.join(''))};
  try{
   check();const blob=content instanceof Blob?content:new Blob([content],{type:mime});let info;
   try{info=await call({op:'exportInfo'})}catch{
    if(blob.size>32*1024*1024)throw Error('Für große Exporte ist die aktualisierte native App erforderlich');
    check();const bytes=new Uint8Array(await blob.arrayBuffer());check();return await call({op:'export',name:String(name),data:base64(bytes)});
   }
   if(info?.protocol!==1||!Number.isInteger(info.chunkBytes)||info.chunkBytes<1||info.chunkBytes>1024*1024||!Number.isInteger(info.maxBytes)||info.maxBytes<0||info.maxBytes>256*1024*1024)throw Error('Native Export-Schnittstelle inkompatibel');
   if(blob.size>info.maxBytes)throw Error('Nativer Export maximal '+Math.floor(info.maxBytes/1048576)+' MiB');
   if(!globalThis.crypto?.subtle)throw Error('WebCrypto für Exportprüfung erforderlich');
   check();const begun=await call({op:'exportBegin',name:String(name),size:blob.size});
   if(typeof begun?.id!=='string'||!begun.id)throw Error('Ungültige Exportkennung');id=begun.id;
   const hashes=[];
   for(let offset=0;offset<blob.size;offset+=info.chunkBytes){
    check();const bytes=new Uint8Array(await blob.slice(offset,offset+info.chunkBytes).arrayBuffer());
    const digest=new Uint8Array(await crypto.subtle.digest('SHA-256',bytes));hashes.push(digest);
    check();const ack=await call({op:'exportPart',id,offset,data:base64(bytes),sha256:hex(digest)});
    if(ack?.received!==offset+bytes.length||ack?.total!==blob.size)throw Error('Ungültige Exportbestätigung');
   }
   check();const manifest=new Uint8Array(hashes.length*32);hashes.forEach((hash,i)=>manifest.set(hash,i*32));
   const partsDigest=hex(new Uint8Array(await crypto.subtle.digest('SHA-256',manifest)));
   check();const result=await call({op:'exportFinish',id,partsDigest});check();
   if(result?.size!==blob.size||typeof result.sha256!=='string'||!/^[0-9a-f]{64}$/.test(result.sha256))throw Error('Ungültiger Exportabschluss');
   id=null;return true;
  }catch(error){if(id)try{await call({op:'exportCancel',id})}catch{}throw error}
  finally{exporting=false}
 }

 return {active,backend,exportFile,exporting:()=>exporting};
})();
if(typeof module!=='undefined'&&module.exports)module.exports=ForgeNative;

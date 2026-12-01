async function requestSync(path,options={}){const controller=new AbortController();const timer=setTimeout(()=>controller.abort(),6500);try{return await fetch(path,{...options,cache:'no-store',signal:controller.signal});}finally{clearTimeout(timer)}}
let refreshing=false;
async function refreshServer(manual=false,prefer=null){if(securityBusy)return;
 if(!serverMode||refreshing||document.hidden)return;if(editing()){if(manual)toast('Bitte zuerst das offene Formular schließen oder speichern.',true);return;}
 const a=repo.adapter;refreshing=true;
 try{
  if(forgeStore.primary)await forgeStore.check();a.assertCurrent();const delta=deltaEnabled();let transport=null,remote,uploaded=false;
  if(a.envelope.outbox){if(!delta)throw Error('Ausstehender Delta-Batch benötigt FORGE 2.3. Kein Altserver-Abgleich.');a.busy=true;document.querySelector('.shell').inert=true;try{const ok=await deltaPost(a,prefer);if(ok){render();if(manual)toast('Änderungsbeleg bestätigt');}return;}finally{a.busy=false;}}
  if(delta){transport=await deltaPull(a);remote=transport.remote;deltaStats.last=transport.kind==='delta'?transport.changes+' Revision(en) als Delta':'Vollständiger Snapshot';}
  else{const res=await requestSync('/api/workspace');if(!res.ok)throw Error('Server antwortet mit '+res.status);const raw=await res.text();remote=raw?validateSnapshot(JSON.parse(raw)):null;}a.online=true;
  if(editing())return;if(forgeStore.primary)await forgeStore.check();if(editing())return;
  const local=structuredClone(S()),base=a.envelope.base;
  if(remote&&syncEqual(base,remote)&&syncEqual(local,remote)){if(delta&&(!syncEqual(a.envelope.cursor,transport.cursor)||!a.envelope.device)){await deltaDurable(a,remote,remote,{cursor:transport.cursor,device:syncDevice(a)});}a.conflict=null;a.message='Server erreichbar · Revision '+remote.revision;if(delta)try{await deltaRegister(a)}catch{}return;}
  if(delta&&transport.reset&&!syncEqual(base,remote)&&!(a.resetConsent&&syncEqual(a.resetConsent.base,base)&&syncEqual(a.resetConsent.remote,remote))){const prior=a.conflict;if(!['alllocal','allremote'].includes(prefer)||!prior?.reset||!syncEqual(prior.local,local)||!syncEqual(prior.remote,remote)){a.conflict={remote,local,reset:true,invalid:true,conflicts:[{path:'Journalhistorie nicht nachweisbar · Serverstand und lokale Basis prüfen',base,local,remote}]};a.message='Journal-Cursor nicht mehr gültig. Beide Stände sichern und bewusst wählen.';return;}}
  let result=mergeWorkspace(base,local,remote,prefer);
  if(prefer&&(!a.conflict||!syncEqual(a.conflict.remote,remote)||!syncEqual(a.conflict.local,local))){a.conflict=null;prefer=null;result=mergeWorkspace(base,local,remote);}
  if(result.conflicts.length&&(!prefer||Array.isArray(prefer)&&prefer.length!==result.conflicts.length)){a.conflict={remote,local,conflicts:result.conflicts};a.message='Konflikt: '+result.conflicts.length+' Stellen. Kein automatisches Überschreiben.';if(manual)toast(a.message,true);return;}
  let merged=prefer==='alllocal'?local:prefer==='allremote'?remote:result.merged;if(!merged)throw Error('Server ist leer. Lokale Daten exportieren und bewusst neu importieren.');
  // An invalid combination (e.g. a removed relation target) must never reach SQLite.
  try{validateSnapshot(merged);const invalid=s=>{const ts=new Map(s?.apps.flatMap(a=>a.tables.map(t=>[t.id,t]))||[]);const bad=new Set();for(const t of ts.values())for(const f of t.fields)for(const rec of t.records){const v=rec.values[f.id];if(v===null||v===undefined||v==='')continue;if(f.type==='relation'&&!ts.get(f.target)?.records.some(r=>r.id===v)||f.type==='select'&&!f.options.includes(v))bad.add(JSON.stringify([t.id,f.id,rec.id,v]));}return bad;};const known=new Set([...invalid(local),...invalid(remote)]);if([...invalid(merged)].some(x=>!known.has(x)))throw Error('Zusammenführung erzeugt ungültige Verknüpfung oder Auswahl');}catch(e){a.conflict={remote,local,invalid:true,conflicts:[{path:'Datenmodell: '+e.message,local,remote}]};a.message='Zusammenführung ungültig. Beide Versionen sichern und manuell bereinigen.';return;}
  a.busy=true;document.querySelector('.shell').inert=true;paintSync();
  if(delta&&(!remote||!syncEqual(syncContent(merged),syncContent(remote)))){
   const device=syncDevice(a);const request={device:device.id,name:device.name,changeId:syncUUID(),stream:transport.cursor.stream,token:transport.cursor.token,baseRevision:remote?.revision??null,patch:ForgeDelta.diff(transport.raw,merged)};
   await deltaDurable(a,base,local,{device,outbox:{request,remoteAtSend:structuredClone(transport.raw),localAtSend:local}});if(!await deltaPost(a))return;uploaded=true;merged=S();
  }else if(!remote||!syncEqual(syncContent(merged),syncContent(remote))){
   const post=await requestSync('/api/workspace',{method:'POST',headers:{'Content-Type':'application/json','X-Forge-Write':'1'},body:JSON.stringify({baseRevision:remote?.revision??null,workspace:merged})});
   if(post.status===409){a.message='Server wurde zwischenzeitlich geändert; neuer Versuch folgt.';return;}
   if(!post.ok)throw Error('Speichern am Server fehlgeschlagen ('+post.status+')');merged.revision=(await post.json()).revision;
  }else merged=remote;
  // Persist before acknowledging. A failed cache write leaves the pending work recoverable.
  if(delta){if(!uploaded)await deltaDurable(a,merged,merged,{cursor:transport.cursor,device:syncDevice(a),outbox:null});}else{a.persist(merged,merged);if(forgeStore.primary)await forgeStore.flush();}repo.state=merged;repo.persisted=true;repo.warning='';a.conflict=null;a.resetConsent=null;a.message='Server erreichbar · Revision '+merged.revision;
  if(ui.app&&!app())navigate('home');else if(ui.table&&!table())navigate('app',ui.app);else if(!syncEqual(local,merged))render();if(manual)toast('Daten abgeglichen');
 }catch(e){a.online=false;a.message=e.name==='AbortError'?'Zeitüberschreitung – lokale Änderungen bleiben erhalten.':e.message;if(manual)toast(a.message,true);}
 finally{a.busy=false;document.querySelector('.shell').inert=false;refreshing=false;paintSync();}
}
function oldConflictDialog(){const a=repo.adapter,c=a.conflict;if(!c)return toast('Keine offenen Konflikte.');const brief=x=>x===undefined?'(gelöscht)':JSON.stringify(x,null,2);dialog('Synchronisationskonflikte',`<div class="notice">Keine Version wurde überschrieben. Die Auswahl gilt für alle unten aufgeführten Konfliktstellen, nicht für konfliktfreie Änderungen. Sichere beide Versionen vorher.</div>${c.conflicts.slice(0,30).map(x=>`<details><summary>${esc(x.path)}</summary><p>Dieses Gerät</p><pre style="white-space:pre-wrap;overflow-wrap:anywhere">${esc(brief(x.local).slice(0,2000))}</pre><p>Server</p><pre style="white-space:pre-wrap;overflow-wrap:anywhere">${esc(brief(x.remote).slice(0,2000))}</pre></details>`).join('')}${c.conflicts.length>30?'<p>Weitere Konflikte stehen im Konflikt-Export.</p>':''}${btn('conflictexport','Beide Versionen & Konflikte sichern','download','primary')}${btn('preferlocal','Lokale Konfliktwerte übernehmen','check')}${btn('preferremote','Server-Konfliktwerte übernehmen','check')}${c.invalid?`<p>Falls die kombinierte Struktur nicht gültig ist, kann nach Sicherung beider Versionen ein vollständiger Stand gewählt werden.</p>${btn('alllocal','Gesamten lokalen Stand übernehmen','alert','danger')}${btn('allremote','Gesamten Serverstand übernehmen','alert','danger')}`:''}`,null,'',true);}
function conflictExport(){const a=repo.adapter;download('FORGE_Konflikt_'+Date.now()+'.json',JSON.stringify({base:a.conflict?.ack?a.envelope.outbox?.localAtSend:a.envelope.base,local:S(),remote:a.conflict?.remote,conflicts:a.conflict?.conflicts,outbox:a.envelope.outbox},null,2),'application/json');}
// Keep the confirmed choice until an in-flight refresh finishes. Never reuse it
// against a different local/remote conflict snapshot.
function requestConflictResolution(prefer,expected=repo.adapter.conflict){
 expected=expected?{local:structuredClone(expected.local),remote:structuredClone(expected.remote)}:null;
 const choice=Array.isArray(prefer)?[...prefer]:prefer;
 function attempt(){
  if(refreshing||repo.adapter.busy){setTimeout(attempt,100);return}
  const current=repo.adapter.conflict;
  if(!expected||!current||!syncEqual(current.local,expected.local)||!syncEqual(current.remote,expected.remote)){
   toast('Der Konfliktstand hat sich geändert. Bitte die Konflikte erneut prüfen.',true);return;
  }
  refreshServer(true,choice);
 }
 setTimeout(attempt,0);
}
function resolveConflict(prefer){if(!confirm((prefer.startsWith('all')?'ACHTUNG: Gesamten Workspace durch '+(prefer==='alllocal'?'lokalen':'Server-')+' Stand ersetzen? Auch konfliktfreie Änderungen der anderen Version können verloren gehen.':'Konfliktstellen mit '+(prefer==='local'?'lokalen':'Server-')+' Werten auflösen? Die jeweils andere Variante kann dabei verworfen werden.')+' Bitte vorher beide Versionen sichern.'))return;const expected=repo.adapter.conflict;closeDialog();requestConflictResolution(prefer,expected);}

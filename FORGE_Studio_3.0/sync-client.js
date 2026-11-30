// Durable local envelope: last acknowledged base + current working copy, one atomic storage write.
class OfflineServerAdapter{
 constructor(){this.kind='server';this.key='forge.shared.offline.v4';this.envelope=null;this.online=false;this.conflict=null;this.message='Noch nicht abgeglichen';this.busy=false;}
 load(){const raw=localStorage.getItem(this.key);if(raw){const e=JSON.parse(raw);if(e.version!==1||!e.local)throw Error('Lokale Kopie beschädigt');validateSnapshot(e.local);if(e.base)validateSnapshot(e.base);this.envelope=e;this.lastRaw=raw;return JSON.stringify(e.local);}
 // First connection only. Never seed an offline client with unrelated sample data.
 const x=new XMLHttpRequest();x.open('GET','/api/workspace',false);x.send();if(x.status!==200)throw Error('Erste Verbindung zum Server erforderlich');this.online=true;const base=x.responseText?validateSnapshot(JSON.parse(x.responseText)):null;this.envelope={version:1,base,local:base};if(base){this.persist(base,base);return JSON.stringify(base);}return null;}
 assertCurrent(){const raw=localStorage.getItem(this.key);if(this.lastRaw!==undefined&&raw!==this.lastRaw)throw Error('Ein anderes Fenster hat lokale Daten geändert. Bitte JSON sichern und Seite neu laden.');}
 persist(base,local){this.assertCurrent();const e={version:1,base:cloneSync(base),local:cloneSync(local)};const raw=JSON.stringify(e);localStorage.setItem(this.key,raw);this.lastRaw=raw;this.envelope=e;}
 save(s){if(this.busy)throw Error('Abgleich läuft – bitte erneut speichern.');this.persist(this.envelope.base,s);}
 pending(){return !this.envelope?.base||!syncEqual(syncContent(this.envelope.base),syncContent(this.envelope.local));}
}
function syncLabel(){const a=repo.adapter;if(a.conflict)return 'Konflikt · lokal gesichert';if(a.busy)return 'Abgleich läuft …';if(a.pending())return a.online?'Änderungen ausstehend':'Offline · lokal gesichert';return a.online?'Synchronisiert':'Offline · letzte Kopie';}
function paintSync(){if(!serverMode)return;const el=$('#syncStatus');if(el){el.textContent=syncLabel();el.title=repo.adapter.message;}const side=document.querySelector('.storage');if(side){side.textContent=syncLabel();side.title=repo.adapter.message;}if(ui.page==='settings'&&!editing())renderContent();}
function editing(){return !!$('#modals').children.length||(ui.tab==='form'&&ui.page==='app'&&table())||['INPUT','TEXTAREA','SELECT'].includes(document.activeElement?.tagName);}
async function requestSync(path,options={}){const controller=new AbortController();const timer=setTimeout(()=>controller.abort(),6500);try{return await fetch(path,{...options,cache:'no-store',signal:controller.signal});}finally{clearTimeout(timer)}}
let refreshing=false;
async function refreshServer(manual=false,prefer=null){
 if(!serverMode||refreshing||document.hidden)return;if(editing()){if(manual)toast('Bitte zuerst das offene Formular schließen oder speichern.',true);return;}
 const a=repo.adapter;refreshing=true;
 try{
  a.assertCurrent();const res=await requestSync('/api/workspace');if(!res.ok)throw Error('Server antwortet mit '+res.status);const raw=await res.text();const remote=raw?validateSnapshot(JSON.parse(raw)):null;a.online=true;
  if(editing())return;
  const local=structuredClone(S()),base=a.envelope.base;
  if(remote&&syncEqual(base,remote)&&syncEqual(local,remote)){a.conflict=null;a.message='Server erreichbar · Revision '+remote.revision;return;}
  let result=mergeWorkspace(base,local,remote,prefer);
  if(prefer&&(!a.conflict||!syncEqual(a.conflict.remote,remote)||!syncEqual(a.conflict.local,local))){a.conflict=null;prefer=null;result=mergeWorkspace(base,local,remote);}
  if(result.conflicts.length&&!prefer){a.conflict={remote,local,conflicts:result.conflicts};a.message='Konflikt: '+result.conflicts.length+' Stellen. Kein automatisches Überschreiben.';if(manual)toast(a.message,true);return;}
  let merged=prefer==='alllocal'?local:prefer==='allremote'?remote:result.merged;if(!merged)throw Error('Server ist leer. Lokale Daten exportieren und bewusst neu importieren.');
  // An invalid combination (e.g. a removed relation target) must never reach SQLite.
  try{validateSnapshot(merged);const invalid=s=>{const ts=new Map(s?.apps.flatMap(a=>a.tables.map(t=>[t.id,t]))||[]);const bad=new Set();for(const t of ts.values())for(const f of t.fields)for(const rec of t.records){const v=rec.values[f.id];if(v===null||v===undefined||v==='')continue;if(f.type==='relation'&&!ts.get(f.target)?.records.some(r=>r.id===v)||f.type==='select'&&!f.options.includes(v))bad.add(JSON.stringify([t.id,f.id,rec.id,v]));}return bad;};const known=new Set([...invalid(local),...invalid(remote)]);if([...invalid(merged)].some(x=>!known.has(x)))throw Error('Zusammenführung erzeugt ungültige Verknüpfung oder Auswahl');}catch(e){a.conflict={remote,local,invalid:true,conflicts:[{path:'Datenmodell: '+e.message,local,remote}]};a.message='Zusammenführung ungültig. Beide Versionen sichern und manuell bereinigen.';return;}
  a.busy=true;document.querySelector('.shell').inert=true;paintSync();
  if(!remote||!syncEqual(syncContent(merged),syncContent(remote))){
   const post=await requestSync('/api/workspace',{method:'POST',headers:{'Content-Type':'application/json','X-Forge-Write':'1'},body:JSON.stringify({baseRevision:remote?.revision??null,workspace:merged})});
   if(post.status===409){a.message='Server wurde zwischenzeitlich geändert; neuer Versuch folgt.';return;}
   if(!post.ok)throw Error('Speichern am Server fehlgeschlagen ('+post.status+')');merged.revision=(await post.json()).revision;
  }else merged=remote;
  // Persist before acknowledging. A failed cache write leaves the pending work recoverable.
  a.persist(merged,merged);repo.state=merged;repo.persisted=true;repo.warning='';a.conflict=null;a.message='Letzter Abgleich: '+new Date().toLocaleTimeString('de-DE');
  if(ui.app&&!app())navigate('home');else if(ui.table&&!table())navigate('app',ui.app);else if(!syncEqual(local,merged))render();if(manual)toast('Daten abgeglichen');
 }catch(e){a.online=false;a.message=e.name==='AbortError'?'Zeitüberschreitung – lokale Änderungen bleiben erhalten.':e.message;if(manual)toast(a.message,true);}
 finally{a.busy=false;document.querySelector('.shell').inert=false;refreshing=false;paintSync();}
}
function conflictDialog(){const a=repo.adapter,c=a.conflict;if(!c)return toast('Keine offenen Konflikte.');const brief=x=>x===undefined?'(gelöscht)':JSON.stringify(x,null,2);dialog('Synchronisationskonflikte',`<div class="notice">Keine Version wurde überschrieben. Die Auswahl gilt für alle unten aufgeführten Konfliktstellen, nicht für konfliktfreie Änderungen. Sichere beide Versionen vorher.</div>${c.conflicts.slice(0,30).map(x=>`<details><summary>${esc(x.path)}</summary><p>Dieses Gerät</p><pre style="white-space:pre-wrap;overflow-wrap:anywhere">${esc(brief(x.local).slice(0,2000))}</pre><p>Server</p><pre style="white-space:pre-wrap;overflow-wrap:anywhere">${esc(brief(x.remote).slice(0,2000))}</pre></details>`).join('')}${c.conflicts.length>30?'<p>Weitere Konflikte stehen im Konflikt-Export.</p>':''}${btn('conflictexport','Beide Versionen & Konflikte sichern','download','primary')}${btn('preferlocal','Lokale Konfliktwerte übernehmen','check')}${btn('preferremote','Server-Konfliktwerte übernehmen','check')}${c.invalid?`<p>Falls die kombinierte Struktur nicht gültig ist, kann nach Sicherung beider Versionen ein vollständiger Stand gewählt werden.</p>${btn('alllocal','Gesamten lokalen Stand übernehmen','alert','danger')}${btn('allremote','Gesamten Serverstand übernehmen','alert','danger')}`:''}`,null,'',true);}
function conflictExport(){const a=repo.adapter;download('FORGE_Konflikt_'+Date.now()+'.json',JSON.stringify({base:a.envelope.base,local:S(),remote:a.conflict?.remote,conflicts:a.conflict?.conflicts},null,2),'application/json');}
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

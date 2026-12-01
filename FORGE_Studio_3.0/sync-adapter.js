// Durable local envelope: last acknowledged base + current working copy, one atomic storage write.
class OfflineServerAdapter{
 constructor(){this.kind='server';this.key='forge.shared.offline.v4';this.envelope=null;this.online=false;this.conflict=null;this.message='Noch nicht abgeglichen';this.busy=false;}
 load(){const raw=forgeStore.getItem(this.key);if(raw){const e=JSON.parse(raw);if(e.version!==1||!e.local)throw Error('Lokale Kopie beschädigt');validateSnapshot(e.local);if(e.base)validateSnapshot(e.base);this.envelope=e;this.lastRaw=raw;return JSON.stringify(e.local);}
 // First connection only. Never seed an offline client with unrelated sample data.
 if(forgeStore.primary&&primaryFirst!==undefined){const base=primaryFirst;this.online=true;this.envelope={version:1,base,local:base};if(base){this.persist(base,base);return JSON.stringify(base)}return null;}const x=new XMLHttpRequest();x.open('GET','/api/workspace',false);x.send();if(x.status!==200)throw Error('Erste Verbindung zum Server erforderlich');this.online=true;const base=x.responseText?validateSnapshot(JSON.parse(x.responseText)):null;this.envelope={version:1,base,local:base};if(base){this.persist(base,base);return JSON.stringify(base);}return null;}
 assertCurrent(){const raw=forgeStore.getItem(this.key);if(this.lastRaw!==undefined&&raw!==this.lastRaw)throw Error('Ein anderes Fenster hat lokale Daten geändert. Bitte JSON sichern und Seite neu laden.');}
 persist(base,local,opts={}){this.assertCurrent();const e={version:1,base:cloneSync(base),local:cloneSync(local)};for(const k of ['cursor','outbox','device']){const v=Object.hasOwn(opts,k)?opts[k]:this.envelope?.[k];if(v!==undefined&&v!==null)e[k]=cloneSync(v)};const raw=JSON.stringify(e);forgeStore.setItem(this.key,raw);this.lastRaw=raw;this.envelope=e;}
 save(s){if(this.busy)throw Error('Abgleich läuft – bitte erneut speichern.');this.persist(this.envelope.base,s);}
 pending(){return !!this.envelope?.outbox||!this.envelope?.base||!syncEqual(syncContent(this.envelope.base),syncContent(this.envelope.local));}
}

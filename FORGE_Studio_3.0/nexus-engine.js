/* FORGE 3.0: local command-center projections, never mutate workspace. */
const ForgeNexus=(()=>{
 const modules=[['leadership','Executive Cockpit','Projektportfolio, Risiken und Entscheidungen','schema'],['aiopen','Personal Intelligence','Lokaler KI-Dialog und Quellenfreigabe','schema'],['mind','Knowledge Network','Wissensgraph, Wiki und semantische Suche','schema'],['agtopen','Agent Control Center','Agenten, Freigaben und Job-Warteschlange','schema'],['documents','Digital Vault','Dateien, Versionen und Dokumenttexte','form'],['factory','Application Factory','Automatisierungen, App-Generator und Exporte','box'],['dashboards','Dashboard Designer','Eigene Seiten und Kennzahlen','home'],['views','Universal Views','Tabelle, Kanban, Kalender und weitere Ansichten','table'],['graph','Beziehungsdesigner','Tabellen und Relationen','schema'],['knowledge','Knowledge Center','Datensatzsuche und KI-Handover','schema'],['settings','System & Security','Speicher, Sync, Backup und Sicherheit','settings'],['nxnode','Node-RED Orchestrierung','Flow Launcher und Integration Gateway','schema'],['nxmarket','Application Marketplace','Lokale Vorlagen und Modulimport','box'],['nxhealth','System Health Center','Integrität und Betriebsstatus','settings'],['nxonboard','Onboarding','Einrichtung und Wiederherstellung','check'],['nxstudio','Studio-Übersicht','Eigene Anwendungen und klassische Startseite','home']];
 const words=q=>String(q).normalize('NFKC').toLocaleLowerCase('de').split(/[^\p{L}\p{N}]+/u).filter(Boolean).slice(0,20);
 function catalog(s){const out=modules.map(([id,title,text])=>({kind:'module',id,title,text}));for(const a of s.apps){if(a.id==='forge:leadership:v1')continue;out.push({kind:'app',id:a.id,title:a.name,text:a.description||''});for(const t of a.tables)out.push({kind:'table',id:t.id,title:t.name,text:a.name+' '+t.fields.map(f=>f.name).join(' '),appId:a.id})}for(const d of s.dashboards||[])out.push({kind:'dashboard',id:d.id,title:d.name,text:d.description||''});for(const v of s.views||[])out.push({kind:'view',id:v.id,title:v.name,text:v.kind||''});return out}
 // Prepared data is transient and belongs to one immutable repository snapshot.
 // Keep normalization out of repeated queries; preserve original text in results.
 function prepare(s,ix){
  const normalize=x=>String(x||'').normalize('NFKC').toLocaleLowerCase('de');
  return [...catalog(s),...ix.nodes.values()].filter(n=>n.kind!=='missing')
   .map(n=>({node:{...n},title:normalize(n.title),text:normalize(n.text)}));
 }
 function searchPrepared(rows,q,kind='',limit=60){
  const ts=words(q);if(!ts.length)return [];
  const out=[];
  for(const {node:n,title,text} of rows){
   if(kind&&n.kind!==kind)continue;
   if(ts.every(t=>title.includes(t)||text.includes(t)))
    out.push({node:n,score:ts.reduce((k,t)=>k+(title.includes(t)?5:0)+(text.includes(t)?1:0),0)});
  }
  return out.sort((a,b)=>b.score-a.score||String(a.node.title).localeCompare(String(b.node.title))||a.node.id.localeCompare(b.node.id))
   .slice(0,limit).map(({node,score})=>({...node,score}));
 }
 // Compatibility entry point for callers that do not retain a prepared index.
 function search(s,ix,q,kind='',limit=60){return words(q).length?searchPrepared(prepare(s,ix),q,kind,limit):[]}

 function executive(d,today){const closed=x=>['Erledigt','Geschlossen'].includes(x.status),active=d.projects.filter(x=>x.phase!=='Abgeschlossen');const tasks=d.tasks.filter(x=>!closed(x)),risks=d.risks.filter(x=>!closed(x)),decisions=d.decisions.filter(x=>x.status!=='Entschieden'),attention=(d.attentionItems||[]).filter(x=>!closed(x));return {projects:active.length,red:active.filter(x=>x.health==='Rot').length,amber:active.filter(x=>x.health==='Gelb').length,overdue:tasks.filter(x=>x.due&&x.due<today).length,risks:risks.length,decisions:decisions.length,attention:attention.length,items:[...active.filter(x=>['Rot','Gelb'].includes(x.health)).map(x=>({id:x.id,title:x.name,label:'Projekt · '+x.health})),...tasks.filter(x=>x.due&&x.due<today).map(x=>({id:x.id,title:x.title,label:'Überfällig · '+x.due})),...attention.map(x=>({id:x.id,title:x.title,label:'Management Attention · '+(x.priority||'')})),...decisions.map(x=>({id:x.id,title:x.title,label:'Offene Entscheidung'}))].slice(0,12)}}
 return {modules,catalog,prepare,searchPrepared,search,executive};
})();
if(typeof module!=='undefined')module.exports=ForgeNexus;

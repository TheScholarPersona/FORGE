/* Local retrieval and exact source snapshots. No network here. */
const ForgeIntelligence=(()=>{
 const stop=new Set('der die das den dem des ein eine einer und oder ist sind wie was wer welche welcher welchen kann ich mir mit von für auf aus über bei nach zum zur the and for with how what why are can you my our about'.split(' '));
 const terms=s=>[...new Set(String(s).normalize('NFKC').toLocaleLowerCase('de').split(/[^\p{L}\p{N}]+/u).filter(w=>w.length>2&&!stop.has(w)))].slice(0,40);
 function rank(ix,q,mode='chat',lead='forge:leadership:v1'){
  const ts=terms(q),out=[];for(const n of ix.nodes.values()){
   if(n.kind==='missing'||mode==='executive'&&(n.kind!=='record'||n.appId!==lead)||mode==='summary'&&n.kind!=='version')continue;
   const title=n.title.normalize('NFKC').toLocaleLowerCase('de'),body=n.text.normalize('NFKC').toLocaleLowerCase('de');let score=ts.reduce((s,t)=>s+(title.includes(t)?5:0)+(body.includes(t)?1:0),0);
   if(score||!ts.length||mode==='executive'||mode==='summary')out.push({...n,score});
  }return out.sort((a,b)=>b.score-a.score||String(b.stamp||'').localeCompare(String(a.stamp||''))||a.id.localeCompare(b.id)).slice(0,100);
 }
 function snapshot(ix,ids){const out=[];let remaining=32000;for(const id of [...new Set(ids)].slice(0,12)){const n=ix.nodes.get(id);if(!n||n.kind==='missing'||remaining<=0)continue;const excerpt=n.text.slice(0,Math.min(6000,remaining));remaining-=excerpt.length;out.push({label:'S'+(out.length+1),ref:n.id,title:n.title,excerpt})}return out;}
 function citationInfo(answer,sources){const valid=new Map(sources.map(s=>[s.label,s]));const labels=[...new Set(Array.from(String(answer).matchAll(/\[(S\d+)\]/g),m=>m[1]))];return {known:labels.filter(l=>valid.has(l)).map(l=>valid.get(l)),unknown:labels.filter(l=>!valid.has(l))}}
 return {rank,snapshot,citationInfo};
})();if(typeof module!=='undefined'&&module.exports)module.exports=ForgeIntelligence;

#!/usr/bin/env python3
"""Opt-in Node-RED gateway for FORGE 1.0. Uses the original single-writer server."""
import copy, datetime, hashlib, tempfile, hmac, http.client, json, math, os, pathlib, re, secrets, uuid
from contextlib import closing
from urllib.parse import urlsplit, parse_qs
import FORGE_Server as core
ROOT=core.ROOT
CONFIG=ROOT/'nodered-config.json'
PROTECTED='forge:leadership:v1'
MAX_BODY=65536

def secret_file(name):
 p=ROOT/name
 try:
  fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
  with os.fdopen(fd,'w') as out:out.write(secrets.token_urlsafe(32)+'\n')
 except FileExistsError:pass
 p.chmod(0o600)
 token=p.read_text().strip()
 if len(token)<32 or not re.fullmatch(r'[A-Za-z0-9_-]+',token):raise ValueError('Invalid token file: '+name)
 return token

def load_config():
 x=json.loads(CONFIG.read_text()) if CONFIG.exists() else {'port':1880,'tables':{},'flows':{'ping':'/forge/ping'}}
 if not isinstance(x,dict) or set(x)-{'port','tables','flows'}:raise ValueError('Invalid config')
 port=x.get('port',1880);tables=x.get('tables',{});flows=x.get('flows',{})
 if type(port)!=int or not 1<=port<=65535 or not isinstance(tables,dict) or not isinstance(flows,dict):raise ValueError('Invalid config types')
 if any(not isinstance(k,str) or not k or v not in ('read','write') for k,v in tables.items()):raise ValueError('Invalid table permission')
 if any(not re.fullmatch(r'[A-Za-z0-9_-]{1,60}',k) or not isinstance(v,str) or not re.fullmatch(r'/forge/[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*',v) for k,v in flows.items()):raise ValueError('Invalid flow path: only /forge/... allowed')
 return {'port':port,'tables':tables,'flows':flows}

def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='milliseconds').replace('+00:00','Z')
def entries(state):return [(a,t) for a in state.get('apps',[]) for t in a['tables']]
def permission(a,t,cfg):
 p=cfg['tables'].get(t['id'])
 return 'read' if p and a['id']==PROTECTED else p

def info(a,t,cfg):
 return {'app':a['name'],'appId':a['id'],'name':t['name'],'id':t['id'],'access':permission(a,t,cfg),'protected':a['id']==PROTECTED,'fields':[{k:f[k] for k in ('id','name','type','required','options','target','resultType') if k in f} for f in t['fields']]}

def typed(f,v,tables):
 typ=f['type']
 if typ=='formula':raise ValueError('Formula field is read-only')
 if v is None or v=='':
  if f.get('required'):raise ValueError('Required field: '+f['name'])
  return v
 if typ in ('number','currency'):
  if type(v) not in (int,float) or not math.isfinite(v):raise ValueError('Numeric value required')
 elif typ=='boolean':
  if type(v) is not bool:raise ValueError('Boolean required')
 else:
  if not isinstance(v,str) or len(v)>50000:raise ValueError('String required / too long')
  if f.get('required') and not v.strip():raise ValueError('Required field: '+f['name'])
  if typ=='select' and v not in f['options']:raise ValueError('Unknown option')
  if typ=='date' and (not re.fullmatch(r'\d{4}-\d{2}-\d{2}',v) or datetime.date.fromisoformat(v).isoformat()!=v):raise ValueError('ISO date required')
  if typ=='email' and not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',v):raise ValueError('Invalid email')
  if typ=='url':
   u=urlsplit(v)
   if u.scheme not in ('http','https') or not u.hostname or u.username or u.password:raise ValueError('HTTP(S) URL required')
  if typ=='relation' and not any(r['id']==v for r in tables[f['target']]['records']):raise ValueError('Missing relation target')
 return v

def config_revision(cfg):return hashlib.sha256(json.dumps(cfg,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def save_config(cfg):
 fd,name=tempfile.mkstemp(prefix='.nodered-',dir=CONFIG.parent)
 try:
  with os.fdopen(fd,'w') as f:json.dump(cfg,f,ensure_ascii=False,indent=2);f.flush();os.fsync(f.fileno())
  os.chmod(name,0o600);os.replace(name,CONFIG)
 finally:
  if os.path.exists(name):os.unlink(name)
def document_allowed(d,state,cfg,write=False):
 # A multi-linked document is only visible if every link is live and granted.
 if not d['links']:return False
 ts={t['id']:(a,t) for a,t in entries(state)}
 for link in d['links']:
  pair=ts.get(link['tableId'])
  if not pair or not any(r['id']==link['recordId'] for r in pair[1]['records']):return False
  grant=permission(*pair,cfg)
  if not grant or (write and grant!='write'):return False
 return True
class Gateway(core.Handler):
 def security_status(self):
  result=super().security_status();cfg=load_config()
  with closing(core.connect()) as db:state=core.read(db) or {}
  result['permissions']={'revision':config_revision(cfg),'tables':[info(a,t,cfg) for a,t in entries(state)]}
  return result
 def save_permissions(self):
  if not self.safe(True):return
  try:
   x=self.payload();cfg=load_config()
   if set(x)!={'revision','tables'} or not isinstance(x['tables'],dict):raise ValueError('Invalid permissions')
   if x['revision']!=config_revision(cfg):return self.error(409,'Permission configuration changed')
   with closing(core.connect()) as db:state=core.read(db) or {}
   tables={t['id']:a for a,t in entries(state)}
   for k,v in x['tables'].items():
    if k not in tables or v not in ('read','write') or (v=='write' and tables[k]['id']==PROTECTED):raise ValueError('Invalid or protected table permission')
   cfg['tables']=x['tables'];save_config(cfg)
   warning=False
   try:
    with closing(core.connect()) as db,db:core.audit_event(db,'workspace-admin','permissions.changed',state.get('revision'),'table permissions replaced: '+str(len(x['tables'])))
   except Exception:warning=True
   return self.nreply(200,{'revision':config_revision(cfg),'auditWarning':warning})
  except Exception:return self.error(400,'Invalid permission configuration')
 def nreply(self,code,obj):return self.send(code,core.js(obj).encode('utf-8'),'application/json; charset=utf-8')
 def machine(self):
  if self.headers.get('Host') not in self.server.hosts or self.headers.get('Origin') or self.headers.get('Sec-Fetch-Site') or not hmac.compare_digest(self.headers.get('Authorization',''),'Bearer '+self.api_token):
   self.error(403,'Node-RED access denied');return False
  return True
 def payload(self):
  n=int(self.headers.get('Content-Length','0'))
  if not 0<n<=MAX_BODY or self.headers.get_content_type()!='application/json':raise ValueError('JSON required, maximum 64 KiB')
  raw=self.rfile.read(n)
  if len(raw)!=n:raise ValueError('Incomplete request')
  x=json.loads(raw,parse_constant=lambda _: (_ for _ in ()).throw(ValueError('Nonfinite JSON')))
  if not isinstance(x,dict):raise ValueError('JSON object required')
  return x
 def do_GET(self):
  u=urlsplit(self.path)
  if u.path.startswith('/api/agents/'):
   import agent_gateway
   return agent_gateway.handle(self,core,load_config())
  if u.path=='/' and u.query=='mode=sqlite':
   if self.safe():return self.send(200,core.HTML.read_bytes().replace(b'<head>',b'<head><script>window.FORGE_NODE_RED=true;window.FORGE_DELTA=true;</script>',1),'text/html; charset=utf-8')
   return
  if u.path=='/nodered':
   if self.safe():return self.send(200,(ROOT/'nodered-panel.html').read_bytes(),'text/html; charset=utf-8')
   return
  if u.path=='/api/nodered/panel':
   if not self.safe():return
   try:
    cfg=load_config()
    with closing(core.connect()) as db:s=core.read(db) or {}
    return self.nreply(200,{'flows':list(cfg['flows']),'tables':[info(a,t,cfg) for a,t in entries(s)],'revision':s.get('revision')})
   except Exception:return self.error(400,'Node-RED Konfiguration prüfen')
  if not u.path.startswith('/api/nodered/'):return super().do_GET()
  if not self.machine():return
  try:
   cfg=load_config()
   with closing(core.connect()) as db:s=core.read(db)
   if not s:return self.error(409,'Initialize FORGE first')
   allowed=[(a,t) for a,t in entries(s) if permission(a,t,cfg)]
   if u.path=='/api/nodered/events':
    q=parse_qs(u.query);after=int(q.get('after',['0'])[0]);limit=int(q.get('limit',['100'])[0]);expected=q.get('stream',[''])[0]
    if after<0 or not 1<=limit<=500:raise ValueError('Invalid cursor')
    with closing(core.connect()) as db:
     # Existing 1.0 databases have no event stream until the first 2.0 write.
     if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='forge_events'").fetchone():return self.nreply(200,{'stream':None,'cursor':0,'head':0,'events':[],'hasMore':False})
     row=db.execute("SELECT value FROM forge_event_meta WHERE key='stream'").fetchone();stream=row[0] if row else None
     low,head=db.execute('SELECT COALESCE(MIN(seq),0),COALESCE(MAX(seq),0) FROM forge_events').fetchone()
     if (expected and expected!=stream) or after>head or (low and after<low-1):return self.nreply(409,{'error':'cursor_reset_required','stream':stream,'head':head,'oldest':low})
     rows=db.execute('SELECT seq,revision,kind,table_id,record_id,stamp FROM forge_events WHERE seq>? ORDER BY seq LIMIT ?',(after,limit)).fetchall()
    permitted={t['id'] for a,t in allowed};cursor=rows[-1][0] if rows else after
    return self.nreply(200,{'stream':stream,'cursor':cursor,'head':head,'hasMore':cursor<head,'events':[dict(zip(('seq','revision','kind','tableId','recordId','timestamp'),r)) for r in rows if r[3] in permitted]})
   if u.path=='/api/nodered/knowledge/sources':
    # No inherited grants for free Wiki text, edges or vectors. Only explicit table/document rights.
    q=parse_qs(u.query);offset=int(q.get('offset',['0'])[0]);limit=int(q.get('limit',['20'])[0]);kind=q.get('kind',[''])[0]
    if offset<0 or not 1<=limit<=50 or kind not in ('','record','version'):raise ValueError('Invalid knowledge pagination')
    # Page before constructing the potentially large text payload.
    total=0;page=[]
    def page_source(make):
     nonlocal total
     if offset<=total<offset+limit:page.append(make())
     total+=1
    if kind in ('','record'):
     for a,t in allowed:
      for r in t['records']:
       def record_source():
        fields=[];remaining=100000
        for f in t['fields']:
         if f['type']=='formula' or remaining<=0:continue
         v=r['values'].get(f['id'])
         if isinstance(v,str):v=('[Großer Inhalt ausgelassen]' if len(v)>100000 else v[:5000])[:remaining];remaining-=len(v)
         fields.append({'name':f['name'],'value':v})
        return {'ref':'record:'+r['id'],'kind':'record','app':a['name'],'table':t['name'],'tableId':t['id'],'recordId':r['id'],'fields':fields}
       page_source(record_source)
    if kind in ('','version'):
     for d in s.get('documents',[]):
      if document_allowed(d,s,cfg):
       for v in d['versions']:page_source(lambda:{'ref':'version:'+v['id'],'kind':'version','documentId':d['id'],'versionId':v['id'],'title':d['title'],'name':v['name'],'sha256':v['hash'],'text':v['text']})
    return self.nreply(200,{'revision':s['revision'],'total':total,'offset':offset,'sources':page})
   if u.path=='/api/nodered/documents':
    q=parse_qs(u.query);offset=int(q.get('offset',['0'])[0]);limit=int(q.get('limit',['20'])[0])
    if offset<0 or not 1<=limit<=50:raise ValueError('Invalid pagination')
    docs=[d for d in s.get('documents',[]) if document_allowed(d,s,cfg)]
    # Text is fetched separately per version; avoid transferring entire index.
    return self.nreply(200,{'revision':s['revision'],'total':len(docs),'documents':[dict(d,versions=[core.omit(v,'text') for v in d['versions']]) for d in docs[offset:offset+limit]]})
   if u.path in ('/api/nodered/document/blob','/api/nodered/document/text'):
    q=parse_qs(u.query);did=q.get('document',[''])[0];vid=q.get('version',[''])[0]
    d=next((d for d in s.get('documents',[]) if d['id']==did and document_allowed(d,s,cfg)),None)
    if not d:return self.error(403,'Document not allowed')
    v=next((v for v in d['versions'] if v['id']==vid),None)
    if v is None:return self.error(404,'Unknown version')
    if u.path.endswith('/text'):return self.nreply(200,{'revision':s['revision'],'text':v['text']})
    with closing(core.connect()) as db:raw=core.doc_get(db,v['hash'])
    if raw is None:return self.error(404,'File pending')
    return self.send(200,raw,'application/octet-stream',{'Content-Disposition':'attachment; filename="'+v['hash']+'.bin"'})
   if u.path=='/api/nodered/catalog':return self.nreply(200,{'revision':s['revision'],'tables':[info(a,t,cfg) for a,t in allowed]})
   if u.path=='/api/nodered/records':
    q=parse_qs(u.query);tid=q.get('table',[''])[0];offset=int(q.get('offset',['0'])[0]);limit=int(q.get('limit',['50'])[0]);
    if offset<0 or not 1<=limit<=100:raise ValueError('Invalid pagination')
    t=next((t for a,t in allowed if t['id']==tid),None)
    if t is None:return self.error(403,'Table not allowed')
    return self.nreply(200,{'revision':s['revision'],'table':tid,'total':len(t['records']),'offset':offset,'records':t['records'][offset:offset+limit]})
   return self.error(404,'Unknown Node-RED endpoint')
  except Exception:return self.error(400,'Invalid Node-RED read request')
 def do_POST(self):
  route=urlsplit(self.path).path
  if route.startswith('/api/agents/'):
   import agent_gateway
   return agent_gateway.handle(self,core,load_config(),True)
  if route=='/api/security/permissions':return self.save_permissions()
  if route=='/api/nodered/trigger':
   if not self.safe(True):return
   try:
    x=self.payload();cfg=load_config();path=cfg['flows'].get(x.get('flow'))
    if set(x)!={'flow','payload'} or not path or not isinstance(x['payload'],dict):raise ValueError('Unknown flow or payload')
    # Fixed loopback host, allowlisted path, no redirects or proxy. Never forward browser credentials.
    c=http.client.HTTPConnection('127.0.0.1',cfg['port'],timeout=3)
    try:
     c.request('POST',path,body=core.js(x['payload']).encode(),headers={'Content-Type':'application/json','Authorization':'Bearer '+self.flow_token})
     r=c.getresponse();body=r.read(MAX_BODY+1)
     if len(body)>MAX_BODY:raise ValueError('Flow response too large')
     return self.nreply(200 if 200<=r.status<300 else 502,{'flow':x['flow'],'status':r.status,'response':body.decode('utf-8','replace')})
    finally:c.close()
   except Exception:return self.error(502,'Flow nicht erreichbar, nicht freigegeben oder Antwort ungueltig')
  if not route.startswith('/api/nodered/'):return super().do_POST()
  if not self.machine():return
  if route=='/api/nodered/document/text':
   try:
    x=self.payload();cfg=load_config()
    if set(x)!={'document','version','text','baseRevision'} or not isinstance(x['text'],str) or type(x['baseRevision']) is not int:raise ValueError('Invalid text update')
    with closing(core.connect()) as db:
     s=core.read(db)
     if not s:return self.error(409,'Initialize FORGE first')
     d=next((d for d in s.get('documents',[]) if d['id']==x['document'] and document_allowed(d,s,cfg,True)),None)
     if not d:return self.error(403,'Document not writable')
     if x['baseRevision']!=s['revision']:return self.nreply(409,{'error':'conflict','revision':s['revision']})
     v=next((v for v in d['versions'] if v['id']==x['version']),None)
     if not v:return self.error(404,'Unknown version')
     if v['text']==x['text']:return self.nreply(200,{'revision':s['revision'],'unchanged':True})
     v['text']=x['text'];s['revision']+=1;s['updatedAt']=utc();core.validate(s);core.backup(db);core.write(db,s,actor='node-red-document')
    return self.nreply(200,{'revision':s['revision']})
   except Exception:return self.error(400,'Invalid document text update')
  if route!='/api/nodered/record':return self.error(404,'Unknown Node-RED endpoint')
  try:
   x=self.payload();cfg=load_config()
   if set(x)-{'table','operation','id','values','baseRevision'} or x.get('operation') not in ('create','update') or not isinstance(x.get('values'),dict) or type(x.get('baseRevision'))!=int:raise ValueError('Invalid mutation')
   rid=x.get('id')
   if not isinstance(rid,str) or not rid or len(rid)>200:raise ValueError('Stable record ID required')
   if x['operation']=='create' and str(uuid.UUID(rid))!=rid:raise ValueError('Create requires canonical UUID')
   with closing(core.connect()) as db:
    s=core.read(db)
    if not s:return self.error(409,'Initialize FORGE first')
    a,t=next(((a,t) for a,t in entries(s) if t['id']==x.get('table')),(None,None))
    if not t or permission(a,t,cfg)!='write':return self.error(403,'Table is not writable')
    if x['baseRevision']!=s['revision']:return self.nreply(409,{'error':'conflict','revision':s['revision']})
    tables={t['id']:t for _,t in entries(s)};fields={f['id']:f for f in t['fields']};existing=next((r for r in t['records'] if r['id']==rid),None)
    if x['operation']=='create' and existing:return self.error(409,'Record already exists')
    if x['operation']=='update' and not existing:return self.error(404,'Record not found')
    vals=dict(existing['values']) if existing else {}
    for k,v in x['values'].items():
     if k not in fields:raise ValueError('Unknown field')
     vals[k]=typed(fields[k],v,tables)
    for f in t['fields']:
     if f['type']!='formula' and f.get('required'):typed(f,vals.get(f['id']),tables)
    stamp=utc();r=existing if existing else {'id':rid,'createdAt':stamp}
    r.update(values=vals,updatedAt=stamp)
    if not existing:t['records'].append(r)
    s['revision']+=1;s['updatedAt']=stamp;core.validate(s);core.backup(db);core.write(db,s,actor='node-red')
    return self.nreply(200,{'revision':s['revision'],'record':r})
  except Exception:return self.error(400,'Invalid record mutation; check field types, required fields and references')

def main():
 os.umask(0o077);load_config();Gateway.api_token=secret_file('FORGE_NodeRED_API.token');Gateway.flow_token=secret_file('FORGE_NodeRED_FLOW.token')
 core.configure(core.Settings(handler=Gateway))
 print('Node-RED integration active. Tokens stored in FORGE_NodeRED_API.token and FORGE_NodeRED_FLOW.token. Configure nodered-config.json; no data access by default.',flush=True)
 core.main()
if __name__=='__main__':main()

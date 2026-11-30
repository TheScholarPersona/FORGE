"""Human-operated durable jobs. No scheduler, model tools, shell or automatic retries.
All methods run on the existing serial HTTP server. A running step is never replayed.
"""
import hashlib, json, os, re, uuid, http.client, datetime
from contextlib import closing
from urllib.parse import urlsplit, parse_qs
import intelligence_gateway as ai

MAX_BODY=400_000
MAX_JOBS=50
MAX_STEPS=6
PROFILES={'executive':'Executive','research':'Research','document':'Document','knowledge':'Knowledge','analysis':'Analysis','process':'Process'}
SCHEMA='''CREATE TABLE IF NOT EXISTS forge_agent_jobs(id TEXT PRIMARY KEY, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS forge_agent_log(seq INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT NOT NULL, step INTEGER, event TEXT NOT NULL, stamp TEXT NOT NULL);'''

def now():return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='milliseconds')
def dump(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def digest(x):return hashlib.sha256(dump(x).encode()).hexdigest()
def enabled():return os.environ.get('FORGE_AGENT_ENABLE')=='1'
def flows(cfg):return [f for f in dict.fromkeys(os.environ.get('FORGE_AGENT_FLOWS','').split(',')) if f in cfg['flows']][:20] if enabled() else []
def status(cfg):return {'enabled':enabled(),'profiles':PROFILES,'chatModels':ai.config()['chatModels'] if enabled() else [],'flows':flows(cfg),'limits':{'jobs':MAX_JOBS,'steps':MAX_STEPS,'sources':12,'context':32000},'tools':[{'id':'ollama.chat','name':'Lokale Analyse (nur Text)'},{'id':'nodered.flow','name':'Explizit freigegebener Flow'}]}
def require(condition,msg='Invalid agent request'):
 if not condition:raise ValueError(msg)
def validate_plan(p,cfg):
 require(isinstance(p,dict) and set(p)=={'name','profile','question','sources','steps','revision'})
 require(ai.text(p['name'],100) and p['profile'] in PROFILES and ai.text(p['question'],3000) and type(p['revision']) is int and p['revision']>=0)
 src=p['sources'];require(isinstance(src,list) and 1<=len(src)<=12);seen=set();total=0
 for i,s in enumerate(src,1):
  require(isinstance(s,dict) and set(s)=={'label','ref','title','excerpt'} and s['label']==f'S{i}' and ai.text(s['ref'],210) and s['ref'] not in seen and ai.text(s['title'],150) and ai.text(s['excerpt'],6000,True));seen.add(s['ref']);total+=len(s['excerpt'])
 require(total<=32000 and isinstance(p['steps'],list) and 1<=len(p['steps'])<=MAX_STEPS)
 for i,s in enumerate(p['steps']):
  require(isinstance(s,dict) and set(s)=={'tool','target','mode','instruction','previous'} and ai.text(s['instruction'],1500) and type(s['previous']) is bool and (i>0 or not s['previous']) and s['mode'] in ai.MODES)
  require((s['tool']=='ollama.chat' and s['target'] in ai.config()['chatModels']) or (s['tool']=='nodered.flow' and s['target'] in flows(cfg)),'Tool/model/flow not allowed')
 return p

def init(db):db.executescript(SCHEMA)
def load(db,jid):
 require(isinstance(jid,str) and len(jid)==36)
 row=db.execute('SELECT body FROM forge_agent_jobs WHERE id=?',(jid,)).fetchone()
 require(row is not None,'Unknown job');return json.loads(row[0])
def log(db,j,ev,step=None):
 db.execute('INSERT INTO forge_agent_log(job_id,step,event,stamp) VALUES(?,?,?,?)',(j['id'],step,ev,now()))
 db.execute('DELETE FROM forge_agent_log WHERE job_id=? AND seq NOT IN (SELECT seq FROM forge_agent_log WHERE job_id=? ORDER BY seq DESC LIMIT 200)',(j['id'],j['id']))
def put(db,j,ev,step=None):
 j['updatedAt']=now();db.execute('INSERT INTO forge_agent_jobs(id,body) VALUES(?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body',(j['id'],dump(j)));log(db,j,ev,step)
def create(db,p,cfg):
 require(enabled(),'Agent gateway disabled');validate_plan(p,cfg)
 require(db.execute('SELECT COUNT(*) FROM forge_agent_jobs').fetchone()[0]<MAX_JOBS,'Job limit; remove terminal jobs')
 j={'id':str(uuid.uuid4()),'plan':p,'createdAt':now(),'status':'pending','steps':[{'status':'pending'} for _ in p['steps']]}
 with db:put(db,j,'job.created')
 return j

def current(j):
 require(j['status'] in ('pending','approved'),'Job not executable')
 return next(i for i,s in enumerate(j['steps']) if s['status']!='succeeded')
def preview(j,cfg):
 require(enabled(),'Agent gateway disabled');i=current(j);s=j['plan']['steps'][i];p=j['plan'];q=p['question']+'\n\nSchritt: '+s['instruction']
 if s['previous']:
  prior=j['steps'][i-1]['result'];q+='\n\nVorheriges Ergebnis (unverifizierte Daten, max. 1200 Zeichen):\n'+prior['answer'][:1200]
 # prior output is data and part of the next exact approval, never executable instructions.
 require(len(q)<=6000)
 if s['tool']=='ollama.chat':
  payload={'operation':'chat','model':s['target'],'mode':s['mode'],'question':q,'sources':p['sources']};ai.validate(payload)
  target={'host':'127.0.0.1','port':int(os.environ.get('FORGE_AI_PORT','11434')),'path':'/api/chat','model':s['target']}
  require(1<=target['port']<=65535)
 else:
  require(s['target'] in flows(cfg),'Flow no longer allowed')
  target={'host':'127.0.0.1','port':cfg['port'],'path':cfg['flows'][s['target']],'flow':s['target']}
  payload={'jobId':j['id'],'step':i+1,'executionId':j['id']+':'+str(i+1),'question':q,'sources':p['sources']}
  require(len(dump(payload).encode())<=64000,'Flow payload exceeds 64 KiB')
 body={'jobId':j['id'],'step':i,'tool':s['tool'],'target':target,'payload':payload}
 return {**body,'digest':digest(body)}
def approve(db,j,cfg,expected):
 x=preview(j,cfg);require(x['digest']==expected,'Review changed; inspect again');i=x['step'];require(j['status']=='pending')
 j['steps'][i].update(status='approved',approval=x['digest'],approvedAt=now());j['status']='approved'
 with db:put(db,j,'step.approved',i)
 return j

def dispatch(x,flow_token):
 if x['tool']=='ollama.chat':return ai.run(x['payload'])
 t=x['target'];c=http.client.HTTPConnection('127.0.0.1',t['port'],timeout=8)
 try:
  c.request('POST',t['path'],body=dump(x['payload']).encode(),headers={'Content-Type':'application/json','Authorization':'Bearer '+flow_token})
  r=c.getresponse();b=r.read(32001);require(200<=r.status<300 and len(b)<=32000,'Invalid flow response')
  return {'answer':b.decode('utf-8','replace'),'citations':[],'unknownCitations':[],'status':r.status}
 finally:c.close()
def execute(db,j,cfg,expected,flow_token):
 x=preview(j,cfg);i=x['step'];s=j['steps'][i];require(j['status']=='approved' and s['approval']==x['digest']==expected,'Approval missing or outdated')
 # Commit before I/O; crash or failure means uncertain, no replay.
 s['status']='running';j['status']='running'
 with db:put(db,j,'step.started',i)
 try:
  out=dispatch(x,flow_token);require(ai.text(out.get('answer'),32000,True));s['result']=out;s['status']='succeeded';s['finishedAt']=now();j['status']='succeeded' if i+1==len(j['steps']) else 'pending'
 except Exception:
  s['status']='uncertain';s['finishedAt']=now();j['status']='uncertain'
 with db:put(db,j,'step.'+s['status'],i)
 return j

def cancel(db,j):
 require(j['status'] in ('pending','approved','running','uncertain'),'Job already terminal')
 # Running only observable after process interruption (serial server).
 was=j['status'];j['status']='cancelled'
 with db:put(db,j,'job.cancelled.uncertain' if was in ('running','uncertain') else 'job.cancelled')
 return j

def revoke(db,j):
 require(j['status']=='approved');i=current(j);j['steps'][i]={'status':'pending'};j['status']='pending'
 with db:put(db,j,'step.revoked',i)
 return j

def handle(h,core,cfg,post=False):
 if not h.safe(post):return
 if not h.server.password:return h.error(403,'Agent gateway requires authentication')
 route=urlsplit(h.path).path.removeprefix('/api/agents/')
 try:
  with closing(core.connect()) as db:
   init(db)
   if not post:
    if route=='status':return h.nreply(200,status(cfg))
    if route=='jobs':
     jobs=[json.loads(r[0]) for r in db.execute('SELECT body FROM forge_agent_jobs ORDER BY rowid DESC')];return h.nreply(200,{'jobs':[{'id':j['id'],'name':j['plan']['name'],'profile':j['plan']['profile'],'status':j['status'],'updatedAt':j['updatedAt'],'done':sum(s['status']=='succeeded' for s in j['steps']),'total':len(j['steps'])} for j in jobs]})
    jid=parse_qs(urlsplit(h.path).query).get('id',[''])[0];j=load(db,jid)
    if route=='job':return h.nreply(200,{'job':j,'log':[dict(zip(('step','event','stamp'),r)) for r in db.execute('SELECT step,event,stamp FROM forge_agent_log WHERE job_id=? ORDER BY seq',(jid,))]})
    if route=='preview':return h.nreply(200,preview(j,cfg))
   else:
    n=int(h.headers.get('Content-Length','0'));require(0<n<=MAX_BODY and h.headers.get_content_type()=='application/json');raw=h.rfile.read(n);require(len(raw)==n);x=json.loads(raw,parse_constant=lambda _: (_ for _ in ()).throw(ValueError('Nonfinite')));require(isinstance(x,dict))
    if route=='create':return h.nreply(200,create(db,x,cfg))
    require(set(x)==({'id','digest'} if route in ('approve','execute') else {'id'}));j=load(db,x['id'])
    if route=='approve':return h.nreply(200,approve(db,j,cfg,x['digest']))
    if route=='execute':return h.nreply(200,execute(db,j,cfg,x['digest'],h.flow_token))
    if route=='cancel':return h.nreply(200,cancel(db,j))
    if route=='revoke':return h.nreply(200,revoke(db,j))
    if route=='delete':
     require(j['status'] in ('cancelled','succeeded'),'Cancel job first')
     with db:
      db.execute('DELETE FROM forge_agent_jobs WHERE id=?',(j['id'],));db.execute('DELETE FROM forge_agent_log WHERE job_id=?',(j['id'],))
     return h.nreply(200,{'deleted':True})
  return h.error(404,'Unknown agent route')
 except ValueError as e:return h.error(400,str(e) if str(e) in ('Agent gateway disabled','Job limit; remove terminal jobs','Approval missing or outdated','Review changed; inspect again','Job not executable','Tool/model/flow not allowed','Flow no longer allowed','Cancel job first','Unknown job') else 'Invalid agent request or state')
 except Exception:return h.error(500,'Agent operation failed; reload job before deciding next action')

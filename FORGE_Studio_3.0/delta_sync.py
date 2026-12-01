"""Revision-bound structural deltas. Only JSON, no executable content."""
import copy,json,uuid,datetime,math
SCHEMA='''CREATE TABLE IF NOT EXISTS forge_sync_meta (key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS forge_sync_journal (revision INTEGER PRIMARY KEY, previous TEXT NOT NULL, token TEXT NOT NULL UNIQUE, patch TEXT NOT NULL, change_id TEXT UNIQUE, device TEXT, digest TEXT);
CREATE TABLE IF NOT EXISTS forge_sync_devices (id TEXT PRIMARY KEY, name TEXT NOT NULL, stamp TEXT NOT NULL, revision INTEGER);
'''
BAD={'__proto__','prototype','constructor'}
def encode(x):return json.dumps(x,ensure_ascii=False,allow_nan=False,separators=(',',':'),sort_keys=True)
def equal(a,b):return encode(a)==encode(b)

def _equal_json(a,b,memo):
 """Compare validated JSON without repeatedly serializing its subtrees.

 Python considers True == 1 == 1.0, while canonical JSON distinguishes them.
 Float zero signs must also remain distinct to match the previous comparator.
 """
 kind=type(a)
 if kind is not type(b):return False
 if kind in (dict,list):
  pair=(id(a),id(b))
  if pair in memo:return memo[pair]
  if kind is dict:
   result=a.keys()==b.keys() and all(_equal_json(value,b[key],memo) for key,value in a.items())
  else:
   result=len(a)==len(b) and all(_equal_json(x,y,memo) for x,y in zip(a,b))
  memo[pair]=result
  return result
 if kind is float:
  return a==b and (a!=0 or math.copysign(1,a)==math.copysign(1,b))
 return a==b

def diff(a,b,p=()):
 # Validate once at the boundary and retain the fast no-change path. This keeps
 # JSON errors (including NaN) explicit, even inside a changed subtree.
 if equal(a,b):return []
 # The cache is local to this immutable comparison, never retained across jobs.
 return _diff(a,b,p,{})

def _diff(a,b,p,memo):
 if _equal_json(a,b,memo):return []
 if type(a)==type(b)==dict:
  return ([{'op':'del','path':[*p,k]} for k in sorted(a.keys()-b.keys())]+[{'op':'set','path':[*p,k],'value':b[k]} for k in sorted(b.keys()-a.keys())]+[op for k in sorted(a.keys()&b.keys()) for op in _diff(a[k],b[k],(*p,k),memo)])
 if type(a)==type(b)==list:
  # Common positions with unchanged identity are diffed; changed middle is spliced.
  def identity(x,y):return (type(x)==type(y)==dict and isinstance(x.get('id'),str) and x.get('id')==y.get('id')) or _equal_json(x,y,memo)
  i=0;j=0
  while i<min(len(a),len(b)) and identity(a[i],b[i]):i+=1
  while j<min(len(a),len(b))-i and identity(a[len(a)-1-j],b[len(b)-1-j]):j+=1
  out=[op for k in range(i) for op in _diff(a[k],b[k],(*p,k),memo)]
  if len(a)-i-j or len(b)-i-j:out.append({'op':'splice','path':list(p),'index':i,'count':len(a)-i-j,'items':b[i:len(b)-j]})
  for k in range(len(b)-j,len(b)):out+=_diff(a[len(a)-len(b)+k],b[k],(*p,k),memo)
  return out
 return [{'op':'set','path':list(p),'value':b}]
def apply(base,patch):
 if not isinstance(patch,list) or len(patch)>100000:raise ValueError('Invalid patch size')
 x=copy.deepcopy(base)
 def child(obj,k):
  if type(obj)==dict and type(k)==str and k not in BAD and k in obj:return obj[k]
  if type(obj)==list and type(k)==int and 0<=k<len(obj):return obj[k]
  raise ValueError('Invalid path')
 for o in patch:
  if type(o)!=dict or not isinstance(o.get('path'),list) or len(o['path'])>40:raise ValueError('Invalid operation')
  p=o['path'];op=o.get('op');parent=x
  if op=='splice':
   if set(o)!={'op','path','index','count','items'}:raise ValueError('Invalid splice')
   for k in p:parent=child(parent,k)
   i,n,items=o['index'],o['count'],o['items']
   if type(parent)!=list or type(i)!=int or type(n)!=int or not 0<=i<=len(parent) or not 0<=n<=len(parent)-i or type(items)!=list:raise ValueError('Invalid splice')
   parent[i:i+n]=copy.deepcopy(items);continue
  if op not in ('set','del') or set(o)!=({'op','path','value'} if op=='set' else {'op','path'}):raise ValueError('Invalid operation')
  if not p:
   if op!='set':raise ValueError('Cannot delete root')
   x=copy.deepcopy(o['value']);continue
  for k in p[:-1]:parent=child(parent,k)
  k=p[-1]
  if type(parent)==dict and type(k)==str and k not in BAD:
   if op=='del':child(parent,k);del parent[k]
   else:parent[k]=copy.deepcopy(o['value'])
  elif type(parent)==list and op=='set':child(parent,k);parent[k]=copy.deepcopy(o['value'])
  else:raise ValueError('Invalid target')
 return x
def uid():return str(uuid.uuid4())
def stamp():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def init(db):
 db.executescript(SCHEMA)
 with db:
  for k in ('stream','head'):db.execute('INSERT OR IGNORE INTO forge_sync_meta VALUES (?,?)',(k,uid()))
def meta(db):return dict(db.execute('SELECT key,value FROM forge_sync_meta'))
def append(db,old,new,receipt=None):
 return append_patch(db,new['revision'],diff(old,new),receipt)

def append_patch(db,rev,patch,receipt=None):
 """Append a server-generated patch in the caller's workspace transaction."""
 m=meta(db);token=uid()
 change,device,digest=receipt or (None,None,None)
 db.execute('INSERT INTO forge_sync_journal VALUES (?,?,?,?,?,?,?)',(rev,m['head'],token,encode(patch),change,device,digest))
 db.execute("UPDATE forge_sync_meta SET value=? WHERE key='head'",(token,))
 db.execute('DELETE FROM forge_sync_journal WHERE revision<=?',(rev-200,))
 # Bound retained patch payload while keeping newest revision (which may itself be large).
 db.execute('DELETE FROM forge_sync_journal WHERE revision IN (SELECT revision FROM (SELECT revision,SUM(length(CAST(patch AS BLOB))) OVER (ORDER BY revision DESC) AS bytes FROM forge_sync_journal) WHERE bytes>25000000 AND revision<?)',(rev,))
 return token
def pull_head(db,head,stream,token,rev):
 """Answer a pull from metadata and journal only; None means a snapshot is needed.

 head is the stored workspace revision (None without workspace). The caller reads
 the whole workspace only when this returns None.
 """
 m=meta(db)
 out={'protocol':1,'stream':m['stream'],'token':m['head'],'revision':head}
 if stream==m['stream'] and token==m['head'] and rev==head:return dict(out,kind='delta',changes=[])
 if stream==m['stream'] and type(rev)==int and type(head)==int and rev<head:
  rows=db.execute('SELECT revision,previous,token,patch FROM forge_sync_journal WHERE revision>? ORDER BY revision',(rev,)).fetchall()
  if rows and rows[0][1]==token and rows[0][0]==rev+1 and rows[-1][0]==head and rows[-1][2]==m['head'] and all(y[0]==x[0]+1 and y[1]==x[2] for x,y in zip(rows,rows[1:])):
   changes=[{'revision':r,'previous':p,'token':t,'patch':json.loads(j)} for r,p,t,j in rows]
   if all(len(c['patch'])<=100000 for c in changes):return dict(out,kind='delta',changes=changes)
 return None
def pull(db,current,stream,token,rev):
 head=current['revision'] if current else None
 result=pull_head(db,head,stream,token,rev)
 if result is not None:return result
 m=meta(db)
 return {'protocol':1,'stream':m['stream'],'token':m['head'],'revision':head,'kind':'snapshot','workspace':current,'reset':bool(token)}

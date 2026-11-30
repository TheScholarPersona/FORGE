"""Real HTTP+SQLite transaction, Node-RED gateway, retries, migration and restoration."""
import tempfile,pathlib,shutil,subprocess,sys,socket,time,json,urllib.request,urllib.error,uuid,sqlite3,base64,copy
import delta_sync as d
ROOT=pathlib.Path(__file__).parent
with tempfile.TemporaryDirectory() as tmp:
 p=pathlib.Path(tmp)
 for n in ('FORGE_Server.py','FORGE_NodeRED.py','delta_sync.py','formula_validation.py','factory_validation.py','FORGE_Studio_1.0.html','nodered-panel.html'):shutil.copy(ROOT/n,p/n)
 with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
 proc=subprocess.Popen([sys.executable,str(p/'FORGE_NodeRED.py'),'--port',str(port),'--auth','--no-browser'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
 def req(path,body=None,headers=None):
  q=urllib.request.Request(f'http://127.0.0.1:{port}'+path,data=None if body is None else json.dumps(body).encode(),headers={'Content-Type':'application/json','X-Forge-Write':'1',**(headers or {})})
  try:
   with urllib.request.urlopen(q,timeout=5) as r:return r.status,r.read()
  except urllib.error.HTTPError as e:return e.code,e.read()
 def get(path,body=None,headers=None,code=200):
  status,raw=req(path,body,headers or ui);assert status==code,(path,status,raw);return json.loads(raw)
 try:
  for _ in range(60):
   try:
    if req('/api/sync')[0]==401:break
   except OSError:time.sleep(.1)
  else:raise RuntimeError('server not started')
  ui={'Authorization':'Basic '+base64.b64encode(('forge:'+(p/'FORGE_Passwort.txt').read_text().strip()).encode()).decode()};machine={'Authorization':'Bearer '+(p/'FORGE_NodeRED_API.token').read_text().strip()}
  assert req('/api/sync',headers=machine)[0]==401
  assert req('/api/sync',headers={**ui,'Origin':'https://evil.invalid'})[0]==403
  st={'format':'forge-studio','version':1,'revision':0,'settings':{'theme':'dark'},'apps':[{'id':'a','name':'App','tables':[{'id':'t','name':'Tasks','fields':[{'id':'f','name':'Title','type':'text'}],'records':[{'id':'r','values':{'f':'old'}}]}]}]}
  assert get('/api/sync')['workspace'] is None
  assert get('/api/workspace',{'workspace':st,'baseRevision':None})['revision']==0
  # Simulate the schema of a 2.2 database: workspace/event/audit remain; only new sync tables absent.
  with sqlite3.connect(p/'FORGE.sqlite') as db:
   for table in ('forge_sync_journal','forge_sync_devices','forge_sync_meta'):db.execute('DROP TABLE '+table)
  a=get('/api/sync');assert a['kind']=='snapshot' and a['workspace']==st
  def pull(c):return get('/api/sync?stream='+c['stream']+'&token='+c['token']+'&revision='+str(c['revision']))
  assert pull(a)['changes']==[]
  dev=str(uuid.uuid4());assert get('/api/sync/device',{'device':dev,'name':'Mac'})['ok']
  target=copy.deepcopy(st);target['apps'][0]['tables'][0]['records'][0]['values']['f']='new';target['updatedAt']='2026-11-29T08:00:00Z'
  batch={'device':dev,'name':'Mac','changeId':str(uuid.uuid4()),'stream':a['stream'],'token':a['token'],'baseRevision':0,'patch':d.diff(st,target)}
  rec=get('/api/sync',batch);assert rec['revision']==1 and not rec['replayed'];same=get('/api/sync',batch);assert same['replayed'] and same['token']==rec['token'];assert get('/api/workspace')['revision']==1
  wrong=copy.deepcopy(batch);wrong['patch']=[];get('/api/sync',wrong,code=409)
  stale=copy.deepcopy(batch);stale['changeId']=str(uuid.uuid4());get('/api/sync',stale,code=409)
  changes=pull(a);assert changes['kind']=='delta' and len(changes['changes'])==1;cur=d.apply(st,changes['changes'][0]['patch']);assert cur==get('/api/workspace');assert len(json.dumps(changes))<len(json.dumps(st))+1000
  status=get('/api/security/status');get('/api/security/permissions',{'revision':status['permissions']['revision'],'tables':{'t':'write'}})
  rid=str(uuid.uuid4());get('/api/nodered/record',{'table':'t','operation':'create','id':rid,'values':{'f':'node-red'},'baseRevision':1},machine)
  both=pull(a);assert len(both['changes'])==2;cur=st
  for entry in both['changes']:cur=d.apply(cur,entry['patch'])
  assert cur==get('/api/workspace') and cur['revision']==2
  events=get('/api/nodered/events?after=0',headers=machine);assert len(events['events'])==2 and all('values' not in e for e in events['events'])
  devices=get('/api/sync/devices');assert devices['devices'][0]['id']==dev and devices['devices'][0]['revision']==1
  assert get('/api/sync/device/remove',{'device':dev})['ok'];assert get('/api/sync/devices')['devices']==[]
  # Rejected patch leaves workspace, journal and event log unchanged.
  bad={**batch,'changeId':str(uuid.uuid4()),'token':both['token'],'baseRevision':2,'patch':[{'op':'set','path':['__proto__','bad'],'value':1}]};get('/api/sync',bad,code=400)
  # Force journal insertion to fail after record/event/audit writes. The entire SQLite transaction must roll back.
  with sqlite3.connect(p/'FORGE.sqlite') as db:
   before_audit=db.execute('SELECT COUNT(*) FROM forge_audit').fetchone()[0]
   db.execute("CREATE TRIGGER test_fail_journal BEFORE INSERT ON forge_sync_journal BEGIN SELECT RAISE(ABORT,'simulated journal failure'); END")
  blocked=copy.deepcopy(cur);blocked['apps'][0]['tables'][0]['records'][0]['values']['f']='must roll back'
  attempted={**batch,'changeId':str(uuid.uuid4()),'token':both['token'],'baseRevision':2,'patch':d.diff(cur,blocked)}
  get('/api/sync',attempted,code=400);assert get('/api/workspace')==cur
  with sqlite3.connect(p/'FORGE.sqlite') as db:
   db.execute('DROP TRIGGER test_fail_journal')
   assert db.execute('SELECT COUNT(*) FROM forge_audit').fetchone()[0]==before_audit
   assert db.execute('SELECT COUNT(*) FROM forge_sync_journal').fetchone()[0]==2
   assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
   assert db.execute('SELECT COUNT(*) FROM forge_events').fetchone()[0]==2
   # Test retention/restore fallback without 200 expensive server backups.
   db.execute('DELETE FROM forge_sync_journal WHERE revision<2')
  assert pull(a)['reset'] and pull(a)['kind']=='snapshot'
  print('PASS real authenticated HTTP + SQLite: migration, delta pull, idempotent retry, conflicting change ID, stale cursor, Node-RED event bridge, rejected patch, transaction rollback on journal failure, device registry and journal gap fallback')
 finally:proc.terminate();proc.wait(timeout=5)

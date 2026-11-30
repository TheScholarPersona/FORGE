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
  st={'format':'forge-studio','version':1,'revision':0,'settings':{'theme':'dark'},'apps':[{'id':'a','name':'App','tables':[{'id':'t','name':'Tasks','fields':[{'id':'f','name':'Title','type':'text'}],'records':[{'id':'r','values':{'f':'public test'}}]},{'id':'secret','name':'Secret','fields':[{'id':'sf','name':'Title','type':'text'}],'records':[{'id':'sr','values':{'sf':'SECRET_FIELD'}}]}]}]}
  assert get('/api/workspace',{'workspace':st,'baseRevision':None})['revision']==0
  a=get('/api/sync');assert 'mind' not in a['workspace']
  h='a'*64
  def doc(i,links,text):return {'id':i,'title':i,'links':links,'versions':[{'id':i+'v','hash':h,'size':1,'name':'test.txt','mime':'text/plain','createdAt':'2026-11-29','text':text}]}
  target=copy.deepcopy(st);target['documents']=[doc('d',[{'tableId':'t','recordId':'r'}],'Allowed document'),doc('private',[{'tableId':'t','recordId':'r'},{'tableId':'secret','recordId':'sr'}],'SECRET_DOC')]
  target['mind']={'version':1,'notes':[{'id':'note','title':'Wiki','body':'SECRET_WIKI [[record:r]]','createdAt':'2026-11-29','updatedAt':'2026-11-29'}],'edges':[{'id':'edge','from':'wiki:note','to':'document:d','label':'evidence','createdAt':'2026-11-29'}],'vectors':[{'id':'vec','source':'wiki:note','model':'test','digest':h,'values':[1,0]}]}
  batch={'device':str(uuid.uuid4()),'name':'Mac','changeId':str(uuid.uuid4()),'stream':a['stream'],'token':a['token'],'baseRevision':0,'patch':d.diff(st,target)}
  rec=get('/api/sync',batch);assert rec['revision']==1
  delta=get('/api/sync?stream='+a['stream']+'&token='+a['token']+'&revision=0');assert delta['kind']=='delta';restored=d.apply(st,delta['changes'][0]['patch']);assert restored==get('/api/workspace');assert restored['mind']==target['mind']
  assert req('/api/nodered/knowledge/sources',headers=ui)[0]==403
  assert get('/api/nodered/knowledge/sources',headers=machine)['total']==0
  status=get('/api/security/status');get('/api/security/permissions',{'revision':status['permissions']['revision'],'tables':{'t':'read'}})
  reply=get('/api/nodered/knowledge/sources',headers=machine);assert {v['ref'] for v in reply['sources']}=={'record:r','version:dv'};assert 'SECRET' not in json.dumps(reply)
  assert get('/api/nodered/knowledge/sources?kind=version&limit=1',headers=machine)['sources'][0]['text']=='Allowed document'
  assert get('/api/nodered/knowledge/sources?offset=1&limit=1',headers=machine)['total']==2
  bad=copy.deepcopy(restored);bad['mind']['vectors'][0]['values']=[0,0];get('/api/workspace',{'workspace':bad,'baseRevision':1},code=400);assert get('/api/workspace')==restored
  status,raw=req('/api/database',headers=ui);assert status==200;(p/'copy.sqlite').write_bytes(raw)
  with sqlite3.connect(p/'copy.sqlite') as db:
   meta=json.loads(db.execute("SELECT value FROM forge_meta WHERE key='workspace'").fetchone()[0]);assert meta['mind']==target['mind'];assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
  print('PASS real HTTP/SQLite: migration from no Mind metadata, delta transport, snapshot backup, server validation/rollback, Node-RED token + record and all-document-link permissions, no private wiki/vector leakage, pagination')
 finally:proc.terminate();proc.wait(timeout=5)

"""Real HTTP and SQLite checks; no Node-RED runtime required."""
import json,pathlib,shutil,socket,sqlite3,subprocess,sys,tempfile,time,urllib.request,urllib.error
root=pathlib.Path(__file__).parent
with tempfile.TemporaryDirectory() as d:
 p=pathlib.Path(d)
 for name in ['FORGE_NodeRED.py','FORGE_Server.py','delta_sync.py','factory_validation.py','formula_validation.py','FORGE_Studio_1.0.html','nodered-panel.html']:shutil.copy(root/name,p/name)
 (p/'nodered-config.json').write_text(json.dumps({'port':1880,'tables':{'t':'read'},'flows':{}}))
 with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
 proc=subprocess.Popen([sys.executable,str(p/'FORGE_NodeRED.py'),'--port',str(port),'--no-browser'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 def req(path,data=None,headers=None):
  h={'Content-Type':'application/json',**(headers or {})};q=urllib.request.Request(f'http://127.0.0.1:{port}'+path,data=None if data is None else json.dumps(data).encode(),headers=h)
  try:
   with urllib.request.urlopen(q,timeout=4) as r:return r.status,r.read()
  except urllib.error.HTTPError as e:return e.code,e.read()
 try:
  for i in range(60):
   try:
    if req('/nodered')[0]==200:break
   except OSError:time.sleep(.1)
  else:raise RuntimeError('server not started')
  auth={'Authorization':'Bearer '+(p/'FORGE_NodeRED_API.token').read_text().strip()};ui={'X-Forge-Write':'1'}
  s={'format':'forge-studio','version':1,'revision':0,'apps':[{'id':'a','name':'App','tables':[{'id':tid,'name':tid,'fields':[{'id':fid,'name':'Name','type':'text'}],'records':[]} for tid,fid in [('t','f'),('private','pf')]]}]}
  def post(base):return req('/api/workspace',{'workspace':s,'baseRevision':base},ui)
  def events(q=''):return req('/api/nodered/events'+q,headers=auth)
  assert post(None)[0]==200
  assert req('/api/nodered/events')[0]==403
  first=json.loads(events()[1]);assert first['events']==[] and first['stream']
  t,private=s['apps'][0]['tables'];t['records']=[{'id':'r','values':{'f':'secret title'}}];private['records']=[{'id':'pr','values':{'pf':'private content'}}]
  assert post(0)[0]==200
  result=json.loads(events()[1]);assert len(result['events'])==1 and result['events'][0]['kind']=='record.created';assert result['head']==2 and result['cursor']==2;assert 'secret title' not in str(result) and 'private content' not in str(result)
  page=json.loads(events('?limit=1')[1]);assert page['cursor']==1 and page['hasMore'];assert json.loads(events('?after=1&limit=1')[1])['cursor']==2
  t['records'][0]['values']['f']='changed';assert post(0)[0]==409;assert json.loads(events()[1])['head']==2
  assert post(1)[0]==200;assert json.loads(events('?after=2')[1])['events'][0]['kind']=='record.updated'
  assert post(2)[0]==200;assert json.loads(events()[1])['head']==3
  t['records']=[];assert post(3)[0]==200;assert json.loads(events('?after=3')[1])['events'][0]['kind']=='record.deleted'
  assert events('?after=999')[0]==409 and events('?stream=wrong')[0]==409
  (p/'nodered-config.json').write_text(json.dumps({'port':1880,'tables':{},'flows':{}}));assert json.loads(events()[1])['events']==[]
  with sqlite3.connect(p/'FORGE.sqlite') as db:
   assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
   db.execute('DELETE FROM forge_events WHERE seq<=2')
  assert events('?after=0')[0]==409
  print('PASS event feed: committed create/update/delete, no-op & rejected write, pagination, scopes, no values, stale cursor, SQLite')
 finally:proc.terminate();proc.wait(timeout=5)

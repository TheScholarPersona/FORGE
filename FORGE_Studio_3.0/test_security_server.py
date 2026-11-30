"""Real loopback HTTP / SQLite security tests, no Node-RED runtime required."""
import base64,json,pathlib,shutil,socket,sqlite3,subprocess,sys,tempfile,time,urllib.request,urllib.error,uuid
root=pathlib.Path(__file__).parent
with tempfile.TemporaryDirectory() as d:
 p=pathlib.Path(d)
 for name in ['FORGE_NodeRED.py','FORGE_Server.py','delta_sync.py','factory_validation.py','formula_validation.py','FORGE_Studio_1.0.html','nodered-panel.html']:shutil.copy(root/name,p/name)
 with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
 proc=subprocess.Popen([sys.executable,str(p/'FORGE_NodeRED.py'),'--port',str(port),'--auth','--no-browser'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
 def req(path,data=None,headers=None):
  q=urllib.request.Request(f'http://127.0.0.1:{port}'+path,data=None if data is None else json.dumps(data).encode(),headers={'Content-Type':'application/json',**(headers or {})})
  try:
   with urllib.request.urlopen(q,timeout=4) as r:return r.status,r.read()
  except urllib.error.HTTPError as e:return e.code,e.read()
 try:
  for _ in range(60):
   try:
    if req('/api/security/status')[0]==401:break
   except OSError:time.sleep(.1)
  else:raise RuntimeError('server not started')
  password=(p/'FORGE_Passwort.txt').read_text().strip();ui={'Authorization':'Basic '+base64.b64encode(('forge:'+password).encode()).decode(),'X-Forge-Write':'1'};machine={'Authorization':'Bearer '+(p/'FORGE_NodeRED_API.token').read_text().strip()}
  assert req('/api/security/status',headers=machine)[0]==401
  assert req('/api/security/status',headers={**ui,'Origin':'https://evil.invalid'})[0]==403
  st={'format':'forge-studio','version':1,'revision':0,'apps':[{'id':'a','name':'App','tables':[{'id':'t','name':'Tasks','fields':[{'id':'f','name':'Title','type':'text'}],'records':[]}]},{'id':'forge:leadership:v1','name':'Protected','tables':[{'id':'protected','name':'Protected','fields':[],'records':[]}]}]}
  assert req('/api/workspace',{'workspace':st,'baseRevision':None},ui)[0]==200
  status=json.loads(req('/api/security/status',headers=ui)[1]);assert status['authentication'] and not status['databaseEncryption'];assert status['audit'][0]['actor']=='workspace';assert status['audit'][0]['revision']==0
  rev=status['permissions']['revision'];body={'revision':rev,'tables':{'t':'write','protected':'read'}}
  assert req('/api/security/permissions',body,machine)[0]==401
  assert req('/api/security/permissions',body,{k:v for k,v in ui.items() if k!='X-Forge-Write'})[0]==403
  assert req('/api/security/permissions',{'revision':rev,'tables':{'protected':'write'}},ui)[0]==400
  assert req('/api/security/permissions',{'revision':rev,'tables':{'unknown':'read'}},ui)[0]==400
  assert req('/api/security/permissions',body,ui)[0]==200
  assert req('/api/security/permissions',body,ui)[0]==409
  assert req('/api/nodered/catalog',headers=machine)[0]==200
  r={'table':'t','operation':'create','id':str(uuid.uuid4()),'values':{'f':'private field value'},'baseRevision':0}
  assert req('/api/nodered/record',r,machine)[0]==200
  status=json.loads(req('/api/security/status',headers=ui)[1]);assert [a['actor'] for a in status['audit'][:3]]==['node-red','workspace-admin','workspace'];assert 'private field value' not in str(status['audit']);assert password not in str(status)
  assert req('/api/nodered/record',r,machine)[0]==409
  assert len(json.loads(req('/api/security/status',headers=ui)[1])['audit'])==3
  assert req('/api/security/permissions',{'revision':status['permissions']['revision'],'tables':{}},ui)[0]==200
  assert req('/api/nodered/records?table=t',headers=machine)[0]==403
  with sqlite3.connect(p/'FORGE.sqlite') as db:assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok';assert db.execute('SELECT count(*) FROM forge_audit').fetchone()[0]==4
  assert (p/'FORGE.sqlite').stat().st_mode&0o077==0;assert (p/'nodered-config.json').stat().st_mode&0o077==0
  print('PASS optional loopback auth, bearer separation, CSRF, permission CAS, protected table, revocation, transaction audit, no values/tokens, file modes, SQLite')
 finally:proc.terminate();proc.wait(timeout=5)

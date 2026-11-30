"""Actual HTTP/SQLite and permissions, no Node-RED runtime required."""
import tempfile,pathlib,shutil,subprocess,sys,socket,time,json,urllib.request,urllib.error,uuid,sqlite3,base64,hashlib
ROOT=pathlib.Path(__file__).parent
with tempfile.TemporaryDirectory() as tmp:
 p=pathlib.Path(tmp)
 for n in ('FORGE_Server.py','FORGE_NodeRED.py','delta_sync.py','formula_validation.py','factory_validation.py','FORGE_Studio_1.0.html','nodered-panel.html'):shutil.copy(ROOT/n,p/n)
 with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
 proc=subprocess.Popen([sys.executable,str(p/'FORGE_NodeRED.py'),'--port',str(port),'--auth','--no-browser'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
 def req(path,body=None,headers=None,raw=False):
  q=urllib.request.Request(f'http://127.0.0.1:{port}'+path,data=body if raw else None if body is None else json.dumps(body).encode(),headers={'Content-Type':'application/octet-stream' if raw else 'application/json','X-Forge-Write':'1',**(headers or {})})
  try:
   with urllib.request.urlopen(q,timeout=10) as r:return r.status,r.read()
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
  data=b'Private PDF-like binary\x00\xff';h=hashlib.sha256(data).hexdigest();url='/api/documents/blob?hash='+h
  st={'format':'forge-studio','version':1,'revision':0,'settings':{'theme':'dark'},'apps':[{'id':'a','name':'App','tables':[{'id':'t','name':'Tasks','fields':[{'id':'f','name':'Title','type':'text'}],'records':[{'id':'r','values':{'f':'old'}}]},{'id':'secret','name':'Secret','fields':[],'records':[{'id':'s','values':{}}]}]}]}
  assert get('/api/workspace',{'workspace':st,'baseRevision':None})['revision']==0
  assert req(url,data,ui,True)[0]==409
  st['documents']=[{'id':'d','title':'Report','links':[{'tableId':'t','recordId':'r'}],'versions':[{'id':'v','hash':h,'size':len(data),'name':'test.bin','mime':'application/octet-stream','createdAt':'2026-11-29','text':'original'}]},{'id':'d2','title':'Multi','links':[{'tableId':'t','recordId':'r'},{'tableId':'secret','recordId':'s'}],'versions':[{'id':'v2','hash':h,'size':len(data),'name':'duplicate.bin','mime':'application/octet-stream','createdAt':'2026-11-29','text':''}]}]
  assert get('/api/workspace',{'workspace':st,'baseRevision':0})['revision']==1
  assert req(url,data,{},True)[0]==401;assert req(url,b'wrong',ui,True)[0]==400
  assert json.loads(req(url,data,ui,True)[1])['created'];assert not json.loads(req(url,data,ui,True)[1])['created'];assert req(url,headers=ui)==(200,data)
  assert get('/api/documents/inventory')['files']=={h:len(data)}
  assert req(url,headers=machine)[0]==401
  assert get('/api/nodered/documents',headers=machine)['documents']==[]
  status=get('/api/security/status');get('/api/security/permissions',{'revision':status['permissions']['revision'],'tables':{'t':'read'}})
  assert [d['id'] for d in get('/api/nodered/documents',headers=machine)['documents']]==['d']
  assert req('/api/nodered/document/blob?document=d&version=v',headers=machine)==(200,data);assert req('/api/nodered/document/blob?document=d2&version=v2',headers=machine)[0]==403
  body={'document':'d','version':'v','text':'Processed document','baseRevision':1};get('/api/nodered/document/text',body,machine,403)
  status=get('/api/security/status');get('/api/security/permissions',{'revision':status['permissions']['revision'],'tables':{'t':'write'}})
  assert get('/api/nodered/document/text',body,machine)['revision']==2;get('/api/nodered/document/text',body,machine,409)
  assert get('/api/workspace')['documents'][0]['versions'][0]['text']=='Processed document'
  # DB snapshot includes metadata and binary bytes.
  code,raw=req('/api/database',headers=ui);assert code==200;(p/'copy.sqlite').write_bytes(raw)
  with sqlite3.connect(p/'copy.sqlite') as db:assert db.execute('SELECT content FROM forge_document_blobs WHERE hash=?',(h,)).fetchone()[0]==data;assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
  with sqlite3.connect(p/'FORGE.sqlite') as db:db.execute('UPDATE forge_document_blobs SET content=? WHERE hash=?',(b'x'*len(data),h))
  assert req(url,headers=ui)[0]==500
  print('PASS actual HTTP/SQLite: additive migration, metadata-first upload, hash verification, deduplication, authenticated downloads, multi-link permissions, revision-bound Node-RED text processing, SQLite backup, corrupt blob rejection')
 finally:proc.terminate();proc.wait(timeout=5)

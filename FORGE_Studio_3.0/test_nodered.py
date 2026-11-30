"""HTTP gateway integration test with a mock Node-RED endpoint (no actual runtime)."""
import base64, json, os, pathlib, shutil, socket, sqlite3, subprocess, sys, tempfile, threading, time, urllib.request, urllib.error, uuid
from http.server import BaseHTTPRequestHandler, HTTPServer
ROOT=pathlib.Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as tmp:
 p=pathlib.Path(tmp)
 for n in ['FORGE_NodeRED.py','FORGE_Server.py','delta_sync.py','factory_validation.py','formula_validation.py','FORGE_Studio_1.0.html','nodered-panel.html']:
  shutil.copy(ROOT/n,p/n)
 class Mock(BaseHTTPRequestHandler):
  def do_POST(self):
   assert self.path=='/forge/ping';assert self.headers['Authorization']=='Bearer '+(p/'FORGE_NodeRED_FLOW.token').read_text().strip()
   assert json.loads(self.rfile.read(int(self.headers['Content-Length'])))=={'message':'test'}
   body=b'{"ok":true}';self.send_response(200);self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
  def log_message(self,*_):pass
 mock=HTTPServer(('127.0.0.1',0),Mock);threading.Thread(target=mock.serve_forever,daemon=True).start()
 cfg={'port':mock.server_port,'tables':{},'flows':{'ping':'/forge/ping'}};(p/'nodered-config.json').write_text(json.dumps(cfg))
 with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
 proc=subprocess.Popen([sys.executable,str(p/'FORGE_NodeRED.py'),'--port',str(port),'--no-browser'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
 url=f'http://127.0.0.1:{port}'
 def req(route,data=None,headers=None):
  hdr={'Content-Type':'application/json'};hdr.update(headers or {})
  r=urllib.request.Request(url+route,data=None if data is None else json.dumps(data).encode(),headers=hdr)
  try:
   with urllib.request.urlopen(r,timeout=5) as a:return a.status,a.read()
  except urllib.error.HTTPError as e:return e.code,e.read()
 try:
  for _ in range(50):
   try:assert req('/nodered')[0]==200;break
   except OSError:time.sleep(.1)
  else:raise RuntimeError('Gateway not started')
  token=(p/'FORGE_NodeRED_API.token').read_text().strip();auth={'Authorization':'Bearer '+token};ui={'X-Forge-Write':'1'}
  assert req('/api/nodered/catalog')[0]==403
  assert req('/api/nodered/catalog',headers={**auth,'Origin':'https://evil.example'})[0]==403
  assert req('/api/nodered/catalog',headers=auth)[0]==409
  st={'format':'forge-studio','version':1,'revision':0,'apps':[{'id':'a','name':'App','tables':[{'id':'t','name':'Tasks','fields':[{'id':'f','name':'Title','type':'text','required':True},{'id':'n','name':'Number','type':'number'},{'id':'fx','name':'Calc','type':'formula','expression':'[n]*2','resultType':'number'}],'records':[]},{'id':'private','name':'Private','fields':[],'records':[]}]}]}
  assert req('/api/workspace',{'workspace':st,'baseRevision':None},ui)[0]==200
  assert json.loads(req('/api/nodered/catalog',headers=auth)[1])['tables']==[]
  cfg['tables']={'t':'read'};(p/'nodered-config.json').write_text(json.dumps(cfg))
  assert [t['id'] for t in json.loads(req('/api/nodered/catalog',headers=auth)[1])['tables']]==['t']
  assert req('/api/nodered/records?table=private',headers=auth)[0]==403
  rid=str(uuid.uuid4());body={'table':'t','operation':'create','id':rid,'values':{'f':'New','n':7},'baseRevision':0}
  assert req('/api/nodered/record',body,auth)[0]==403
  cfg['tables']['t']='write';(p/'nodered-config.json').write_text(json.dumps(cfg))
  for bad in ({'f':'','n':7},{'f':'New','n':'7'},{'f':'New','fx':14},{'f':'New','unknown':1}):assert req('/api/nodered/record',{**body,'values':bad},auth)[0]==400
  assert req('/api/nodered/record',body,auth)[0]==200
  assert req('/api/nodered/record',body,auth)[0]==409
  assert req('/api/nodered/record',{**body,'baseRevision':1},auth)[0]==409
  assert req('/api/nodered/record',{**body,'operation':'update','values':{'n':9},'baseRevision':1},auth)[0]==200
  state=json.loads(req('/api/workspace')[1]);assert state['revision']==2 and state['apps'][0]['tables'][0]['records'][0]['values']=={'f':'New','n':9}
  assert json.loads(req('/api/nodered/records?table=t',headers=auth)[1])['total']==1
  assert req('/api/nodered/record',{**body,'operation':'delete','baseRevision':2},auth)[0]==400
  assert req('/api/nodered/trigger',{'flow':'ping','payload':{'message':'test'}})[0]==403
  assert req('/api/nodered/trigger',{'flow':'http://example.com','payload':{}},ui)[0]==502
  assert json.loads(req('/api/nodered/trigger',{'flow':'ping','payload':{'message':'test'}},ui)[1])['status']==200
  assert b'window.FORGE_NODE_RED=true' in req('/')[1]
  with sqlite3.connect(p/'FORGE.sqlite') as db:assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
  assert len(list((p/'Backups').glob('*.sqlite')))==2
  print('PASS: Node-RED gateway HTTP, token/origin, deny-by-default, scoped reads, read-only, typed writes, stale revision, duplicate IDs, no delete, mock outgoing trigger, SQLite & backups')
 finally:
  proc.terminate();proc.wait(timeout=5);mock.shutdown();mock.server_close()

"""Real authenticated HTTP and SQLite, blocked model fixture, worker + recovery safety."""
import base64, hashlib, http.client, json, os, pathlib, shutil, socket, sqlite3, subprocess, sys, tempfile, threading, time, urllib.request, urllib.error
from http.server import HTTPServer,BaseHTTPRequestHandler
import platform_hardening as h
ROOT=pathlib.Path(__file__).parent;calls=[];entered=threading.Event();release=threading.Event()
class Mock(BaseHTTPRequestHandler):
 def log_message(self,*a):pass
 def do_POST(self):
  calls.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))));entered.set();release.wait(10)
  raw=b'{"message":{"content":"Test [S1]"}}';self.send_response(200);self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
provider=HTTPServer(('127.0.0.1',0),Mock);threading.Thread(target=provider.serve_forever,daemon=True).start()
with tempfile.TemporaryDirectory() as td:
 p=pathlib.Path(td)
 for n in ['FORGE_Server.py','FORGE_NodeRED.py','FORGE_Hardened.py','platform_hardening.py','delta_sync.py','formula_validation.py','factory_validation.py','intelligence_gateway.py','agent_gateway.py','FORGE_Studio_1.0.html']:shutil.copy(ROOT/n,p/n)
 key=os.urandom(32);h.private_write(p/'backup.key',key)
 with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
 env=dict(os.environ,FORGE_BACKGROUND_ENABLE='1',FORGE_AI_ENABLE='1',FORGE_AI_CHAT_MODELS='fixture',FORGE_AI_PORT=str(provider.server_port),FORGE_AGENT_ENABLE='1',FORGE_BACKUP_KEY_FILE=str(p/'backup.key'))
 proc=subprocess.Popen([sys.executable,str(p/'FORGE_Hardened.py'),'--port',str(port),'--no-browser'],env=env,stdout=open(p/'server.log','w'),stderr=subprocess.STDOUT)
 def call(path,body=None,headers=None):
  q=urllib.request.Request(f'http://127.0.0.1:{port}'+path,data=None if body is None else json.dumps(body).encode(),headers={'Content-Type':'application/json',**(headers or {})})
  try:
   with urllib.request.urlopen(q,timeout=4) as r:return r.status,r.read()
  except urllib.error.HTTPError as e:return e.code,e.read()
 def req(path,body=None,code=200):
  status,raw=call(path,body,auth);assert status==code,(path,status,raw);return json.loads(raw) if raw else None
 try:
  for _ in range(80):
   try:
    if call('/api/hardening/health')[0]==401:break
   except OSError:time.sleep(.1)
  else:raise AssertionError((p/'server.log').read_text())
  auth={'Authorization':'Basic '+base64.b64encode(('forge:'+(p/'FORGE_Passwort.txt').read_text().strip()).encode()).decode(),'X-Forge-Write':'1'}
  assert req('/api/hardening/health')['schema']==29
  assert call('/api/hardening/health',headers={**auth,'Origin':'https://bad.invalid'})[0]==403
  # raw duplicate Authorization and ambiguous body framing rejected
  for extra in [f'Authorization: {auth["Authorization"]}\r\n','Transfer-Encoding: chunked\r\n']:
   with socket.create_connection(('127.0.0.1',port),timeout=4) as s:
    s.sendall((f'GET /api/hardening/health HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nAuthorization: {auth["Authorization"]}\r\n'+extra+'Connection: close\r\n\r\n').encode());assert b' 400 ' in s.recv(1024)
  w={'format':'forge-studio','version':1,'revision':0,'settings':{'theme':'dark'},'apps':[]};req('/api/workspace',{'baseRevision':None,'workspace':w});req('/api/workspace',{'baseRevision':0,'workspace':w})
  files=list((p/'Backups').glob('*.forgebackup'));assert len(files)==1 and not list((p/'Backups').glob('*.sqlite'));assert h.verify_bytes(h.read_backup(files[0],key))['revision']==0
  sources=[{'label':'S1','ref':'wiki:x','title':'Test','excerpt':'Source'}];x={'operation':'chat','model':'fixture','mode':'chat','question':'Test?','sources':sources}
  assert call('/api/hardening/ai',x,{'Authorization':auth['Authorization']})[0]==403
  req('/api/hardening/ai',dict(x,model='not-allowed'),400);assert not calls
  ticket=req('/api/hardening/ai',x,202);assert entered.wait(3);assert req('/api/hardening/health')['workerActive']=='ai';req('/api/hardening/ai',x,409)
  # A workspace read and write complete while provider is held.
  assert req('/api/workspace')['revision']==1;req('/api/workspace',{'baseRevision':1,'workspace':w})
  release.set()
  for _ in range(50):
   status=req('/api/hardening/ai?id='+ticket['id'])
   if status['status']!='running':break
   time.sleep(.1)
  assert status['status']=='succeeded' and status['result']['citations']==['S1'] and len(calls)==1
  release.clear();entered.clear()
  plan={'name':'Job','profile':'executive','question':'Test?','sources':sources,'steps':[{'tool':'ollama.chat','target':'fixture','mode':'chat','instruction':'Test','previous':False}],'revision':2}
  j=req('/api/agents/create',plan);jid=j['id'];preview=req('/api/agents/preview?id='+jid);data={'id':jid,'digest':preview['digest']};req('/api/agents/execute',data,400);req('/api/agents/approve',data)
  assert req('/api/agents/execute',data)['status']=='running';assert entered.wait(3)
  assert req('/api/agents/job?id='+jid)['job']['status']=='running';req('/api/agents/execute',data,409);req('/api/agents/cancel',{'id':jid},409);assert req('/api/workspace')['revision']==2
  release.set()
  for _ in range(50):
   j=req('/api/agents/job?id='+jid)['job']
   if j['status']!='running':break
   time.sleep(.1)
  assert j['status']=='succeeded' and len(calls)==2;req('/api/agents/execute',data,400)
  assert req('/api/hardening/health')['backupEncryption']=='AES-256-GCM';assert req('/api/workspace')['revision']==2
  print('PASS authenticated HTTP, ambiguous headers, encrypted automatic SQLite snapshot, nonblocking single worker, persistent agent start, no replay, active cancellation refused, unchanged agent workspace')
 finally:
  release.set();proc.terminate();proc.wait(timeout=5);provider.shutdown();provider.server_close()

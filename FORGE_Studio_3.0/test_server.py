import tempfile, pathlib, shutil, subprocess, time, urllib.request, urllib.error, json, sqlite3, socket, ssl, base64, os
root=pathlib.Path(__file__).parent
with tempfile.TemporaryDirectory() as d:
 p=pathlib.Path(d)
 for name in ['FORGE_Server.py','delta_sync.py','formula_validation.py','factory_validation.py','FORGE_Studio_1.0.html','sw.js','manifest.webmanifest','icon-192.png','icon-512.png']:shutil.copy(root/name,p/name)
 sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];sock.close()
 proc=subprocess.Popen([__import__('sys').executable,str(p/'FORGE_Server.py'),'--port',str(port),'--no-browser'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
 url=f'http://127.0.0.1:{port}'
 def call(path,body=None,headers=None):
  req=urllib.request.Request(url+path,data=None if body is None else json.dumps(body).encode(),headers=headers or {'Content-Type':'application/json','X-Forge-Write':'1'})
  try:
   with urllib.request.urlopen(req,timeout=5) as r:return r.status,r.read()
  except urllib.error.HTTPError as e:return e.code,e.read()
 try:
  for _ in range(30):
   try:assert call('/')[0]==200;break
   except OSError:time.sleep(.1)
  assert call('/api/workspace')==(200,b'')
  state={'format':'forge-studio','version':1,'revision':0,'settings':{'theme':'dark'},'apps':[{'id':'a','name':'Test','tables':[{'id':'t','name':'Kontakte','fields':[{'id':'f','name':'Name','type':'text'}],'records':[{'id':'r','values':{'f':'Erster'}}]}]}]}
  assert call('/api/workspace',{'baseRevision':None,'workspace':state})[0]==200
  assert json.loads(call('/api/workspace')[1])['revision']==0
  state['apps'][0]['tables'][0]['records'][0]['values']['f']='Zweiter'
  state['apps'][0]['tables'][0]['fields'].append({'id':'fx','name':'Berechnet','type':'formula','resultType':'text','expression':'[f]','required':False})
  assert call('/api/workspace',{'baseRevision':0,'workspace':state})[0]==200
  state['apps'][0]['tables'][0]['records'][0]['values']['f']='Veraltet'
  assert call('/api/workspace',{'baseRevision':0,'workspace':state})[0]==409
  current=json.loads(call('/api/workspace')[1]);assert current['revision']==1 and current['apps'][0]['tables'][0]['records'][0]['values']['f']=='Zweiter'
  for expression in ['[fx]', '[missing]', 'globalThis.fetch("x")', '1+', 'LOOKUP([f], "f")']:
   state['apps'][0]['tables'][0]['fields'][-1]['expression']=expression
   assert call('/api/workspace',{'baseRevision':1,'workspace':state})[0]==400,expression
  assert json.loads(call('/api/workspace')[1])['revision']==1
  state['apps'][0]['tables'][0]['fields'][-1]['expression']='[f]'
  print('PASS server formula validation rejects cycles, missing refs and invalid grammar')
  assert call('/api/workspace',{'baseRevision':1,'workspace':state},{'Content-Type':'application/json'})[0]==403
  assert call('/api/workspace',headers={'Host':'evil.test'})[0]==403
  assert call('/api/workspace',headers={'Origin':'https://evil.test'})[0]==403
  status,raw=call('/api/database');assert status==200 and raw.startswith(b'SQLite format 3\x00');(p/'export.sqlite').write_bytes(raw)
  with sqlite3.connect(p/'export.sqlite') as db:assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
  old=list((p/'Backups').glob('*.sqlite'));assert len(old)==1
  with sqlite3.connect(old[0]) as db:assert json.loads(db.execute('SELECT value_json FROM forge_values').fetchone()[0])=='Erster'
  print('PASS: read, write, revision conflict, data preservation, CSRF, host/origin rejection, SQLite export, backup')
 finally:proc.terminate();proc.wait(timeout=5)
 # Test TLS CA creation and authentication on an actual private interface, if available.
 ip=socket.gethostbyname(socket.gethostname());print('LAN IP',ip)
 sock=socket.socket();sock.bind((ip,0));port=sock.getsockname()[1];sock.close()
 proc=subprocess.Popen([__import__('sys').executable,str(p/'FORGE_Server.py'),'--lan',ip,'--port',str(port),'--no-browser'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
 try:
  for _ in range(100):
   if (p/'FORGE_Passwort.txt').exists():break
   if proc.poll() is not None:raise RuntimeError(proc.stdout.read().decode())
   time.sleep(.1)
  ctx=ssl.create_default_context(cafile=str(p/'TLS/FORGE_CA.crt'));opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPSHandler(context=ctx));url=f'https://{ip}:{port}'
  try:opener.open(url+'/',timeout=5);raise AssertionError('auth missing')
  except urllib.error.HTTPError as e:assert e.code==401
  password=(p/'FORGE_Passwort.txt').read_text().strip();auth='Basic '+base64.b64encode(('forge:'+password).encode()).decode();req=urllib.request.Request(url+'/api/workspace',headers={'Authorization':auth})
  with opener.open(req,timeout=5) as r:assert json.loads(r.read())['revision']==1
  print('PASS: HTTPS trust chain, IP SAN, unauthorized rejected, authorized SQLite read')
 finally:proc.terminate();proc.wait(timeout=5)

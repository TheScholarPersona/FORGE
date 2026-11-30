"""Real HTTP and SQLite; provider and Node-RED are loopback stubs."""
import os,sys,json,subprocess,tempfile,pathlib,shutil,socket,time,threading,base64,urllib.request,urllib.error,sqlite3
from http.server import HTTPServer,BaseHTTPRequestHandler
ROOT=pathlib.Path(__file__).parent;calls=[]
class Mock(BaseHTTPRequestHandler):
 def log_message(self,*a):pass
 def do_POST(self):
  x=json.loads(self.rfile.read(int(self.headers['Content-Length'])));calls.append((self.path,x,dict(self.headers)))
  if self.path=='/forge/fail':self.send_response(503);self.end_headers();return
  out={'message':{'content':'Ergebnis [S1] [S99] <script>no</script>'}} if self.path=='/api/chat' else {'accepted':True,'executionId':x['executionId']}
  raw=json.dumps(out).encode();self.send_response(200);self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
provider=HTTPServer(('127.0.0.1',0),Mock);threading.Thread(target=provider.serve_forever,daemon=True).start()
with tempfile.TemporaryDirectory() as tmp:
 p=pathlib.Path(tmp)
 for n in ['FORGE_Server.py','FORGE_NodeRED.py','delta_sync.py','formula_validation.py','factory_validation.py','intelligence_gateway.py','agent_gateway.py','FORGE_Studio_1.0.html']:shutil.copy(ROOT/n,p/n)
 cfg={'port':provider.server_port,'tables':{},'flows':{'review':'/forge/review','fail':'/forge/fail','forbidden':'/forge/no'}};(p/'nodered-config.json').write_text(json.dumps(cfg))
 with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
 env=dict(os.environ,FORGE_AGENT_ENABLE='1',FORGE_AGENT_FLOWS='review,fail',FORGE_AI_ENABLE='1',FORGE_AI_CHAT_MODELS='fixture',FORGE_AI_PORT=str(provider.server_port))
 def req(path,body=None,headers=None):
  q=urllib.request.Request(f'http://127.0.0.1:{port}'+path,data=None if body is None else json.dumps(body).encode(),headers={'Content-Type':'application/json',**(headers or {})})
  try:
   with urllib.request.urlopen(q,timeout=12) as r:return r.status,r.read()
  except urllib.error.HTTPError as e:return e.code,e.read()
 def start():
  proc=subprocess.Popen([sys.executable,str(p/'FORGE_NodeRED.py'),'--port',str(port),'--auth','--no-browser'],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
  for _ in range(80):
   try:
    if req('/api/agents/status')[0]==401:return proc
   except OSError:time.sleep(.1)
  proc.terminate();raise RuntimeError('server start failed')
 proc=start()
 try:
  auth={'Authorization':'Basic '+base64.b64encode(('forge:'+(p/'FORGE_Passwort.txt').read_text().strip()).encode()).decode(),'X-Forge-Write':'1'}
  def get(route):
   c,b=req('/api/agents/'+route,headers=auth);assert c==200,(c,b);return json.loads(b)
  def post(route,x,expect=200):
   c,b=req('/api/agents/'+route,x,auth);assert c==expect,(route,c,b);return json.loads(b)
  workspace={'format':'forge-studio','version':1,'revision':0,'settings':{'theme':'dark'},'apps':[{'id':'a','name':'Test','tables':[{'id':'t','name':'Records','fields':[{'id':'f','name':'Name','type':'text'}],'records':[{'id':'r','values':{'f':'Test'}}]}]}]}
  assert req('/api/workspace',{'baseRevision':None,'workspace':workspace},auth)[0]==200
  before=req('/api/workspace',headers=auth)[1];assert get('status')['flows']==['review','fail']
  src=[{'label':'S1','ref':'wiki:x','title':'Quelle','excerpt':'Vertraulicher Testtext'}]
  step={'tool':'ollama.chat','target':'fixture','mode':'executive','instruction':'Analysieren','previous':False}
  flow={'tool':'nodered.flow','target':'review','mode':'chat','instruction':'Prüfen','previous':True}
  plan={'name':'Test','profile':'executive','question':'Status?','sources':src,'steps':[step,flow],'revision':0}
  assert req('/api/agents/create',plan,{'Authorization':auth['Authorization']})[0]==403
  assert req('/api/agents/create',plan,{**auth,'Origin':'https://bad.invalid'})[0]==403
  post('create',{**plan,'steps':[dict(step,tool='shell')]},400);post('create',{**plan,'steps':[dict(flow,target='forbidden',previous=False)]},400);post('create',{**plan,'steps':[step]*7},400)
  j=post('create',plan);jid=j['id'];assert j['status']=='pending' and not calls
  preview=get('preview?id='+jid);assert preview['payload']['sources']==src
  post('execute',{'id':jid,'digest':preview['digest']},400);post('approve',{'id':jid,'digest':'x'},400);assert not calls
  post('approve',{'id':jid,'digest':preview['digest']});assert not calls
  proc.terminate();proc.wait();proc=start();assert get('job?id='+jid)['job']['status']=='approved'
  j=post('execute',{'id':jid,'digest':preview['digest']});assert j['status']=='pending' and j['steps'][0]['result']['unknownCitations']==['S99'];assert len(calls)==1 and calls[0][0]=='/api/chat';assert 'tools' not in calls[0][1] and 'Authorization' not in calls[0][2]
  post('execute',{'id':jid,'digest':preview['digest']},400);assert len(calls)==1
  p2=get('preview?id='+jid);assert 'Ergebnis [S1]' in p2['payload']['question'];assert p2['payload']['executionId']==jid+':2'
  post('approve',{'id':jid,'digest':p2['digest']});cfg['flows']['review']='/forge/changed';(p/'nodered-config.json').write_text(json.dumps(cfg));post('execute',{'id':jid,'digest':p2['digest']},400);assert len(calls)==1
  cfg['flows']['review']='/forge/review';(p/'nodered-config.json').write_text(json.dumps(cfg));post('revoke',{'id':jid});post('execute',{'id':jid,'digest':p2['digest']},400);post('approve',{'id':jid,'digest':p2['digest']});j=post('execute',{'id':jid,'digest':p2['digest']});assert j['status']=='succeeded' and calls[-1][1]==p2['payload'] and calls[-1][2]['Authorization'].startswith('Bearer ')
  post('execute',{'id':jid,'digest':p2['digest']},400);assert len(calls)==2
  fail=post('create',{**plan,'steps':[dict(flow,target='fail',previous=False)]});fid=fail['id'];pv=get('preview?id='+fid);post('approve',{'id':fid,'digest':pv['digest']});assert post('execute',{'id':fid,'digest':pv['digest']})['status']=='uncertain';post('execute',{'id':fid,'digest':pv['digest']},400);assert len(calls)==3;post('cancel',{'id':fid});post('delete',{'id':fid})
  # Simulate interruption after step.started was committed, before final response.
  crash=post('create',{**plan,'steps':[step]});cid=crash['id'];pv=get('preview?id='+cid);post('approve',{'id':cid,'digest':pv['digest']})
  proc.terminate();proc.wait()
  with sqlite3.connect(p/'FORGE.sqlite') as db:
   c=json.loads(db.execute('SELECT body FROM forge_agent_jobs WHERE id=?',(cid,)).fetchone()[0]);c['status']=c['steps'][0]['status']='running';db.execute('UPDATE forge_agent_jobs SET body=? WHERE id=?',(json.dumps(c),cid))
  proc=start();post('execute',{'id':cid,'digest':pv['digest']},400);assert len(calls)==3;post('cancel',{'id':cid})
  assert req('/api/workspace',headers=auth)[1]==before
  code,raw=req('/api/database',headers=auth);assert code==200;(p/'snapshot.sqlite').write_bytes(raw)
  with sqlite3.connect(p/'snapshot.sqlite') as db:assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok';assert db.execute('SELECT COUNT(*) FROM forge_agent_jobs').fetchone()[0]==2;assert db.execute('SELECT COUNT(*) FROM forge_agent_log').fetchone()[0]>5
  print('PASS actual authenticated HTTP/SQLite: persistent approval across restart, step-by-step execution, digest/config checks, no duplicate dispatch, previous output review, flow failure/crash no replay, revoke/cancel/delete, snapshot and unchanged workspace')
 finally:
  proc.terminate();proc.wait(timeout=5);provider.shutdown();provider.server_close()

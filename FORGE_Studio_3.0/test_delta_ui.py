"""Chromium UI with actual loopback server bridged by Playwright, simulated browser persistence."""
import pathlib,tempfile,shutil,subprocess,sys,socket,time,json,urllib.request,urllib.error,copy,os
from playwright.sync_api import sync_playwright
root=pathlib.Path(__file__).parent
html=(root/'FORGE_Studio_1.0.html').read_text();i=html.index('const serverMode=');j=html.index(';',i);html=html[:i]+'const serverMode=true'+html[j:]
state={'format':'forge-studio','version':1,'revision':0,'updatedAt':'2026-11-28T00:00:00Z','settings':{'theme':'dark'},'apps':[{'id':'a','name':'Test','description':'','tables':[{'id':'t','name':'Test','fields':[{'id':'f','name':'Name','type':'text'},{'id':'g','name':'Status','type':'text'}],'records':[{'id':'r','values':{'f':'First','g':'open'}},{'id':'s','values':{'f':'Second','g':'open'}}]}]}]}
with tempfile.TemporaryDirectory() as tmp:
 p=pathlib.Path(tmp)
 for n in ('FORGE_Server.py','delta_sync.py','formula_validation.py','factory_validation.py','FORGE_Studio_1.0.html'):shutil.copy(root/n,p/n)
 with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
 proc=subprocess.Popen([sys.executable,str(p/'FORGE_Server.py'),'--port',str(port),'--no-browser'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
 def req(path,body=None):
  q=urllib.request.Request(f'http://127.0.0.1:{port}'+path,data=body.encode() if body is not None else None,headers={'Content-Type':'application/json','X-Forge-Write':'1'})
  try:
   with urllib.request.urlopen(q,timeout=5) as r:return r.status,r.read().decode()
  except urllib.error.HTTPError as e:return e.code,e.read().decode()
 def transport(source,path,options):
  status,body=req(path,options.get('body'));return {'status':status,'body':body}
 try:
  for _ in range(60):
   try:
    if req('/api/workspace')[0]==200:break
   except OSError:time.sleep(.1)
  else:raise RuntimeError('server not started')
  assert req('/api/workspace',json.dumps({'baseRevision':None,'workspace':state}))[0]==200
  with sync_playwright() as pw:
   b=pw.chromium.launch(executable_path=os.environ.get('FORGE_CHROMIUM') or shutil.which('chromium'),args=['--no-sandbox','--disable-dev-shm-usage']);errs=[]
   def make(envelope):
    page=b.new_page(accept_downloads=True);page.set_default_timeout(12000);page.on('pageerror',lambda e:errs.append(str(e)));page.on('dialog',lambda d:d.accept());page.expose_binding('transport',transport)
    pre='''<script>window.FORGE_DELTA=true;let store={'forge.shared.offline.v4':%s};let disconnected=false,loseNext=false,posts=[];Object.defineProperty(window,'localStorage',{value:{getItem:k=>store[k]??null,setItem:(k,v)=>store[k]=v}});window.fetch=async(p,o={})=>{if(disconnected)throw Error('offline');if(p==='/api/sync'&&o.method==='POST')posts.push(JSON.parse(o.body));const r=await transport(p,{method:o.method,body:o.body});if(loseNext&&p==='/api/sync'&&o.method==='POST'){loseNext=false;throw Error('lost response after commit')}return new Response(r.body,{status:r.status})};</script>'''%json.dumps(json.dumps(envelope))
    page.set_content(html.replace('<script id="embeddedEngine"',pre+'<script id="embeddedEngine"',1));page.wait_for_function("typeof repo!=='undefined' && !refreshing && !!repo.adapter.envelope.cursor");return page
   initial={'version':1,'base':state,'local':state};a=make(initial);z=make(initial)
   assert a.evaluate('repo.adapter.envelope.device.id')!=z.evaluate('repo.adapter.envelope.device.id')
   a.evaluate("disconnected=true;repo.commit(s=>s.apps[0].tables[0].records[0].values.f='Offline A')");a.evaluate('disconnected=false;loseNext=true');a.evaluate('refreshServer(true)');a.wait_for_function('!refreshing && !!repo.adapter.envelope.outbox');queued=a.evaluate('repo.adapter.envelope.outbox.request');assert len(a.evaluate('posts'))==1
   assert json.loads(req('/api/workspace')[1])['revision']==1
   # Further edits and browser reopen retain exact pending batch, not a new change ID.
   a.evaluate("disconnected=true;repo.commit(s=>s.apps[0].tables[0].records[1].values.g='later')");saved=a.evaluate("JSON.parse(store['forge.shared.offline.v4'])");assert saved['outbox']['request']==queued;a.close()
   a=make(saved);a.wait_for_function('!refreshing && !repo.adapter.envelope.outbox');assert a.evaluate('posts[0]')==queued;assert a.evaluate("S().apps[0].tables[0].records[1].values.g")=='later';assert a.evaluate('repo.adapter.pending()');a.evaluate('refreshServer(true)');a.wait_for_function('!refreshing && !repo.adapter.pending()');assert json.loads(req('/api/workspace')[1])['revision']==2
   z.evaluate('refreshServer(true)');assert z.evaluate("S().apps[0].tables[0].records[0].values.f")=='Offline A';assert z.evaluate("S().apps[0].tables[0].records[1].values.g")=='later';assert z.evaluate('deltaStats.last').startswith('2 Revision');print('PASS real server through simulated browser transport: offline queue, response loss, reopen, identical stable batch retry, later edits, delta download')
   # Two simultaneous field conflicts, pick local field f and remote g.
   z.evaluate("disconnected=true;repo.commit(s=>{s.apps[0].tables[0].records[0].values.f='Z local';s.apps[0].tables[0].records[0].values.g='Z status'})")
   a.evaluate("repo.commit(s=>{s.apps[0].tables[0].records[0].values.f='A local';s.apps[0].tables[0].records[0].values.g='A status'})");a.evaluate('refreshServer(true)');assert not a.evaluate('repo.adapter.pending()')
   z.evaluate('disconnected=false;refreshServer(true)');z.wait_for_function('!refreshing && repo.adapter.conflict?.conflicts.length===2');z.evaluate('conflictDialog()');assert z.get_by_role('dialog').get_by_text('Konflikte einzeln auflösen').is_visible();paths=z.evaluate('repo.adapter.conflict.conflicts.map(c=>c.path)');
   for idx,path in enumerate(paths):z.locator(f'input[name=choice{idx}][value={"local" if path.endswith("/f") else "remote"}]').check()
   z.get_by_role('button',name='Auswahl übernehmen').click();z.wait_for_function('!refreshing && !repo.adapter.pending() && !repo.adapter.conflict');row=json.loads(req('/api/workspace')[1])['apps'][0]['tables'][0]['records'][0];assert row['values']=={'f':'Z local','g':'A status'},row
   z.locator('[data-act="settings"]').click();assert z.get_by_text('Sync Control Center',exact=True).is_visible();z.screenshot(path='sync-screenshot.png',full_page=True);assert not errs,errs;print('PASS two independent field decisions, synchronized result, Sync Control Center');b.close()
 finally:proc.terminate();proc.wait(timeout=5)

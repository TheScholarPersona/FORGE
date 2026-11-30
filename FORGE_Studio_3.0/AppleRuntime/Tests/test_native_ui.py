"""Chromium simulates WK reply bridge, backed by actual Swift/SQLite subprocess. Not a WebKit test."""
import base64,json,os,pathlib,shutil,subprocess,sys,tempfile
from playwright.sync_api import sync_playwright
root=pathlib.Path(__file__).resolve().parents[2]
html=(root/'FORGE_Studio_1.0.html').read_text()
state={'format':'forge-studio','version':1,'revision':1,'updatedAt':'2026-11-28T00:00:00Z','settings':{'theme':'dark'},'apps':[{'id':'a','name':'Native Test','description':'','tables':[{'id':'t','name':'Tabelle','fields':[{'id':'f','name':'Name','type':'text'}],'records':[{'id':'r','values':{'f':'Original'}}]}]}]}
class RPC:
 def __init__(self,exe,db,mode):
  self.proc=subprocess.Popen([exe,'--rpc',str(db),mode],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,encoding='utf-8');self.exports=[];self.calls=[]
 def call(self,msg):
  self.proc.stdin.write(json.dumps(msg,ensure_ascii=False)+'\n');self.proc.stdin.flush();line=self.proc.stdout.readline();assert line,'Swift process closed';d=json.loads(line)
  if 'error' in d:raise RuntimeError(d['error'])
  return d['result']
 def bridge(self,source,msg):
  self.calls.append(msg['op'])
  if msg['op']=='hello':return 1
  if msg['op']=='export':self.exports.append(msg);return True
  return self.call(msg)
 def close(self):self.proc.stdin.close();self.proc.wait(timeout=5)
def row(rpc,key):return rpc.call({'op':'getMany','keys':[key]})[0]
def seed(rpc,key,raw):rpc.call({'op':'casMany','changes':[{'key':key,'expected':None,'next':{'key':key,'rev':0,'raw':json.dumps(raw,ensure_ascii=False)}}]})
with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
 db=pathlib.Path(tmp)/'primary.sqlite';exe=sys.argv[1];rpc=RPC(exe,db,'local');seed(rpc,'forge.studio.v1',state)
 b=pw.chromium.launch(executable_path=os.environ.get('FORGE_CHROMIUM') or shutil.which('chromium'),args=['--no-sandbox','--disable-dev-shm-usage']);errors=[]
 def make(rpc,server=False):
  p=b.new_page();p.set_default_timeout(10000);p.on('pageerror',lambda e:errors.append(str(e)));p.on('dialog',lambda d:d.accept());p.expose_binding('nativeRPC',rpc.bridge)
  pre='''<script>window.FORGE_NATIVE_HOST=1;window.webkit={messageHandlers:{forgeNative:{postMessage:msg=>nativeRPC(msg)}}};Object.defineProperty(window,'localStorage',{value:{getItem(){throw Error('legacy read forbidden')},setItem(){throw Error('legacy write forbidden')}}});</script>'''
  h=html
  if server:
   i=h.index('const serverMode=');j=h.index(';',i);h=h[:i]+'const serverMode=true'+h[j:]
   pre+='''<script>let netState='''+json.dumps(state)+''';let uploads=[];window.fetch=async(p,o={})=>{if(o.method==='POST'){const d=JSON.parse(o.body);uploads.push(d);netState=d.workspace;netState.revision=d.baseRevision+1;return new Response(JSON.stringify({revision:netState.revision}),{status:200})}return new Response(JSON.stringify(netState),{status:200})};</script>'''
  p.set_content(h.replace('<script id="embeddedEngine"',pre+'<script id="embeddedEngine"',1));p.wait_for_function('typeof repo!=="undefined" && !!repo && forgeStore.pending===0 && !refreshing');assert p.evaluate('forgeStore.primary');assert 'Native SQLite' in p.locator('#primaryStatus').inner_text();return p
 p=make(rpc);assert p.evaluate('S().apps[0].name')=='Native Test';p.evaluate("change(s=>s.apps[0].name='Native commit')");p.wait_for_function('!forgeStore.pending');assert json.loads(row(rpc,'forge.studio.v1')['raw'])['apps'][0]['name']=='Native commit'
 q=make(rpc);p.evaluate("change(s=>s.apps[0].name='Winner')");p.wait_for_function('!forgeStore.pending');q.evaluate("change(s=>s.apps[0].name='Draft')");q.wait_for_function('!!forgeStore.fault');assert json.loads(row(rpc,'forge.studio.v1')['raw'])['apps'][0]['name']=='Winner';q.evaluate('primaryRaw()');q.wait_for_timeout(200);assert json.loads(base64.b64decode(rpc.exports[-1]['data']))['workspace']['apps'][0]['name']=='Draft'
 p.evaluate("window.ForgeLeadership.exportNative('leadership.json','{\"lead\":true}','application/json')");p.wait_for_timeout(200);assert json.loads(base64.b64decode(rpc.exports[-1]['data']))=={'lead':True};p.close();q.close();rpc.close()
 rpc=RPC(exe,db,'local');p=make(rpc);assert p.evaluate('S().apps[0].name')=='Winner';p.close();rpc.close()
 remote=RPC(exe,db,'server');key='forge.shared.offline.v4';seed(remote,key,{'version':1,'base':state,'local':state});p=make(remote,True);p.evaluate("change(s=>s.apps[0].tables[0].records[0].values.f='Sync native');void refreshServer(true)");p.wait_for_function('!refreshing && !forgeStore.pending && !repo.adapter.pending()');assert p.evaluate('uploads.length')==1;assert json.loads(row(remote,key)['raw'])['local']['apps'][0]['tables'][0]['records'][0]['values']['f']=='Sync native';p.close();remote.close();assert not errors,errors;b.close()
 print('PASS Chromium + actual Swift/SQLite: native boot, durable edit, reopen across Swift process, stale draft recovery export, Leadership export routing, server-mode sync (mock HTTP).')

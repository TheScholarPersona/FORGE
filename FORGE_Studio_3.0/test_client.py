"""Browser UI and client sync with simulated transport/storage (not a PWA network test)."""
import json, pathlib, copy
from playwright.sync_api import sync_playwright
root=pathlib.Path(__file__).parent
html=(root/'FORGE_Studio_1.0.html').read_text()
start=html.index('const serverMode=');end=html.index(';',start)
html=html[:start]+'const serverMode=true'+html[end:]
state={'format':'forge-studio','version':1,'revision':0,'updatedAt':'2026-11-28T00:00:00Z','settings':{'theme':'dark'},'apps':[{'id':'a','name':'Test','description':'','tables':[{'id':'t','name':'Test','fields':[{'id':'f','name':'Name','type':'text'}],'records':[{'id':'r','values':{'f':'First'}},{'id':'s','values':{'f':'Second'}}]}]}]}
server=copy.deepcopy(state)
def transport(source,path,options):
 global server
 if options.get('method')=='POST':
  req=json.loads(options['body'])
  if req['baseRevision']!=server['revision']:return {'status':409,'body':'{}'}
  rev=server['revision']+1;server=req['workspace'];server['revision']=rev
  return {'status':200,'body':json.dumps({'revision':rev})}
 return {'status':200,'body':json.dumps(server)}
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=__import__('os').environ.get('FORGE_CHROMIUM') or __import__('shutil').which('chromium'),args=['--no-sandbox','--disable-dev-shm-usage']);errs=[]
 def make(envelope):
  page=b.new_page();page.on('pageerror',lambda e:errs.append(str(e)));page.expose_binding('transport',transport)
  pre='''<script>let store={'forge.shared.offline.v4':%s};let disconnected=false;Object.defineProperty(window,'localStorage',{value:{getItem:k=>store[k]??null,setItem:(k,v)=>store[k]=v}});window.fetch=async(p,o={})=>{if(disconnected)throw Error('offline');const r=await transport(p,{method:o.method,body:o.body});return new Response(r.body,{status:r.status})};</script>'''%json.dumps(json.dumps(envelope))
  page.set_content(html.replace('<script id="embeddedEngine"',pre+'<script id="embeddedEngine"',1));page.wait_for_function("typeof repo!=='undefined' && !refreshing");return page
 a=make({'version':1,'base':state,'local':state});z=make({'version':1,'base':state,'local':state})
 a.evaluate("disconnected=true;repo.commit(s=>s.apps[0].tables[0].records[0].values.f='Offline A')");envelope=a.evaluate("JSON.parse(store['forge.shared.offline.v4'])");assert envelope['local']['apps'][0]['tables'][0]['records'][0]['values']['f']=='Offline A'
 z.evaluate("repo.commit(s=>s.apps[0].tables[0].records[1].values.f='Online B');refreshServer(true)");z.wait_for_function('!repo.adapter.pending()');a.close();a=make(envelope);a.wait_for_function('!repo.adapter.pending()');assert [x['values']['f'] for x in server['apps'][0]['tables'][0]['records']]==['Offline A','Online B'];print('PASS simulated two-client persistence, reopen, merge')
 z.evaluate('refreshServer(true)');z.wait_for_function("repo.state.apps[0].tables[0].records[0].values.f==='Offline A'");a.evaluate("disconnected=true;repo.commit(s=>s.apps[0].tables[0].records[0].values.f='Conflict A')");z.evaluate("repo.commit(s=>s.apps[0].tables[0].records[0].values.f='Conflict B');refreshServer(true)");z.wait_for_function('!repo.adapter.pending()');a.evaluate('disconnected=false;refreshServer(true)');a.wait_for_function('!!repo.adapter.conflict');a.get_by_role('button',name='Konflikte',exact=True).click();assert a.get_by_text('Synchronisationskonflikte').is_visible();a.get_by_role('button',name='Schließen').first.click();a.evaluate("refreshServer(true,'local')");a.wait_for_function('!repo.adapter.pending()');assert server['apps'][0]['tables'][0]['records'][0]['values']['f']=='Conflict A';print('PASS simulated conflict UI and resolution')
 assert not errs,errs;b.close()

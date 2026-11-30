"""Chromium UI with a simulated IndexedDB backend and transport. No browser-storage claim."""
import copy,json,os,pathlib,shutil,time
from playwright.sync_api import sync_playwright
root=pathlib.Path(__file__).parent
html=(root/'FORGE_Studio_1.0.html').read_text()
# Inject a test double only in this test page. Browser's real IDB is denied in this environment.
html=html.replace('const realOrigin=[\'http:\',\'https:\',\'file:\'].includes(location.protocol);','const realOrigin=true;').replace('const io=await ForgePrimary.backend();const candidate=', 'const io=window.testIO;const candidate=')
state={'format':'forge-studio','version':1,'revision':1,'updatedAt':'2026-11-28T00:00:00Z','settings':{'theme':'dark'},'apps':[{'id':'a','name':'Test','description':'','tables':[{'id':'t','name':'Tabelle','fields':[{'id':'f','name':'Name','type':'text'}],'records':[{'id':'r','values':{'f':'Legacy'}}]}]}]}
class Storage:
 def __init__(self):self.rows={};self.legacy={};self.fail=False
 def backend(self,source,op,key,expected=None,next=None):
  if op=='get':return {'row':copy.deepcopy(self.rows.get(key))}
  if self.fail:return {'error':'QuotaExceededError'}
  if self.rows.get(key)!=expected:return {'error':'CAS conflict'}
  self.rows[key]=copy.deepcopy(next);return {'row':copy.deepcopy(next)}
server=copy.deepcopy(state);posts=[]
def transport(source,path,options):
 global server
 if options.get('method')=='POST':
  req=json.loads(options['body']);posts.append(req)
  if req['baseRevision']!=server['revision']:return {'status':409,'body':'{}'}
  rev=server['revision']+1;server=req['workspace'];server['revision']=rev;return {'status':200,'body':json.dumps({'revision':rev})}
 return {'status':200,'body':json.dumps(server)}
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=os.environ.get('FORGE_CHROMIUM') or shutil.which('chromium'),args=['--no-sandbox','--disable-dev-shm-usage']);errs=[]
 def make(store,shared=False):
  page=b.new_page(accept_downloads=True);page.set_default_timeout(10000);page.on('pageerror',lambda e:errs.append(str(e)));page.on('dialog',lambda d:d.accept());page.expose_binding('storageBackend',store.backend);page.expose_binding('transport',transport)
  pre='''<script>let legacy=%s;let releaseWrite=null;let holdWrite=false,disconnected=false;Object.defineProperty(window,'localStorage',{value:{getItem:k=>legacy[k]??null,setItem:(k,v)=>legacy[k]=v}});window.testIO={get:async k=>(await storageBackend('get',k)).row??undefined,cas:async(k,p,n)=>{if(holdWrite)await new Promise(r=>releaseWrite=r);const res=await storageBackend('cas',k,p??null,n);if(res.error)throw Error(res.error);return res.row}};window.fetch=async(p,o={})=>{if(disconnected)throw Error('offline');const r=await transport(p,{method:o.method,body:o.body});return new Response(r.body,{status:r.status})};</script>'''%json.dumps(store.legacy)
  h=html
  if shared:
   i=h.index('const serverMode=');j=h.index(';',i);h=h[:i]+'const serverMode=true'+h[j:]
  page.set_content(h.replace('<script id="embeddedEngine"',pre+'<script id="embeddedEngine"',1));page.wait_for_function("typeof repo!=='undefined' && !!repo && forgeStore.pending===0 && !refreshing");assert page.evaluate('forgeStore.primary');return page
 key='forge.studio.v1';store=Storage();store.legacy[key]=json.dumps(state)
 p=make(store);assert p.evaluate('S().apps[0].name')=='Test';assert json.loads(store.rows[key]['raw'])['apps'][0]['name']=='Test'
 p.evaluate("holdWrite=true;change(s=>s.apps[0].name='New name')");p.wait_for_function('releaseWrite!==null');assert 'ausstehend' in p.locator('#primaryStatus').inner_text();assert json.loads(store.rows[key]['raw'])['apps'][0]['name']=='Test';p.evaluate('holdWrite=false;releaseWrite()');p.wait_for_function('forgeStore.pending===0');assert 'bestätigt' in p.locator('#primaryStatus').inner_text();assert json.loads(store.rows[key]['raw'])['apps'][0]['name']=='New name';assert json.loads(p.evaluate('legacy[JSON_KEY]'))['apps'][0]['name']=='Test'
 p.locator('[data-act="settings"]').click();assert p.get_by_text('Lokaler Primärspeicher').is_visible();p.screenshot(path='storage-screenshot.png');p.close();p=make(store);assert p.evaluate('S().apps[0].name')=='New name';print('PASS primary boot/migration, pending status, durable acknowledgement and simulated reopen, legacy unchanged')
 q=make(store);p.evaluate("change(s=>s.apps[0].name='Winner')");p.wait_for_function('forgeStore.pending===0');q.evaluate("change(s=>s.apps[0].name='Stale draft')");q.wait_for_function('!!forgeStore.fault');assert q.locator('#primaryEmergency').is_visible();assert q.evaluate("change(s=>s.apps[0].name='No')") is False;assert q.evaluate('S().apps[0].name')=='Stale draft';assert json.loads(store.rows[key]['raw'])['apps'][0]['name']=='Winner';with_download=q.expect_download()
 with with_download as dl:q.get_by_role('button',name='Arbeitsstand & Sync-Basis sichern',exact=True).last.click()
 raw=json.loads(pathlib.Path(dl.value.path()).read_text());assert raw['workspace']['apps'][0]['name']=='Stale draft';print('PASS stale-tab failure blocks subsequent writes, raw recovery export includes draft')
 p.close();q.close();p=make(store);store.fail=True;p.evaluate("change(s=>s.apps[0].name='Quota draft')");p.wait_for_function('!!forgeStore.fault');assert 'QuotaExceededError' in p.locator('#primaryEmergency').inner_text();assert json.loads(store.rows[key]['raw'])['apps'][0]['name']=='Winner';p.close();print('PASS quota failure visible and previous durable snapshot retained')
 # Simulated device storage, real FORGE sync engine with mock HTTP. Do not send staged changes before IDB completion.
 server=copy.deepcopy(state);posts.clear();ss=Storage();sharedkey='forge.shared.offline.v4';ss.legacy[sharedkey]=json.dumps({'version':1,'base':state,'local':state})
 a=make(ss,True);a.evaluate("holdWrite=true;repo.commit(s=>s.apps[0].tables[0].records[0].values.f='Offline edit');void refreshServer(true)");a.wait_for_function('releaseWrite!==null');assert not posts;assert json.loads(ss.rows[sharedkey]['raw'])['local']['apps'][0]['tables'][0]['records'][0]['values']['f']=='Legacy';a.evaluate('holdWrite=false;releaseWrite()');a.wait_for_function('!refreshing && forgeStore.pending===0 && !repo.adapter.pending()');assert len(posts)==1;assert server['apps'][0]['tables'][0]['records'][0]['values']['f']=='Offline edit';envelope=json.loads(ss.rows[sharedkey]['raw']);assert envelope['base']==envelope['local'];print('PASS server sync waits for local transaction; confirmed base/local envelope persisted atomically (simulated backend/transport)')
 assert not errs,errs;b.close()

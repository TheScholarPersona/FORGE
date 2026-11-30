"""Optional acceptance test: actual IndexedDB, localhost, Chromium. Not part of simulated suite.
Requires Python Playwright, Chromium and permission for localhost navigation.
Run in a disposable browser context; no personal FORGE data is used.
"""
import functools,http.server,json,os,pathlib,shutil,threading
from playwright.sync_api import sync_playwright
root=pathlib.Path(__file__).parent
server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(http.server.SimpleHTTPRequestHandler,directory=str(root)))
threading.Thread(target=server.serve_forever,daemon=True).start()
url=f'http://127.0.0.1:{server.server_port}/FORGE_Studio_1.0.html'
key='forge.studio.v1'
state={'format':'forge-studio','version':1,'revision':1,'updatedAt':'2026-11-28T00:00:00Z','settings':{'theme':'dark'},'apps':[{'id':'a','name':'Local migration test','tables':[{'id':'t','name':'Table','fields':[{'id':'f','name':'Text','type':'text'}],'records':[{'id':'r','values':{'f':'Legacy'}}]}]}]}
try:
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.environ.get('FORGE_CHROMIUM') or shutil.which('chromium'),args=['--no-sandbox','--disable-dev-shm-usage']);ctx=b.new_context();p=ctx.new_page();p.set_default_timeout(15000);errors=[];p.on('pageerror',lambda e:errors.append(str(e)));p.goto(url)
  p.wait_for_function('!!repo && forgeStore.primary && forgeStore.pending===0')
  # Start in a fresh test origin; reset only the disposable test browser's storage and seed legacy.
  p.evaluate("()=>new Promise((resolve,reject)=>{forgeStore.io.close();const r=indexedDB.deleteDatabase('forge-primary-v1');r.onsuccess=()=>{localStorage.clear();resolve()};r.onerror=()=>reject(r.error);r.onblocked=()=>reject(Error('blocked'))})")
  p.evaluate('''([k,s])=>localStorage.setItem(k,JSON.stringify(s))''',[key,state]);p.reload();p.wait_for_function('!!repo && forgeStore.primary && forgeStore.pending===0');assert p.evaluate('S().apps[0].name')=='Local migration test'
  p.evaluate("change(s=>s.apps[0].tables[0].records[0].values.f='x'.repeat(7*1024*1024),'large',false)");p.wait_for_function('forgeStore.pending===0');assert not p.evaluate('!!forgeStore.fault');p.reload();p.wait_for_function('!!repo && forgeStore.primary && forgeStore.pending===0');assert p.evaluate('S().apps[0].tables[0].records[0].values.f.length')==7*1024*1024;assert json.loads(p.evaluate('localStorage.getItem(JSON_KEY)'))['apps'][0]['tables'][0]['records'][0]['values']['f']=='Legacy'
  q=ctx.new_page();q.on('pageerror',lambda e:errors.append(str(e)));q.goto(url);q.wait_for_function('!!repo && forgeStore.primary && forgeStore.pending===0');p.evaluate("change(s=>s.apps[0].name='winner','test',false)");p.wait_for_function('forgeStore.pending===0');q.evaluate("change(s=>s.apps[0].name='stale','test',false)");q.wait_for_function('!!forgeStore.fault');assert q.locator('#primaryEmergency').is_visible();q.close();p.reload();p.wait_for_function('!!repo && forgeStore.primary && forgeStore.pending===0');assert p.evaluate('S().apps[0].name')=='winner';assert not errors,errors;print('PASS REAL IndexedDB: migration, 7 MiB, reload, stale-tab CAS, original LocalStorage preserved');ctx.close();b.close()
finally:server.shutdown();server.server_close()

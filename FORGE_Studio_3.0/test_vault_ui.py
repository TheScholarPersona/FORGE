"""Chromium UI on an isolated page. Simulated IDB; Python cryptography bridges unavailable browser WebCrypto. Not a real secure-origin test."""
from pathlib import Path
import copy,json,os,shutil,hashlib
from playwright.sync_api import sync_playwright
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
html=Path(__file__).with_name('FORGE_Studio_1.0.html').read_text().replace("const realOrigin=['http:','https:','file:'].includes(location.protocol);","const realOrigin=true;").replace('const io=await ForgePrimary.backend();const candidate=','const io=window.testIO;const candidate=').replace('const enable=location.hash===securityEnableHash','const enable=window.testEnable').replace('securityVault.close();location.reload()','securityVault.close();window.testLocked=true')
key='forge.studio.v1';rows={};legacy={key:json.dumps({'format':'forge-studio','version':1,'revision':1,'updatedAt':'2026-11-28T00:00:00Z','settings':{'theme':'dark'},'apps':[{'id':'a','name':'Private workspace title','tables':[]}]})}
password='Test passphrase private 22'
def backend(source,op,arg):
 if op=='get':return {'row':copy.deepcopy(rows.get(arg))}
 if op=='many':
  for c in arg:
   if rows.get(c['key'])!=c.get('expected'):return {'error':'CAS conflict'}
  for c in arg:
   if 'next' in c:rows[c['key']]=copy.deepcopy(c['next'])
  return {'ok':True}
 return {'error':'Unexpected operation'}
def crypto_bridge(source,op,args):
 try:
  if op=='derive':r=hashlib.pbkdf2_hmac('sha256',bytes(args[0]),bytes(args[1]),args[2],32)
  elif op=='enc':r=AESGCM(bytes(args[0])).encrypt(bytes(args[1]),bytes(args[2]),bytes(args[3]))
  elif op=='dec':r=AESGCM(bytes(args[0])).decrypt(bytes(args[1]),bytes(args[2]),bytes(args[3]))
  else:raise ValueError('bad op')
  return {'value':list(r)}
 except Exception:return {'error':'crypto failure'}
pre='''<script>window.testEnable=%s;const old=%s;Object.defineProperty(window,'localStorage',{value:{getItem:k=>old[k]??null,setItem:(k,v)=>old[k]=v,removeItem:k=>delete old[k]}});window.testIO={get:async k=>(await storageBackend('get',k)).row??undefined,casMany:async x=>{const r=await storageBackend('many',x);if(r.error)throw Error(r.error)},cas:async(k,p,n)=>{await window.testIO.casMany([{key:k,expected:p,next:n}]);return n}};const bytes=x=>Array.from(new Uint8Array(x instanceof ArrayBuffer?x:x.buffer,x.byteOffset||0,x.byteLength));async function bridge(op,args){const r=await cryptoBridge(op,args);if(r.error)throw Error(r.error);return Uint8Array.from(r.value)}Object.defineProperty(crypto,'subtle',{value:{importKey:async(_,raw)=>bytes(raw),deriveKey:async(opt,key)=>bridge('derive',[key,bytes(opt.salt),opt.iterations]),encrypt:async(opt,key,raw)=>bridge('enc',[Array.from(key),bytes(opt.iv),bytes(raw),bytes(opt.additionalData)]),decrypt:async(opt,key,raw)=>bridge('dec',[Array.from(key),bytes(opt.iv),bytes(raw),bytes(opt.additionalData)])}});</script>'''
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=os.environ.get('FORGE_CHROMIUM') or shutil.which('chromium'),args=['--no-sandbox','--disable-dev-shm-usage']);errs=[]
 def make(enable):
  p=b.new_page(accept_downloads=True);p.set_default_timeout(12000);p.on('pageerror',lambda e:errs.append(str(e)));p.on('dialog',lambda d:d.accept());p.expose_binding('storageBackend',backend);p.expose_binding('cryptoBridge',crypto_bridge);p.set_content(html.replace('<script id="embeddedEngine"',(pre%(json.dumps(enable),json.dumps(legacy)))+'<script id="embeddedEngine"',1));p.locator('#vaultGate').wait_for();return p
 def unlock(p,pw,setup=False):
  p.locator('#vaultPassword').fill(pw)
  if setup:p.locator('#vaultRepeat').fill(pw)
  p.locator('#vaultForm button').click()
 p=make(True);assert p.locator('.shell').is_hidden();unlock(p,password,True);p.wait_for_function('!!repo && forgeStore.pending===0 && !!securityVault');assert p.evaluate('S().apps[0].name')=='Private workspace title';assert 'Private workspace title' not in json.dumps(rows)
 p.locator('[data-act="settings"]').click();assert p.get_by_text('Security Center',exact=True).is_visible();p.locator('[data-act="secaudit"]').click();p.get_by_text('vault.enabled',exact=False).wait_for();p.screenshot(path='security-screenshot.png');p.evaluate("change(s=>s.apps[0].name='Changed secret')");p.wait_for_function('forgeStore.pending===0');assert not p.evaluate('!!forgeStore.fault');assert 'Changed secret' not in json.dumps(rows);p.locator('[data-act="seclock"]').first.click();p.wait_for_function('window.testLocked===true');p.close()
 p=make(False);assert p.locator('.shell').is_hidden();unlock(p,'Incorrect passphrase 22');p.get_by_text('Falsches Passwort oder beschädigter lokaler Tresor',exact=False).wait_for();assert p.locator('.shell').is_hidden();unlock(p,password);p.wait_for_function('!!repo && forgeStore.pending===0 && !!securityVault');assert p.evaluate('S().apps[0].name')=='Changed secret';p.locator('[data-act="knowledge"]').click();p.locator('[data-act="knowsave"]').click();p.get_by_text('Sicherungspunkt gespeichert.',exact=False).wait_for();assert 'Changed secret' not in json.dumps(rows);assert not errs,errs;print('PASS security UI: opt-in gate, migration, audit, encrypted change, lock handler, wrong password, simulated reopen, encrypted recovery points (bridged crypto / simulated IDB)');b.close()

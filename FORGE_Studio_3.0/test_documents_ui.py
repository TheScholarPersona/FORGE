"""Chromium UI with simulated IDB and Python crypto bridge, real server transport in tests separately."""
from pathlib import Path
import copy,json,os,shutil,hashlib
from playwright.sync_api import sync_playwright
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
root=Path(__file__).parent
html=(root/'FORGE_Studio_1.0.html').read_text().replace('const io=await ForgeDocuments.backend(docScope());','const io=window.docTestIO;')
rows={};legacy={};pwtext='Document test password 24'
def crypto_bridge(source,op,args):
 try:
  if op=='derive':r=hashlib.pbkdf2_hmac('sha256',bytes(args[0]),bytes(args[1]),args[2],32)
  elif op=='enc':r=AESGCM(bytes(args[0])).encrypt(bytes(args[1]),bytes(args[2]),bytes(args[3]))
  elif op=='dec':r=AESGCM(bytes(args[0])).decrypt(bytes(args[1]),bytes(args[2]),bytes(args[3]))
  elif op=='digest':r=hashlib.sha256(bytes(args[0])).digest()
  else:raise ValueError('bad op')
  return {'value':list(r)}
 except Exception:return {'error':'crypto failure'}
pre='''<script>const store={};Object.defineProperty(window,'localStorage',{value:{getItem:k=>store[k]??null,setItem:(k,v)=>store[k]=v}});const docRows=new Map();window.docTestIO={get:async k=>structuredClone(docRows.get(k)),all:async()=>structuredClone([...docRows.values()]),initialize:async rows=>{if(docRows.size)throw Error('not empty');for(const r of rows)docRows.set(r.id,structuredClone(r))},put:async(m,r)=>{if(docRows.has(r.id))return false;docRows.set(r.id,structuredClone(r));return true},close(){}};const bytes=x=>Array.from(new Uint8Array(x instanceof ArrayBuffer?x:x.buffer,x.byteOffset||0,x.byteLength));async function bridge(op,args){const r=await cryptoBridge(op,args);if(r.error)throw Error(r.error);return Uint8Array.from(r.value)}Object.defineProperty(crypto,'subtle',{value:{importKey:async(_,raw)=>bytes(raw),deriveKey:async(opt,key)=>bridge('derive',[key,bytes(opt.salt),opt.iterations]),encrypt:async(opt,key,raw)=>bridge('enc',[Array.from(key),bytes(opt.iv),bytes(raw),bytes(opt.additionalData)]),decrypt:async(opt,key,raw)=>bridge('dec',[Array.from(key),bytes(opt.iv),bytes(raw),bytes(opt.additionalData)]),digest:async(_,raw)=>bridge('digest',[bytes(raw)])}});</script>'''
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=os.environ.get('FORGE_CHROMIUM') or shutil.which('chromium'),args=['--no-sandbox','--disable-dev-shm-usage']);p=b.new_page(accept_downloads=True,viewport={'width':1360,'height':900});p.set_default_timeout(12000);errs=[];p.on('pageerror',lambda e:errs.append(str(e)));p.on('dialog',lambda d:d.accept());p.expose_binding('cryptoBridge',crypto_bridge)
 p.set_content(html.replace('<script id="embeddedEngine"',pre+'<script id="embeddedEngine"',1));p.locator('[data-act="documents"]').click();p.locator('[data-act="docunlock"]').click();p.locator('[name=pw]').fill(pwtext);p.locator('[name=create]').check();p.locator('#dialogForm button[type=submit]').click();p.wait_for_function('!!documentVault && !documentBusy');p.locator('[data-act="docnew"]').click();p.locator('[name=title]').fill('Projektprotokoll');p.locator('[name=links]').select_option(index=0);p.locator('[name=file]').set_input_files({'name':'protokoll.txt','mimeType':'text/plain','buffer':b'Wichtige vertrauliche Vereinbarung'});p.locator('#dialogForm button[type=submit]').click();p.wait_for_function('!documentBusy && docAll().length===1');assert p.evaluate('docAll()[0].versions[0].text')=='Wichtige vertrauliche Vereinbarung';assert p.evaluate('docAll()[0].links.length')==1
 p.locator('[data-act="docversion"]').click();p.locator('[name=file]').set_input_files({'name':'protokoll-v2.txt','mimeType':'text/plain','buffer':b'Wichtige vertrauliche Vereinbarung'});p.locator('#dialogForm button[type=submit]').click();p.wait_for_function('!documentBusy && docAll()[0].versions.length===2');assert p.evaluate('Object.keys(documentLocal).length')==1;assert not p.evaluate('JSON.stringify([...docRows.values()]).includes("vertrauliche Vereinbarung")');p.locator('#docQuery').fill('vertrauliche');p.locator('[data-act="docsearch"]').click();assert p.get_by_text('Projektprotokoll',exact=True).is_visible();p.screenshot(path='documents-screenshot.png',full_page=True)
 with p.expect_download() as dl:p.locator('[data-act="docdownload"]').first.click()
 assert Path(dl.value.path()).read_bytes()==b'Wichtige vertrauliche Vereinbarung';p.wait_for_function('!documentBusy')
 with p.expect_download() as dl:p.locator('[data-act="docbackup"]').click()
 backup=Path(dl.value.path()).read_bytes();assert b'Wichtige vertrauliche' not in backup;p.wait_for_function('!documentBusy');p.locator('[data-act="doclock"]').click();assert not p.evaluate('!!documentVault');p.locator('[data-act="docunlock"]').click();p.locator('[name=pw]').fill(pwtext);p.locator('#dialogForm button[type=submit]').click();p.wait_for_function('!!documentVault && !documentBusy');assert p.evaluate('Object.keys(documentLocal).length')==1
 # Record row shortcut preselects same link and displays both versions.
 link=p.evaluate('docAll()[0].links[0]');p.evaluate('x=>{const a=S().apps.find(a=>a.tables.some(t=>t.id===x.tableId));navigate("app",a.id,x.tableId)}',link);p.locator(f'[data-act="docrecord"][data-id="{link["recordId"]}"]').click();assert p.get_by_text('Projektprotokoll',exact=True).is_visible();assert not errs,errs
 print('PASS Chromium document UI: create vault, attach to record, text extraction, new version, deduplication, search, actual downloaded bytes, encrypted backup, lock/reopen, record shortcut; simulated IDB and crypto bridge');b.close()

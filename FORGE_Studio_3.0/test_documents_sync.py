"""Two simulated browser vaults, actual HTTP/SQLite via test bridge."""
from pathlib import Path
import tempfile,subprocess,sys,socket,time,urllib.request,urllib.error,base64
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
start=html.index('const serverMode=');end=html.index(';',start);html=html[:start]+'const serverMode=true'+html[end:]
state={'format':'forge-studio','version':1,'revision':0,'updatedAt':'2026-11-29T00:00:00Z','settings':{'theme':'dark'},'apps':[{'id':'a','name':'Project','tables':[{'id':'t','name':'Tasks','fields':[{'id':'f','name':'Title','type':'text'}],'records':[{'id':'r','values':{'f':'Task'}}]}]}]}
with tempfile.TemporaryDirectory() as tmp:
 path=Path(tmp)
 for n in ('FORGE_Server.py','delta_sync.py','formula_validation.py','factory_validation.py','FORGE_Studio_1.0.html'):shutil.copy(root/n,path/n)
 with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
 proc=subprocess.Popen([sys.executable,str(path/'FORGE_Server.py'),'--port',str(port),'--no-browser'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
 def req(uri,body=None,headers=None):
  q=urllib.request.Request(f'http://127.0.0.1:{port}'+uri,data=body,headers={'X-Forge-Write':'1','Content-Type':'application/json',**(headers or {})})
  try:
   with urllib.request.urlopen(q,timeout=10) as r:return r.status,r.read()
  except urllib.error.HTTPError as e:return e.code,e.read()
 transfers=[]
 def transport(source,uri,opts):
  body=opts.get('body');body=bytes(body) if isinstance(body,list) else body.encode() if isinstance(body,str) else None
  status,raw=req(uri,body,opts.get('headers'));transfers.append((uri,opts.get('method','GET'),status));return {'status':status,'body':base64.b64encode(raw).decode()}
 try:
  for _ in range(60):
   try:
    if req('/api/workspace')[0]==200:break
   except OSError:time.sleep(.1)
  else:raise RuntimeError('server not started')
  assert req('/api/workspace',json.dumps({'baseRevision':None,'workspace':state}).encode())[0]==200
  initial={'version':1,'base':state,'local':state};bridge='<script>window.FORGE_DELTA=true;store["forge.shared.offline.v4"]='+json.dumps(json.dumps(initial))+''';window.fetch=async(uri,opts={})=>{const r=await transport(uri,{method:opts.method,headers:opts.headers,body:opts.body instanceof Uint8Array?Array.from(opts.body):opts.body});return new Response(Uint8Array.from(atob(r.body),x=>x.charCodeAt(0)),{status:r.status})};</script>'''
  with sync_playwright() as pw:
   b=pw.chromium.launch(executable_path=os.environ.get('FORGE_CHROMIUM') or shutil.which('chromium'),args=['--no-sandbox','--disable-dev-shm-usage']);errs=[]
   def make():
    p=b.new_page(accept_downloads=True);p.set_default_timeout(12000);p.on('pageerror',lambda e:errs.append(str(e)));p.on('dialog',lambda d:d.accept());p.expose_binding('cryptoBridge',crypto_bridge);p.expose_binding('transport',transport);p.set_content(html.replace('<script id="embeddedEngine"',pre+bridge+'<script id="embeddedEngine"',1));p.wait_for_function("!!repo && !refreshing && !!repo.adapter.envelope.cursor");p.locator('[data-act="documents"]').click();p.locator('[data-act="docunlock"]').click();p.locator('[name=pw]').fill(pwtext);p.locator('[name=create]').check();p.locator('#dialogForm button[type=submit]').click();p.wait_for_function('!!documentVault && !documentBusy');return p
   a=make();a.locator('[data-act="docnew"]').click();a.locator('[name=title]').fill('Shared document');a.locator('[name=links]').select_option(index=0);a.locator('[name=file]').set_input_files({'name':'test.txt','mimeType':'text/plain','buffer':b'Unique shared bytes'});a.locator('#dialogForm button[type=submit]').click();a.wait_for_function('!documentBusy && docAll().length===1');a.wait_for_function('!refreshing');a.locator('[data-act="docsync"]').click();a.wait_for_function('!documentBusy');assert '1 hochgeladen' in a.evaluate('documentStatus'),a.evaluate('documentStatus')
   z=make();z.wait_for_function('!refreshing');z.locator('[data-act="docsync"]').click();z.wait_for_function('!documentBusy');assert '1 geladen' in z.evaluate('documentStatus'),z.evaluate('documentStatus');assert z.evaluate('async()=>new TextDecoder().decode(await documentVault.get(docAll()[0].versions[0].hash))')=='Unique shared bytes'
   n=len([x for x in transfers if x[0].startswith('/api/documents/blob')]);z.locator('[data-act="docsync"]').click();z.wait_for_function('!documentBusy');assert '0 hochgeladen · 0 geladen' in z.evaluate('documentStatus');assert n==len([x for x in transfers if x[0].startswith('/api/documents/blob')]);assert not errs,errs;print('PASS two independent simulated browser vaults, actual HTTP+SQLite bridged: metadata sync, binary upload/download, hash verified, second sync transfers no binary');b.close()
 finally:proc.terminate();proc.wait(timeout=5)

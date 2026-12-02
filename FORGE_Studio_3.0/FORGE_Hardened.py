#!/usr/bin/env python3
"""FORGE 3.0 hardened server. Existing launcher remains for compatibility."""
import base64, collections, hashlib, json, os, pathlib, sqlite3, sys, threading, time, uuid
from contextlib import closing
from urllib.parse import urlsplit, parse_qs
import FORGE_Server as core
import FORGE_NodeRED as nr
import intelligence_gateway as ai
import agent_gateway as agents
import platform_hardening as hard

LOCK=threading.Lock();ACTIVE=None;RESULTS=collections.OrderedDict()

def worker_enabled():return os.environ.get('FORGE_BACKGROUND_ENABLE')=='1'
def _prune(folder,suffix):
 for old in sorted(folder.glob('FORGE_*'+suffix))[:-20]:old.unlink()

def aes_backup(key):
 """Automatic snapshot as AES-256-GCM file; the plaintext never touches disk."""
 def backup(db):
  folder=core.ROOT/'Backups';folder.mkdir(mode=0o700,exist_ok=True)
  name='FORGE_'+core.datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f')
  hard.private_write(folder/(name+'.forgebackup'),hard.seal(hard.plain_snapshot(db),key));_prune(folder,'.forgebackup')
 return backup

def cipher_backup(key):
 """Automatic snapshot as SQLCipher database; optional and unverified, no plaintext fallback."""
 def backup(db):
  folder=core.ROOT/'Backups';folder.mkdir(mode=0o700,exist_ok=True)
  name='FORGE_'+core.datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f')
  path=folder/(name+'.sqlcipher');tmp=folder/('.'+name+'.pending')
  try:
   with closing(hard.cipher_connect(tmp,key,True)) as dst:db.backup(dst);hard.inspect_db(dst)
   with tmp.open('rb') as f:
    if f.read(16)==b'SQLite format 3\x00':raise ValueError('Refusing plaintext cipher snapshot')
   with closing(hard.cipher_connect(tmp,key)) as verify:hard.inspect_db(verify)
   os.link(tmp,path)
  finally:
   if tmp.exists():tmp.unlink()
  _prune(folder,'.sqlcipher')
 return backup

def settings_from_env(environ):
 """Server settings for the hardened launcher from FORGE_* key-file variables."""
 connect,backup,database,snapshots=core.sqlite_connect,core.sqlite_backup,'none','none'
 if environ.get('FORGE_SQLCIPHER_KEY_FILE'):
  cipher=hard.key_read(environ['FORGE_SQLCIPHER_KEY_FILE'])
  connect=lambda:hard.cipher_connect(core.DB,cipher);backup=cipher_backup(cipher);database=snapshots='sqlcipher'
 if environ.get('FORGE_BACKUP_KEY_FILE'):
  if database=='sqlcipher':raise ValueError('Use SQLCipher snapshots OR AES-GCM backup mode, not both')
  key=hard.key_read(environ['FORGE_BACKUP_KEY_FILE'])
  from cryptography.hazmat.primitives.ciphers.aead import AESGCM # fail at startup, not at first write
  backup=aes_backup(key);snapshots='aes-gcm'
 if snapshots=='none' and any((core.ROOT/'Backups').glob('*.forgebackup')):raise RuntimeError('Encrypted backups exist; configure backup key before starting')
 # The hardened server always authenticates, including on loopback.
 return core.Settings(connect=connect,backup=backup,handler=Gateway,require_auth=True,database_encryption=database,backup_encryption=snapshots)

def start_ai(x):
 global ACTIVE
 ai.validate(x)
 with LOCK:
  if ACTIVE is not None:raise RuntimeError('Worker busy')
  jid=str(uuid.uuid4());ACTIVE=('ai',jid);RESULTS[jid]={'id':jid,'status':'running'}
  while len(RESULTS)>16:RESULTS.popitem(last=False)
 def run():
  global ACTIVE
  try:r={'id':jid,'status':'succeeded','result':ai.run(x)}
  except Exception:r={'id':jid,'status':'failed'}
  with LOCK:RESULTS[jid]=r;ACTIVE=None
 try:threading.Thread(target=run,daemon=True,name='forge-ai').start()
 except BaseException:
  with LOCK:RESULTS[jid]={'id':jid,'status':'failed'};ACTIVE=None
  raise
 return {'id':jid,'status':'running'}

def start_agent(jid,digest,cfg,flow_token):
 global ACTIVE
 with LOCK:
  if ACTIVE is not None:raise RuntimeError('Worker busy')
  with closing(core.connect()) as db:
   agents.init(db);j=agents.load(db,jid);x=agents.preview(j,cfg);i=x['step'];s=j['steps'][i]
   agents.require(j['status']=='approved' and s['approval']==x['digest']==digest,'Approval missing or outdated')
   s['status']='running';j['status']='running'
   with db:agents.put(db,j,'step.started',i)
  ACTIVE=('agent',jid)
 def run():
  global ACTIVE
  try:
   try:
    out=agents.dispatch(x,flow_token);agents.require(ai.text(out.get('answer'),32000,True));outcome='succeeded'
   except Exception:out=None;outcome='uncertain'
   with closing(core.connect()) as db:
    j=agents.load(db,jid);s=j['steps'][i]
    if j['status']=='running' and s['status']=='running' and s.get('approval')==digest:
     s.update(status=outcome,finishedAt=agents.now())
     if out is not None:s['result']=out
     j['status']=('succeeded' if i+1==len(j['steps']) else 'pending') if outcome=='succeeded' else 'uncertain'
     with db:agents.put(db,j,'step.'+outcome,i)
  except Exception:
   # Leave durable running state: no retry after a failed receipt.
   print('FORGE worker: agent result not committed; inspect job before recovery',flush=True)
  finally:
   with LOCK:ACTIVE=None
 try:threading.Thread(target=run,daemon=True,name='forge-agent').start()
 except BaseException:
  with LOCK:ACTIVE=None
  raise
 return j

class Gateway(nr.Gateway):
 def parse_request(self):
  if not super().parse_request():return False
  # Reject ambiguous framing and duplicate authority/authentication headers before routing.
  if self.headers.get('Transfer-Encoding') is not None or any(len(self.headers.get_all(k,[]))>1 for k in ('Host','Authorization','Content-Length','Origin','X-Forge-Write','Content-Type','Sec-Fetch-Site')):
   self.close_connection=True;self.error(400,'Ambiguous request headers');return False
  if self.command=='POST':
   n=self.headers.get('Content-Length','')
   if not n.isascii() or not n.isdigit() or len(n)>9 or int(n)>50*1024*1024:
    self.close_connection=True;self.error(400,'Invalid request length');return False
  return True
 def log_message(self,fmt,*args):
  # Do not log query parameters, request line, payloads or headers.
  print('[FORGE 3.0]',self.client_address[0],getattr(self,'command','?'),flush=True)
 def security_status(self):
  result=super().security_status();result['databaseEncryption']=core.SETTINGS.database_encryption=='sqlcipher';return result
 def health(self):
  with closing(core.connect()) as db:r=hard.inspect_db(db)
  with LOCK:active=ACTIVE[0] if ACTIVE else None
  folder=core.ROOT/'Backups'
  return {**r,'release':'3.0','authentication':bool(self.server.password),'transport':self.server.scheme,'databaseEncryption':'SQLCipher (optional, unverified)' if core.SETTINGS.database_encryption=='sqlcipher' else 'none','backupEncryption':{'sqlcipher':'SQLCipher','aes-gcm':'AES-256-GCM'}.get(core.SETTINGS.backup_encryption,'none'),'backupCount':sum(1 for p in folder.glob('FORGE_*') if p.suffix in ('.sqlite','.forgebackup','.sqlcipher')),'databaseBytes':core.DB.stat().st_size,'workerEnabled':worker_enabled(),'workerActive':active,'aiEnabled':ai.config()['enabled'],'agentsEnabled':agents.enabled()}
 def do_GET(self):
  u=urlsplit(self.path)
  if u.path=='/' and u.query=='mode=sqlite':
   if self.safe():return self.send(200,core.HTML.read_bytes().replace(b'<head>',b'<head><script>window.FORGE_NODE_RED=true;window.FORGE_DELTA=true;window.FORGE_HARDENED=true;window.FORGE_BACKGROUND='+ (b'true' if worker_enabled() else b'false')+b';</script>',1),'text/html; charset=utf-8')
   return
  if u.path in ('/api/hardening/health','/api/hardening/ai'):
   if not self.safe():return
   if not self.server.password:return self.error(403,'Authentication required')
   try:
    if u.path.endswith('/health'):return self.nreply(200,self.health())
    jid=parse_qs(u.query).get('id',[''])[0]
    with LOCK:r=RESULTS.get(jid)
    if r is None:return self.error(404,'Unknown or expired AI result')
    return self.nreply(200,r)
   except Exception:return self.error(500,'Health or worker operation failed')
  if u.path=='/api/database' and core.SETTINGS.database_encryption=='sqlcipher':
   if self.safe():return self.error(403,'Plaintext database export disabled in SQLCipher mode; use encrypted server snapshots')
   return
  return super().do_GET()
 def do_POST(self):
  route=urlsplit(self.path).path
  if worker_enabled() and route=='/api/ai/run':
   if not self.safe(True):return
   with LOCK:
    if ACTIVE is not None:return self.error(409,'Worker busy')
  if route=='/api/hardening/ai' or (worker_enabled() and route in ('/api/agents/execute','/api/agents/cancel','/api/agents/delete','/api/agents/revoke')):
   if not self.safe(True):return
   if not self.server.password or not worker_enabled():return self.error(403,'Background worker disabled or authentication required')
   try:
    n=int(self.headers.get('Content-Length','0'))
    if not 0<n<=400000 or self.headers.get_content_type()!='application/json':raise ValueError('Invalid request')
    raw=self.rfile.read(n)
    if len(raw)!=n:raise ValueError('Incomplete request')
    x=json.loads(raw,parse_constant=lambda _: (_ for _ in ()).throw(ValueError('Nonfinite')))
    if not isinstance(x,dict):raise ValueError('Invalid request')
    if route=='/api/hardening/ai':return self.nreply(202,start_ai(x))
    if route.endswith('/execute'):
     if set(x)!={'id','digest'}:raise ValueError('Invalid request')
     return self.nreply(200,start_agent(x['id'],x['digest'],nr.load_config(),self.flow_token))
    if set(x)!={'id'}:raise ValueError('Invalid request')
    with LOCK:
     if ACTIVE==('agent',x['id']):return self.error(409,'Step active; wait for outcome')
    # Body already consumed; invoke exact original operation, not an HTTP replay.
    with closing(core.connect()) as db:
     agents.init(db);j=agents.load(db,x['id'])
     if route.endswith('/cancel'):return self.nreply(200,agents.cancel(db,j))
     if route.endswith('/revoke'):return self.nreply(200,agents.revoke(db,j))
     agents.require(j['status'] in ('cancelled','succeeded'))
     with db:
      db.execute('DELETE FROM forge_agent_jobs WHERE id=?',(j['id'],));db.execute('DELETE FROM forge_agent_log WHERE job_id=?',(j['id'],))
     return self.nreply(200,{'deleted':True})
   except RuntimeError:return self.error(409,'Worker busy or operation unavailable')
   except Exception:return self.error(400,'Invalid worker request or state; reload before retry')
  return super().do_POST()

def main():
 if not __debug__:raise RuntimeError('FORGE validators require assertions; do not use python -O')
 if '--help' in sys.argv or '-h' in sys.argv:core.main();return
 os.umask(0o077)
 for name in ('FORGE_Passwort.txt','FORGE_NodeRED_API.token','FORGE_NodeRED_FLOW.token'):
  p=core.ROOT/name
  if p.is_symlink() or (p.exists() and not p.is_file()):raise ValueError('Unsafe secret-file path: '+name)
 # One hardened process per folder; the legacy launcher is not covered by this lock.
 import fcntl
 lock=(core.ROOT/'.forge-server.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 core.configure(settings_from_env(os.environ))
 hard.preflight(core.connect,core.backup)
 nr.load_config();Gateway.api_token=nr.secret_file('FORGE_NodeRED_API.token');Gateway.flow_token=nr.secret_file('FORGE_NodeRED_FLOW.token')
 print('FORGE 3.0 hardened server; worker opt-in; no automatic retries.',flush=True)
 core.main()
if __name__=='__main__':main()

"""Opt-in operational tooling for FORGE 3.0. No network access in this module."""
import argparse, hashlib, json, os, pathlib, secrets, sqlite3, sys, tempfile, time, uuid, zipfile, shutil, stat
from contextlib import closing
import FORGE_Server as core
import delta_sync

VERSION=29
MAGIC=b'FORGE29-SQLITE-AESGCM\x01'
MAX_BYTES=256*1024*1024
INDEXES='''CREATE INDEX IF NOT EXISTS forge_tables_parent_position ON forge_tables(app_id,position);
CREATE INDEX IF NOT EXISTS forge_fields_parent_position ON forge_fields(table_id,position);
CREATE INDEX IF NOT EXISTS forge_records_parent_position ON forge_records(table_id,position);'''

def key_read(path):
 p=pathlib.Path(path)
 if p.is_symlink() or not p.is_file() or p.stat().st_mode & 0o077:raise ValueError('Key must be a regular private file (0600)')
 raw=p.read_bytes()
 if len(raw)!=32:raise ValueError('Key must contain exactly 32 random bytes')
 return raw

def private_write(path,raw):
 """Atomic no-overwrite publication, even if another process creates the target."""
 p=pathlib.Path(path);p.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
 fd,tmp=tempfile.mkstemp(prefix='.forge-',dir=p.parent)
 try:
  with os.fdopen(fd,'wb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
  os.link(tmp,p)
 finally:os.unlink(tmp)
 return p

def cipher_connect(path,key,create=False):
 """Optional SQLCipher mode. Never falls back to standard SQLite."""
 try:from sqlcipher3 import dbapi2 as driver
 except ImportError as e:raise RuntimeError('SQLCipher driver sqlcipher3 missing; refusing to start') from e
 p=pathlib.Path(path)
 if (not p.exists() or not p.stat().st_size) and not create:raise ValueError('SQLCipher database missing; initialize explicitly')
 if p.exists() and p.stat().st_size:
  with p.open('rb') as f:
   if f.read(16)==b'SQLite format 3\x00':raise ValueError('Plaintext SQLite detected; explicit offline migration required')
 db=driver.connect(str(p),timeout=10)
 try:
  db.execute('PRAGMA key = "x\''+key.hex()+'\'"')
  if not db.execute('PRAGMA cipher_version').fetchone():raise RuntimeError('Not a SQLCipher runtime')
  db.execute('SELECT count(*) FROM sqlite_master').fetchone()
  db.execute('PRAGMA foreign_keys=ON');db.execute('PRAGMA trusted_schema=OFF')
  return db
 except BaseException:db.close();raise

def read_fast(db):
 """Same workspace format and checks; five ordered scans instead of N+1 queries."""
 if db.execute('PRAGMA quick_check').fetchone()[0]!='ok' or db.execute('PRAGMA foreign_key_check').fetchone():raise ValueError('SQLite integrity')
 row=db.execute("SELECT value FROM forge_meta WHERE key='workspace'").fetchone()
 if not row:return None
 state=json.loads(row[0]);state['apps']=[];apps={};tables={};records={}
 for aid,raw in db.execute('SELECT id,definition FROM forge_apps ORDER BY position'):
  a=json.loads(raw);a['tables']=[];apps[aid]=a;state['apps'].append(a)
 for tid,aid,raw in db.execute('SELECT id,app_id,definition FROM forge_tables ORDER BY app_id,position'):
  t=json.loads(raw);t.update(fields=[],records=[]);tables[tid]=t;apps[aid]['tables'].append(t)
 for tid,raw in db.execute('SELECT table_id,definition FROM forge_fields ORDER BY table_id,position'):tables[tid]['fields'].append(json.loads(raw))
 for rid,tid,raw in db.execute('SELECT id,table_id,definition FROM forge_records ORDER BY table_id,position'):
  r=json.loads(raw);r['values']={};records[rid]=r;tables[tid]['records'].append(r)
 for rid,fid,val in db.execute('SELECT record_id,field_id,value_json FROM forge_values'):records[rid]['values'][fid]=json.loads(val)
 return state

def tables(db):return {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}

def inspect_db(db):
 """Full SQLite structural check + application and binary integrity; no repair."""
 db.execute('PRAGMA trusted_schema=OFF');db.execute('PRAGMA foreign_keys=ON')
 if db.execute('PRAGMA integrity_check').fetchall()!=[('ok',)] or db.execute('PRAGMA foreign_key_check').fetchone():raise ValueError('SQLite integrity/foreign key failure')
 names=tables(db);ver=db.execute('PRAGMA user_version').fetchone()[0]
 if ver not in (0,VERSION):raise ValueError('Unsupported schema version')
 if 'forge_meta' not in names and (ver==VERSION or names-{'sqlite_sequence'}):raise ValueError('Not a FORGE database')
 state=read_fast(db) if 'forge_meta' in names else None
 if state is not None:core.validate(state)
 wanted=core.doc_versions(state);stored={}
 if 'forge_document_blobs' in names:
  for h,n,raw in db.execute('SELECT hash,size,content FROM forge_document_blobs'):
   if len(raw)!=n or hashlib.sha256(raw).hexdigest()!=h or (h in wanted and wanted[h]!=n):raise ValueError('Document hash or size mismatch')
   stored[h]=n
 journal=0
 if 'forge_sync_journal' in names:
  rows=db.execute('SELECT revision,previous,token,patch FROM forge_sync_journal ORDER BY revision').fetchall();journal=len(rows)
  if any(b[0]!=a[0]+1 or b[1]!=a[2] for a,b in zip(rows,rows[1:])):raise ValueError('Broken sync journal chain')
  if rows and (not state or rows[-1][0]!=state['revision'] or rows[-1][2]!=delta_sync.meta(db).get('head')):raise ValueError('Sync journal head mismatch')
  if any(not isinstance(json.loads(r[3]),list) for r in rows):raise ValueError('Invalid journal payload')
 jobs=0
 if 'forge_agent_jobs' in names:
  for jid,raw in db.execute('SELECT id,body FROM forge_agent_jobs'):
   j=json.loads(raw);jobs+=1
   if j.get('id')!=jid or j.get('status') not in ('pending','approved','running','uncertain','succeeded','cancelled') or not isinstance(j.get('steps'),list):raise ValueError('Invalid agent job')
  if 'forge_agent_log' in names and db.execute('SELECT 1 FROM forge_agent_log l LEFT JOIN forge_agent_jobs j ON j.id=l.job_id WHERE j.id IS NULL LIMIT 1').fetchone():raise ValueError('Orphan agent log')
 return {'integrity':'ok','schema':ver,'revision':state.get('revision') if state else None,'files':len(stored),'missingFiles':len(wanted.keys()-stored.keys()),'orphanFiles':len(stored.keys()-wanted.keys()),'journal':journal,'jobs':jobs}

def plain_snapshot(db):
 # No plaintext temporary file. serialize() needs SQLite >= 3.9 and Python >= 3.11.
 if db.execute('PRAGMA page_count').fetchone()[0]*db.execute('PRAGMA page_size').fetchone()[0]>MAX_BYTES:raise ValueError('Backup exceeds 256 MiB memory limit')
 with closing(sqlite3.connect(':memory:')) as dst:
  db.backup(dst);inspect_db(dst)
  if 'forge_meta' not in tables(dst):raise ValueError('Not a FORGE snapshot')
  raw=dst.serialize()
 if len(raw)>MAX_BYTES:raise ValueError('Backup exceeds memory limit')
 return raw

def seal(raw,key):
 from cryptography.hazmat.primitives.ciphers.aead import AESGCM
 if not 0<len(raw)<=MAX_BYTES:raise ValueError('Backup size')
 nonce=secrets.token_bytes(12);return MAGIC+nonce+AESGCM(key).encrypt(nonce,raw,MAGIC)

def unseal(raw,key):
 from cryptography.hazmat.primitives.ciphers.aead import AESGCM
 if not raw.startswith(MAGIC) or len(raw)>MAX_BYTES+len(MAGIC)+28 or len(raw)<len(MAGIC)+28:raise ValueError('Backup format/size')
 i=len(MAGIC);return AESGCM(key).decrypt(raw[i:i+12],raw[i+12:],MAGIC)

def read_backup(path,key):
 p=pathlib.Path(path)
 if p.stat().st_size>MAX_BYTES+len(MAGIC)+28:raise ValueError('Backup too large')
 return unseal(p.read_bytes(),key)

def verify_bytes(raw):
 with closing(sqlite3.connect(':memory:')) as db:
  db.deserialize(raw)
  if 'forge_meta' not in tables(db):raise ValueError('Not a FORGE snapshot')
  return inspect_db(db)

def restore_bytes(raw,out):
 # Restore to a NEW file. Reset streams; invalidate all outstanding approvals.
 with closing(sqlite3.connect(':memory:')) as db:
  db.deserialize(raw);before=inspect_db(db);names=tables(db)
  if 'forge_meta' not in names:raise ValueError('Not a FORGE snapshot')
  with db:
   if 'forge_sync_meta' in names:
    for k in ('stream','head'):db.execute('UPDATE forge_sync_meta SET value=? WHERE key=?',(str(uuid.uuid4()),k))
    db.execute('DELETE FROM forge_sync_journal');db.execute('DELETE FROM forge_sync_devices')
   if 'forge_event_meta' in names:db.execute("UPDATE forge_event_meta SET value=? WHERE key='stream'",(str(uuid.uuid4()),))
   if 'forge_events' in names:db.execute('DELETE FROM forge_events')
   if 'forge_agent_jobs' in names:
    for jid,body in db.execute('SELECT id,body FROM forge_agent_jobs').fetchall():
     j=json.loads(body)
     if j['status'] in ('pending','approved','running','uncertain'):
      j['status']='cancelled';db.execute('UPDATE forge_agent_jobs SET body=? WHERE id=?',(json.dumps(j,ensure_ascii=False),jid))
      if 'forge_agent_log' in names:db.execute('INSERT INTO forge_agent_log(job_id,step,event,stamp) VALUES (?,NULL,?,?)',(jid,'job.restore.cancelled',delta_sync.stamp()))
  after=inspect_db(db);private_write(out,db.serialize());return {'before':before,'restored':after,'warning':'Plaintext restored database. Review unsynced devices and external effects before starting.'}

def preflight(connect,backup_fn):
 """Additive migration with pre-upgrade snapshot; no automatic downgrade."""
 with closing(connect()) as db:
  ver=db.execute('PRAGMA user_version').fetchone()[0]
  if ver not in (0,VERSION):raise ValueError('Unsupported schema version')
  if ver==0:
   if 'forge_meta' in tables(db):inspect_db(db);backup_fn(db)
   elif tables(db)-{'sqlite_sequence'}:raise ValueError('Refusing to initialize unrelated database')
   db.executescript(core.SCHEMA)
   with db:
    for sql in INDEXES.split(';'):
     if sql.strip():db.execute(sql)
    db.execute('PRAGMA user_version=29')
  return inspect_db(db)

def release_manifest(root):
 root=pathlib.Path(root)
 return {'release':'3.0','files':{str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(root.rglob('*')) if p.is_file() and not p.is_symlink() and p.name!='RELEASE_MANIFEST.json' and '__pycache__' not in p.parts}}

def verify_release(root):
 root=pathlib.Path(root);m=json.loads((root/'RELEASE_MANIFEST.json').read_text());bad=[]
 for name,d in m['files'].items():
  p=root/name
  if not p.resolve().is_relative_to(root.resolve()) or p.is_symlink() or not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=d:bad.append(name)
 return {'release':m['release'],'checked':len(m['files']),'mismatches':bad,'authenticated':False}

def stage_release(archive,out,expected):
 """Verify a separately trusted SHA-256, then stage files into a new folder. Never activate."""
 archive=pathlib.Path(archive);out=pathlib.Path(out)
 if archive.stat().st_size>64*1024*1024 or hashlib.sha256(archive.read_bytes()).hexdigest()!=expected:raise ValueError('Archive SHA-256 mismatch or size limit')
 with zipfile.ZipFile(archive) as z:
  entries=z.infolist();paths=set();root=None
  if len(entries)>500 or sum(e.file_size for e in entries)>64*1024*1024:raise ValueError('Release limits')
  for e in entries:
   parts=pathlib.PurePosixPath(e.filename).parts
   if e.filename.rstrip('/')!='/'.join(parts):raise ValueError('Noncanonical archive path')
   if not parts or e.filename.startswith('/') or '\\' in e.filename or any(x in ('..','.') or ':' in x for x in parts) or stat.S_ISLNK(e.external_attr>>16):raise ValueError('Unsafe archive path')
   if root is None:root=parts[0]
   if parts[0]!=root or (not e.is_dir() and len(parts)<2):raise ValueError('Single release root required')
   if e.filename in paths:raise ValueError('Duplicate archive path')
   paths.add(e.filename)
  m=json.loads(z.read(root+'/RELEASE_MANIFEST.json'));expected_files=set(m['files'])|{'RELEASE_MANIFEST.json'}
  actual={str(pathlib.PurePosixPath(e.filename).relative_to(root)) for e in entries if not e.is_dir()}
  if m.get('release')!='3.0' or actual!=expected_files:raise ValueError('Manifest file list mismatch')
  for name,d in m['files'].items():
   if hashlib.sha256(z.read(root+'/'+name)).hexdigest()!=d:raise ValueError('Manifest checksum mismatch')
  out.mkdir(mode=0o700)
  try:
   for name in sorted(actual):private_write(out/name,z.read(root+'/'+name))
   result=verify_release(out)
   if result['mismatches']:raise ValueError('Staging verification failed')
  except BaseException:shutil.rmtree(out);raise
 return {'staged':str(out),'checked':result['checked'],'activated':False}

def main():
 p=argparse.ArgumentParser();s=p.add_subparsers(dest='cmd',required=True)
 k=s.add_parser('keygen');k.add_argument('path')
 for cmd in ('snapshot','verify','restore'):
  a=s.add_parser(cmd);a.add_argument('source');a.add_argument('--key',required=True)
  if cmd!='verify':a.add_argument('output')
 a=s.add_parser('inspect');a.add_argument('source')
 a=s.add_parser('release-check');a.add_argument('--root',default=str(core.ROOT))
 a=s.add_parser('release-stage');a.add_argument('archive');a.add_argument('output');a.add_argument('--sha256',required=True)
 a=s.add_parser('cipher-init');a.add_argument('output');a.add_argument('--key',required=True)
 x=p.parse_args();os.umask(0o077)
 if x.cmd=='keygen':private_write(x.path,secrets.token_bytes(32));print('Key created; keep a separate offline copy.');return
 if x.cmd=='release-check':r=verify_release(x.root);print(json.dumps(r,indent=2));sys.exit(bool(r['mismatches']))
 if x.cmd=='release-stage':print(json.dumps(stage_release(x.archive,x.output,x.sha256),indent=2));return
 if x.cmd=='cipher-init':
  if pathlib.Path(x.output).exists():raise ValueError('Refusing to overwrite')
  with closing(cipher_connect(x.output,key_read(x.key),True)) as db:db.executescript(core.SCHEMA);print(inspect_db(db))
  return
 if x.cmd in ('snapshot','inspect'):
  with closing(sqlite3.connect(pathlib.Path(x.source).resolve().as_uri()+'?mode=ro',uri=True)) as db:
   result=inspect_db(db)
   if x.cmd=='snapshot':private_write(x.output,seal(plain_snapshot(db),key_read(x.key)))
 else:
  raw=read_backup(x.source,key_read(x.key));result=verify_bytes(raw) if x.cmd=='verify' else restore_bytes(raw,x.output)
 print(json.dumps(result,indent=2))
if __name__=='__main__':main()

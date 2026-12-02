"""Real SQLite, AES-GCM, migration, recovery, read equivalence and release checks."""
import copy,hashlib,json,os,pathlib,sqlite3,tempfile,time
from contextlib import closing
from unittest.mock import patch
import FORGE_Server as core, platform_hardening as h, agent_gateway as ag, delta_sync
from test_settings import reference_read # original per-parent reader as reference

def fails(fn):
 try:fn()
 except Exception:return
 raise AssertionError('Expected failure')
with tempfile.TemporaryDirectory() as td:
 p=pathlib.Path(td);dbfile=p/'FORGE.sqlite';key=os.urandom(32);keypath=p/'key';h.private_write(keypath,key);assert h.key_read(keypath)==key;fails(lambda:h.private_write(keypath,key));keypath.chmod(0o644);fails(lambda:h.key_read(keypath));keypath.chmod(0o600)
 raw=b'hello doc';digest=hashlib.sha256(raw).hexdigest()
 s={'format':'forge-studio','version':1,'revision':0,'settings':{'theme':'dark'},'apps':[{'id':'a','name':'Test','tables':[{'id':'t','name':'T','fields':[{'id':'f','name':'Name','type':'text'}],'records':[{'id':f'r{i}','values':{'f':f'confidential {i}'}} for i in range(1500)]}]}], 'documents':[{'id':'d','title':'Doc','links':[{'tableId':'t','recordId':'r0'}],'versions':[{'id':'v','hash':digest,'size':len(raw),'name':'test.txt','mime':'text/plain','createdAt':'2026-11-29','text':'hello doc'}]}]}
 with closing(sqlite3.connect(dbfile)) as db:
  db.executescript(core.SCHEMA);core.validate(s);core.write(db,s);core.doc_put(db,digest,raw)
  s['revision']=1;s['apps'][0]['tables'][0]['records'][0]['values']['f']='new';core.write(db,s)
  ag.init(db);j={'id':'job','status':'approved','steps':[{'status':'approved'}],'plan':{},'createdAt':'now'}
  with db:ag.put(db,j,'step.approved',0)
  trace=[];db.set_trace_callback(trace.append);t=time.perf_counter();a=reference_read(db);old_time=time.perf_counter()-t;old_count=len(trace);trace.clear();t=time.perf_counter();b=h.read_fast(db);new_time=time.perf_counter()-t;new_count=len(trace);db.set_trace_callback(None);assert a==b and new_count<old_count/10
  print(f'PASS batch read equal, {old_count} -> {new_count} SQL statements; illustrative {old_time:.4f}s -> {new_time:.4f}s (single local run)')
  snap=h.plain_snapshot(db);report=h.verify_bytes(snap);assert report['files']==1 and report['jobs']==1 and report['journal']==2 and report['missingFiles']==0
  enc=h.seal(snap,key);assert b'confidential' not in enc and h.unseal(enc,key)==snap;fails(lambda:h.unseal(enc,os.urandom(32)));fails(lambda:h.unseal(enc[:-1]+bytes([enc[-1]^1]),key));fails(lambda:h.unseal(enc[:-1],key))
  out=p/'restored.sqlite';r=h.restore_bytes(snap,out);assert r['restored']['journal']==0;fails(lambda:h.restore_bytes(snap,out))
  with closing(sqlite3.connect(out)) as recovered:
   assert h.read_fast(recovered)==a and core.doc_get(recovered,digest)==raw
   assert json.loads(recovered.execute('SELECT body FROM forge_agent_jobs').fetchone()[0])['status']=='cancelled'
   assert delta_sync.meta(recovered)['stream']!=delta_sync.meta(db)['stream']
   assert recovered.execute('SELECT COUNT(*) FROM forge_events').fetchone()[0]==0
  with db:db.execute('UPDATE forge_document_blobs SET content=? WHERE hash=?',(b'x'*len(raw),digest))
  fails(lambda:h.inspect_db(db))
  with db:db.execute('UPDATE forge_document_blobs SET content=? WHERE hash=?',(raw,digest))
  print('PASS real authenticated encrypted full snapshot, wrong key/tamper/truncation, file hashes, no-overwrite restore, stream reset, cancelled approvals')
 backups=[];connect=lambda:sqlite3.connect(dbfile)
 assert h.preflight(connect,lambda db:backups.append(h.plain_snapshot(db)))['schema']==29 and len(backups)==1
 assert h.preflight(connect,lambda db:backups.append(None))['schema']==29 and len(backups)==1
 with closing(connect()) as db:
  with db:db.execute('PRAGMA user_version=30')
 fails(lambda:h.preflight(connect,lambda db:None))
 # Fail-closed SQLCipher on plaintext or missing driver; actual encrypted DB not tested.
 fails(lambda:h.cipher_connect(dbfile,key));fails(lambda:h.cipher_connect(p/'missing',key));assert not (p/'missing').exists()
 root=p/'release';root.mkdir();(root/'test.txt').write_text('ok');(root/'RELEASE_MANIFEST.json').write_text(json.dumps(h.release_manifest(root)));assert not h.verify_release(root)['mismatches'];(root/'test.txt').write_text('changed');assert h.verify_release(root)['mismatches']==['test.txt']
 print('PASS additive migration backup once, future schema rejection, SQLCipher fail-closed path, release checksum mismatch')

with tempfile.TemporaryDirectory() as td:
 import zipfile
 p=pathlib.Path(td);root=p/'source';root.mkdir();(root/'a.txt').write_text('a');(root/'RELEASE_MANIFEST.json').write_text(json.dumps(h.release_manifest(root)))
 archive=p/'release.zip'
 with zipfile.ZipFile(archive,'w') as z:
  for f in root.iterdir():z.write(f,'FORGE/'+f.name)
 digest=hashlib.sha256(archive.read_bytes()).hexdigest();assert h.stage_release(archive,p/'staged',digest)['activated'] is False;assert (p/'staged/a.txt').read_text()=='a'
 fails(lambda:h.stage_release(archive,p/'staged',digest));fails(lambda:h.stage_release(archive,p/'wrong','0'*64))
 with zipfile.ZipFile(archive,'a') as z:z.writestr('FORGE/../escape','bad')
 fails(lambda:h.stage_release(archive,p/'unsafe',hashlib.sha256(archive.read_bytes()).hexdigest()));assert not (p/'escape').exists()
 print('PASS release staging: external checksum, exact file set, no overwrite, traversal rejection')

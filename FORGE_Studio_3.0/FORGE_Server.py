#!/usr/bin/env python3
"""FORGE Studio 1.0 – shared SQLite host (Python 3 standard library)."""
import copy, dataclasses, json, sqlite3, pathlib, tempfile, os, webbrowser, threading, uuid
from http.server import BaseHTTPRequestHandler, HTTPServer
from formula_validation import validate_formulas
from factory_validation import validate_factory
import delta_sync, hashlib
ROOT=pathlib.Path(__file__).resolve().parent
DB=ROOT/'FORGE.sqlite'; HTML=ROOT/'FORGE_Studio_1.0.html'
SCHEMA='''PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS forge_meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS forge_apps(id TEXT PRIMARY KEY,position INTEGER NOT NULL,definition TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS forge_tables(id TEXT PRIMARY KEY,app_id TEXT NOT NULL REFERENCES forge_apps(id),position INTEGER NOT NULL,definition TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS forge_fields(id TEXT PRIMARY KEY,table_id TEXT NOT NULL REFERENCES forge_tables(id),position INTEGER NOT NULL,definition TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS forge_records(id TEXT PRIMARY KEY,table_id TEXT NOT NULL REFERENCES forge_tables(id),position INTEGER NOT NULL,definition TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS forge_values(record_id TEXT NOT NULL REFERENCES forge_records(id),field_id TEXT NOT NULL REFERENCES forge_fields(id),value_json TEXT NOT NULL,PRIMARY KEY(record_id,field_id));
CREATE TABLE IF NOT EXISTS forge_event_meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS forge_events(seq INTEGER PRIMARY KEY AUTOINCREMENT, revision INTEGER NOT NULL, kind TEXT NOT NULL, table_id TEXT NOT NULL, record_id TEXT NOT NULL, stamp TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS forge_audit(seq INTEGER PRIMARY KEY AUTOINCREMENT, stamp TEXT NOT NULL, actor TEXT NOT NULL, kind TEXT NOT NULL, revision INTEGER, detail TEXT NOT NULL);''' 
def js(x):return json.dumps(x,ensure_ascii=False,allow_nan=False,separators=(',',':'))
def omit(x,*keys):return {k:v for k,v in x.items() if k not in keys}
def integrity(db):
 if db.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise ValueError('SQLite integrity')
 if db.execute('PRAGMA foreign_key_check').fetchone():raise ValueError('SQLite foreign keys')
def read(db):
 """Workspace from SQLite after integrity checks; five ordered scans (formerly read_fast)."""
 integrity(db)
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
def event_records(s):
 return {(t['id'],r['id']):r['values'] for a in (s or {}).get('apps',[]) for t in a['tables'] for r in t['records']}

def append_events(db,previous,s):
 # Same transaction as the workspace; no values are included in the event stream.
 db.execute("INSERT OR IGNORE INTO forge_event_meta VALUES ('stream',?)",(str(uuid.uuid4()),))
 if previous is None:return # initial import is a baseline, not a flood of create events
 old,new=event_records(previous),event_records(s)
 stamp=datetime.datetime.now(datetime.timezone.utc).isoformat()
 for key in sorted(old.keys()|new.keys()):
  if key not in old:kind='record.created'
  elif key not in new:kind='record.deleted'
  elif json.dumps(old[key],sort_keys=True)==json.dumps(new[key],sort_keys=True):continue
  else:kind='record.updated'
  db.execute('INSERT INTO forge_events(revision,kind,table_id,record_id,stamp) VALUES (?,?,?,?,?)',(s.get('revision',0),kind,*key,stamp))
 db.execute('DELETE FROM forge_events WHERE seq <= (SELECT COALESCE(MAX(seq),0)-10000 FROM forge_events)')

def audit_event(db,actor,kind,revision=None,detail=''):
 db.execute('INSERT INTO forge_audit(stamp,actor,kind,revision,detail) VALUES (?,?,?,?,?)',(datetime.datetime.now(datetime.timezone.utc).isoformat(),actor,kind,revision,detail))
 db.execute('DELETE FROM forge_audit WHERE seq <= (SELECT COALESCE(MAX(seq),0)-10000 FROM forge_audit)')
def audit_read(db):
 if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='forge_audit'").fetchone():return []
 return [dict(zip(('seq','stamp','actor','kind','revision','detail'),r)) for r in db.execute('SELECT seq,stamp,actor,kind,revision,detail FROM forge_audit ORDER BY seq DESC LIMIT 200')]

def write_workspace_rows(db,s):
 """Update changed rows only. Caller owns the workspace/journal transaction.

 Parents are inserted/updated first, then stale children are deleted first.
 This also supports moving existing tables, fields and records between parents
 without replacing their identities or temporarily breaking foreign keys.
 """
 specs=(
  ('forge_apps',('id','position','definition'),1),
  ('forge_tables',('id','app_id','position','definition'),1),
  ('forge_fields',('id','table_id','position','definition'),1),
  ('forge_records',('id','table_id','position','definition'),1),
  ('forge_values',('record_id','field_id','value_json'),2),
 )
 rows={name:{} for name,_,_ in specs}
 def add(name,key,row):
  if key in rows[name]:raise ValueError('Duplicate workspace row: '+name)
  rows[name][key]=row
 for ai,a in enumerate(s['apps']):
  add('forge_apps',(a['id'],),(a['id'],ai,js(omit(a,'tables'))))
  for ti,t in enumerate(a['tables']):
   add('forge_tables',(t['id'],),(t['id'],a['id'],ti,js(omit(t,'fields','records'))))
   for fi,f in enumerate(t['fields']):add('forge_fields',(f['id'],),(f['id'],t['id'],fi,js(f)))
   for ri,r in enumerate(t['records']):
    add('forge_records',(r['id'],),(r['id'],t['id'],ri,js(omit(r,'values'))))
    for k,v in r['values'].items():add('forge_values',(r['id'],k),(r['id'],k,js(v)))
 stale=[]
 for name,columns,nkeys in specs:
  current={row[:nkeys]:row for row in db.execute('SELECT '+','.join(columns)+' FROM '+name)}
  wanted=rows[name]
  updates=[row for key,row in wanted.items() if current.get(key)!=row]
  if updates:
   sql='INSERT INTO '+name+' ('+','.join(columns)+') VALUES ('+','.join('?' for _ in columns)+') ON CONFLICT ('+','.join(columns[:nkeys])+') DO UPDATE SET '+','.join(c+'=excluded.'+c for c in columns[nkeys:])
   db.executemany(sql,updates)
  stale.append((name,columns[:nkeys],current.keys()-wanted.keys()))
 for name,keys,removed in reversed(stale):
  if removed:db.executemany('DELETE FROM '+name+' WHERE '+' AND '.join(k+'=?' for k in keys),removed)
 db.execute("INSERT INTO forge_meta(key,value) VALUES ('workspace',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value WHERE value<>excluded.value",(js(omit(s,'apps')),))

def write(db,s,actor='workspace',receipt=None) :
 if s.get('format')!='forge-studio' or s.get('version')!=1 or not isinstance(s.get('apps'),list):raise ValueError('FORGE format')
 db.executescript(SCHEMA)
 delta_sync.init(db)
 previous=read(db)
 with db:
  write_workspace_rows(db,s)
  append_events(db,previous,s)
  audit_event(db,actor,'workspace.committed',s.get('revision'), 'initial' if previous is None else 'update')
  token=delta_sync.append(db,previous,s,receipt)
  if receipt:db.execute('UPDATE forge_sync_devices SET stamp=?,revision=? WHERE id=?',(delta_sync.stamp(),s['revision'],receipt[1]))
 return token

class _Fallback(Exception):
 """The general sync path must decide; nothing has been written yet."""

RESERVED_IDS=('__proto__','constructor','prototype')

def _contiguous(rows):
 # List index equals stored position, as written by write_workspace_rows.
 return [row[1] for row in rows]==list(range(len(rows)))

class _TableEdit:
 """One table's record list while a sync patch is replayed; records load on demand."""
 def __init__(self,db,app,table,fields):
  self.db=db;self.app=app;self.table=table;self.fields=fields
  rows=db.execute('SELECT id,position FROM forge_records WHERE table_id=? ORDER BY position',(table['id'],)).fetchall()
  if not _contiguous(rows):raise _Fallback()
  self.old_ids=[row[0] for row in rows];self.ids=list(self.old_ids)
  self.old={}       # id -> stored record with values
  self.new={}       # id -> record after the patch (touched or inserted)
  self.inserted=set()
 def load(self,rid):
  if rid not in self.old:
   row=self.db.execute('SELECT definition FROM forge_records WHERE id=? AND table_id=?',(rid,self.table['id'])).fetchone()
   record=json.loads(row[0])
   record['values']={k:json.loads(v) for k,v in self.db.execute('SELECT field_id,value_json FROM forge_values WHERE record_id=?',(rid,))}
   self.old[rid]=record
  return self.old[rid]
 def record(self,index):
  if type(index) is not int or not 0<=index<len(self.ids):raise _Fallback()
  rid=self.ids[index]
  if rid not in self.new:self.new[rid]=copy.deepcopy(self.load(rid))
  return self.new[rid]
 def splice(self,index,count,items):
  if type(index) is not int or type(count) is not int or type(items) is not list:raise _Fallback()
  if not 0<=index<=len(self.ids) or not 0<=count<=len(self.ids)-index:raise _Fallback()
  removed=self.ids[index:index+count];outside=set(self.ids[:index]+self.ids[index+count:])
  added=[]
  for item in items:
   rid=item.get('id') if type(item) is dict else None
   # An ID still elsewhere in the list would be a duplicate: the general path rejects it.
   if not isinstance(rid,str) or rid in outside or rid in added or not isinstance(item.get('values'),dict):raise _Fallback()
   added.append(rid)
  for rid in removed:
   if rid not in added:self.new.pop(rid,None);self.inserted.discard(rid)
  for item in items:
   rid=item['id']
   # Stored records named again (canonical diffs re-send a replaced range) are updates.
   if rid in self.old_ids:self.load(rid)
   else:self.inserted.add(rid)
   self.new[rid]=copy.deepcopy(item)
  self.ids[index:index+count]=added
 def deleted(self):
  final=set(self.ids);return [rid for rid in self.old_ids if rid not in final]
 def touched(self):
  return [rid for rid in self.ids if rid in self.new]

def _replay(db,patch,tables,stamps,apps):
 """Apply patch operations to _TableEdit models; raise _Fallback for anything else."""
 def table_edit(ai,ti):
  if (ai,ti) in tables:return tables[(ai,ti)]
  if not 0<=ai<len(apps):raise _Fallback()
  app=json.loads(apps[ai][2])
  if app.get('id')=='forge:leadership:v1':raise _Fallback()
  rows=db.execute('SELECT id,position,definition FROM forge_tables WHERE app_id=? ORDER BY position',(apps[ai][0],)).fetchall()
  if not _contiguous(rows) or not 0<=ti<len(rows):raise _Fallback()
  table=json.loads(rows[ti][2])
  fields={f['id']:f for f in (json.loads(d) for (d,) in db.execute('SELECT definition FROM forge_fields WHERE table_id=?',(rows[ti][0],)))}
  tables[(ai,ti)]=_TableEdit(db,app,table,fields)
  return tables[(ai,ti)]
 for op in patch:
  if type(op) is not dict or not isinstance(op.get('path'),list):raise _Fallback()
  kind=op.get('op');path=op['path']
  if not (kind=='set' and set(op)=={'op','path','value'} or kind=='del' and set(op)=={'op','path'} or kind=='splice' and set(op)=={'op','path','index','count','items'}):raise _Fallback()
  if path==['revision'] and kind=='set':continue # replaced by the server revision
  if path==['updatedAt'] and kind=='set':
   if not isinstance(op['value'],str) or len(op['value'])>40:raise _Fallback()
   stamps['updatedAt']=op['value'];continue
  if len(path)<5 or path[0]!='apps' or path[2]!='tables' or path[4]!='records' or type(path[1]) is not int or type(path[3]) is not int:raise _Fallback()
  edit=table_edit(path[1],path[3])
  if len(path)==5:
   if kind!='splice':raise _Fallback()
   edit.splice(op['index'],op['count'],op['items']);continue
  if kind=='splice':raise _Fallback()
  record=edit.record(path[5]);tail=path[6:]
  if len(tail)==2 and tail[0]=='values' and isinstance(tail[1],str) and tail[1] not in delta_sync.BAD:target=record['values'];key=tail[1]
  elif len(tail)==1 and isinstance(tail[0],str) and tail[0] not in ('id','values') and tail[0] not in delta_sync.BAD:target=record;key=tail[0]
  else:raise _Fallback()
  if kind=='set':target[key]=copy.deepcopy(op['value'])
  elif key in target:del target[key]
  else:raise _Fallback()

def _check_ops(db,meta,tables):
 """Full validation restricted to what the replayed operations can change.

 The stored workspace passed full validation when it was committed. Record
 operations can only break: record IDs, cell types, empty formula cells, and
 workflow values that reference a deleted record. Everything else is untouched.
 """
 inserted=set()
 for edit in tables.values():
  for rid in edit.touched():
   record=edit.new[rid]
   if not isinstance(record.get('values'),dict):raise _Fallback()
   for key,value in record['values'].items():
    field=edit.fields.get(key)
    if field is None or field.get('type')=='formula' or value is not None and type(value) not in (str,int,float,bool):raise _Fallback()
   try:js(record)
   except ValueError:raise _Fallback() # NaN/Infinity
  for rid in edit.inserted:
   if not 0<len(rid)<=200 or rid in RESERVED_IDS or rid in inserted:raise _Fallback()
   inserted.add(rid)
 for rid in inserted:
  for name in ('forge_apps','forge_tables','forge_fields','forge_records'):
   if db.execute('SELECT 1 FROM '+name+' WHERE id=?',(rid,)).fetchone():raise _Fallback()
 deleted={rid:edit.table['id'] for edit in tables.values() for rid in edit.deleted()}
 workflows=meta.get('workflows')
 if deleted and workflows:
  targets=set(deleted.values());relations=set()
  for fid,definition in db.execute('SELECT id,definition FROM forge_fields'):
   f=json.loads(definition)
   if f.get('type')=='relation' and f.get('target') in targets:relations.add(fid)
  for w in workflows:
   values=w.get('values') if isinstance(w,dict) else None
   if isinstance(values,dict) and any(k in relations and isinstance(v,str) and v in deleted for k,v in values.items()):raise _Fallback()

def _journal_ops(meta,state,tables):
 """The patch delta_sync.diff(previous, state) would produce, from touched records only.

 Untouched records are the same small stub in old and new lists: the canonical
 diff matches them by ID and finds them equal, so its order and paths stay exact.
 """
 journal=[]
 if 'updatedAt' in state and 'updatedAt' not in meta:journal.append({'op':'set','path':['updatedAt'],'value':state['updatedAt']})
 for (ai,ti) in sorted(tables):
  edit=tables[(ai,ti)];stubs={}
  def stub(rid):return stubs.setdefault(rid,{'id':rid})
  old=[edit.old.get(rid) or stub(rid) for rid in edit.old_ids]
  new=[edit.new.get(rid) or stub(rid) for rid in edit.ids]
  for op in delta_sync._diff(old,new,('apps',ai,'tables',ti,'records'),{}):
   if op['op']=='splice':op['items']=[edit.new.get(item['id']) or edit.load(item['id']) for item in op['items']]
   journal.append(op)
 journal.append({'op':'set','path':['revision'],'value':state['revision']})
 if 'updatedAt' in state and 'updatedAt' in meta and not delta_sync.equal(meta['updatedAt'],state['updatedAt']):journal.append({'op':'set','path':['updatedAt'],'value':state['updatedAt']})
 return journal

def _plan_ops(db,patch):
 """Plan a record-level sync batch without reading the whole workspace.

 Supported: cell values and record keys (set/del), record insertion and deletion
 (splice), workspace updatedAt and revision, across any non-protected tables.
 Returns None when the general path must decide; nothing is written here.
 """
 if not isinstance(patch,list) or not 1<=len(patch)<=5000:return None
 row=db.execute("SELECT value FROM forge_meta WHERE key='workspace'").fetchone()
 if not row:return None
 guard=row[0];meta=json.loads(guard)
 # Non-canonical legacy metadata is normalized by the general writer.
 if not isinstance(meta,dict) or 'apps' in meta or type(meta.get('revision')) is not int or js(meta)!=guard:return None
 apps=db.execute('SELECT id,position,definition FROM forge_apps ORDER BY position').fetchall()
 if not _contiguous(apps):return None
 tables={};stamps={}
 try:
  _replay(db,patch,tables,stamps,apps)
  _check_ops(db,meta,tables)
 except (_Fallback,KeyError,TypeError,AttributeError):return None
 state=dict(meta);state.update(stamps);state['revision']=meta['revision']+1
 return {'guard':guard,'meta':meta,'state':state,'tables':tables,'journal':_journal_ops(meta,state,tables)}

def _commit_ops(db,plan,actor,receipt):
 """Write a planned batch atomically; None selects the general writer (metadata reformatted)."""
 meta,state,tables=plan['meta'],plan['state'],plan['tables']
 stamp=datetime.datetime.now(datetime.timezone.utc).isoformat();events=[]
 with db:
  # Guard the exact stored metadata text, including its revision, against a stale commit.
  if db.execute("UPDATE forge_meta SET value=? WHERE key='workspace' AND value=?",(js(state),plan['guard'])).rowcount!=1:
   row=db.execute("SELECT value FROM forge_meta WHERE key='workspace'").fetchone()
   if row and delta_sync.equal(json.loads(row[0]),meta):return None
   raise ValueError('Workspace changed before sync commit')
  for edit in tables.values():
   tid=edit.table['id'];old_position={rid:i for i,rid in enumerate(edit.old_ids)}
   for rid in edit.deleted():
    db.execute('DELETE FROM forge_values WHERE record_id=?',(rid,))
    db.execute('DELETE FROM forge_records WHERE id=? AND table_id=?',(rid,tid))
    events.append((tid,rid,'record.deleted'))
   moved=[]
   for position,rid in enumerate(edit.ids):
    if rid in edit.inserted:
     record=edit.new[rid]
     db.execute('INSERT INTO forge_records(id,table_id,position,definition) VALUES (?,?,?,?)',(rid,tid,position,js(omit(record,'values'))))
     db.executemany('INSERT INTO forge_values(record_id,field_id,value_json) VALUES (?,?,?)',[(rid,k,js(v)) for k,v in record['values'].items()])
     events.append((tid,rid,'record.created'));continue
    if old_position[rid]!=position:moved.append((position,rid,tid))
    if rid not in edit.new:continue
    old,new=edit.old[rid],edit.new[rid]
    if js(omit(old,'values'))!=js(omit(new,'values')):
     db.execute('UPDATE forge_records SET definition=? WHERE id=? AND table_id=?',(js(omit(new,'values')),rid,tid))
    for key,value in new['values'].items():
     if key not in old['values'] or js(old['values'][key])!=js(value):
      db.execute('INSERT INTO forge_values(record_id,field_id,value_json) VALUES (?,?,?) ON CONFLICT(record_id,field_id) DO UPDATE SET value_json=excluded.value_json',(rid,key,js(value)))
    for key in old['values'].keys()-new['values'].keys():
     db.execute('DELETE FROM forge_values WHERE record_id=? AND field_id=?',(rid,key))
    if json.dumps(old['values'],sort_keys=True)!=json.dumps(new['values'],sort_keys=True):events.append((tid,rid,'record.updated'))
   if moved:db.executemany('UPDATE forge_records SET position=? WHERE id=? AND table_id=?',moved)
  db.execute("INSERT OR IGNORE INTO forge_event_meta VALUES ('stream',?)",(str(uuid.uuid4()),))
  # Same order as append_events: sorted by (table ID, record ID).
  for tid,rid,kind in sorted(events):
   db.execute('INSERT INTO forge_events(revision,kind,table_id,record_id,stamp) VALUES (?,?,?,?,?)',(state['revision'],kind,tid,rid,stamp))
  db.execute('DELETE FROM forge_events WHERE seq <= (SELECT COALESCE(MAX(seq),0)-10000 FROM forge_events)')
  audit_event(db,actor,'workspace.committed',state['revision'],'update')
  token=delta_sync.append_patch(db,state['revision'],plan['journal'],receipt)
  if receipt:db.execute('UPDATE forge_sync_devices SET stamp=?,revision=? WHERE id=?',(delta_sync.stamp(),state['revision'],receipt[1]))
 return token

def pull_light(db,stream,token,rev):
 """Sync pull without reading the whole workspace; None selects the snapshot path.

 Polls of up-to-date clients and journal deltas need only the stored revision.
 Like other reads they skip the SQLite integrity check; writes, startup and
 backups still run it. Metadata and journal are read in one transaction.
 """
 db.execute('BEGIN')
 try:
  row=db.execute("SELECT value FROM forge_meta WHERE key='workspace'").fetchone()
  if row is None:head=None
  else:
   meta=json.loads(row[0])
   if not isinstance(meta,dict) or type(meta.get('revision')) is not int:return None
   head=meta['revision']
  return delta_sync.pull_head(db,head,stream,token,rev)
 finally:db.rollback()

import argparse, base64, hmac, secrets, ssl, subprocess, ipaddress, datetime, sys
from urllib.parse import urlsplit, parse_qs
from contextlib import closing

# One HTTPServer request at a time: revision check, backup and write cannot interleave.
# Only this process should modify the database. SQLite transactions protect the write.
def sqlite_connect():
 db=sqlite3.connect(DB,timeout=10);db.execute('PRAGMA foreign_keys=ON');db.execute('PRAGMA trusted_schema=OFF');return db

# FORGE 2.4: document metadata in workspace; binary objects in separate SQLite table.
DOC_MAX=10*1024*1024
DOC_QUOTA=100*1024*1024
DOC_SCHEMA='''CREATE TABLE IF NOT EXISTS forge_document_blobs(hash TEXT PRIMARY KEY, size INTEGER NOT NULL, content BLOB NOT NULL CHECK(length(content)=size));'''
def doc_hash(x):return isinstance(x,str) and len(x)==64 and all(c in '0123456789abcdef' for c in x)
def validate_documents(s):
 if 'documents' not in s:return
 docs=s['documents'];assert isinstance(docs,list) and len(docs)<=500,'Invalid documents'
 ids=set();sizes={};text_total=0
 def text(x,n,nonempty=False):return isinstance(x,str) and len(x)<=n and (not nonempty or bool(x.strip()))
 def ident(x):
  assert text(x,200,True) and x not in ('__proto__','constructor','prototype') and x not in ids,'Invalid document/version ID';ids.add(x)
 for d in docs:
  assert isinstance(d,dict) and set(d)=={'id','title','links','versions'},'Invalid document';ident(d['id']);assert text(d['title'],150,True),'Invalid title'
  assert isinstance(d['links'],list) and len(d['links'])<=20,'Invalid links';links=set()
  for l in d['links']:
   assert isinstance(l,dict) and set(l)=={'tableId','recordId'} and text(l['tableId'],200,True) and text(l['recordId'],200,True),'Invalid link'
   pair=(l['tableId'],l['recordId']);assert pair not in links,'Duplicate link';links.add(pair)
  assert isinstance(d['versions'],list) and 1<=len(d['versions'])<=50,'Invalid versions'
  for v in d['versions']:
   assert isinstance(v,dict) and set(v)=={'id','hash','size','name','mime','createdAt','text'},'Invalid version';ident(v['id'])
   assert doc_hash(v['hash']) and type(v['size']) is int and 0<=v['size']<=DOC_MAX,'Invalid file hash/size'
   assert sizes.setdefault(v['hash'],v['size'])==v['size'],'Hash size mismatch'
   assert text(v['name'],255,True) and text(v['mime'],150) and text(v['createdAt'],40,True) and text(v['text'],100000),'Invalid file metadata'
   text_total+=len(v['text']);assert text_total<=2000000,'Text index limit'

def doc_versions(state):
 return {v['hash']:v['size'] for d in (state or {}).get('documents',[]) for v in d['versions']}
def doc_init(db):db.execute(DOC_SCHEMA)
def doc_inventory(db):
 doc_init(db);return dict(db.execute('SELECT hash,size FROM forge_document_blobs'))
def doc_get(db,h):
 doc_init(db);row=db.execute('SELECT size,content FROM forge_document_blobs WHERE hash=?',(h,)).fetchone()
 if row is None:return None
 if len(row[1])!=row[0] or hashlib.sha256(row[1]).hexdigest()!=h:raise ValueError('Document integrity failure')
 return row[1]
def doc_put(db,h,raw):
 if not doc_hash(h) or len(raw)>DOC_MAX or hashlib.sha256(raw).hexdigest()!=h:raise ValueError('Invalid file hash')
 doc_init(db)
 existing=doc_get(db,h)
 if existing is not None:return False
 if db.execute('SELECT COUNT(*) FROM forge_document_blobs').fetchone()[0]>=25000 or db.execute('SELECT COALESCE(SUM(size),0) FROM forge_document_blobs').fetchone()[0]+len(raw)>DOC_QUOTA:raise OverflowError('Document quota')
 with db:
  db.execute('INSERT INTO forge_document_blobs VALUES (?,?,?)',(h,len(raw),raw));audit_event(db,'workspace','document.blob.stored',None,h)
 return True

MIND_MAX_NOTES=1000
MIND_NOTE_CHARS=50000
MIND_TOTAL_NOTE_CHARS=4000000

def wiki_units(text):
 # Match JavaScript string.length, including non-BMP characters such as emoji.
 return len(text.encode('utf-16-le',errors='surrogatepass'))//2

def validate_mind(s):
 if 'mind' not in s:return
 m=s['mind'];assert isinstance(m,dict) and set(m)=={'version','notes','edges','vectors'} and type(m['version']) is int and m['version']==1,'Mind format'
 assert all(isinstance(m[k],list) and len(m[k])<=n for k,n in [('notes',MIND_MAX_NOTES),('edges',3000),('vectors',250)]),'Mind limits'
 ids=set();pairs=set();dims={};total=0
 def text(x,n,required=False):return isinstance(x,str) and len(x)<=n and (not required or bool(x.strip()))
 def ident(x):
  assert text(x,200,True) and x not in ('__proto__','constructor','prototype') and x not in ids,'Mind ID';ids.add(x)
 def ref(x):return text(x,210,True) and any(x.startswith(p) and len(x)>len(p) for p in ('record:','document:','version:','wiki:'))
 for n in m['notes']:
  assert isinstance(n,dict) and set(n)=={'id','title','body','createdAt','updatedAt'},'Wiki format';ident(n['id'])
  assert text(n['title'],150,True) and text(n['body'],MIND_NOTE_CHARS) and wiki_units(n['body'])<=MIND_NOTE_CHARS and text(n['createdAt'],40,True) and text(n['updatedAt'],40,True),'Wiki fields';total+=wiki_units(n['body']);assert total<=MIND_TOTAL_NOTE_CHARS,'Wiki text limit'
 for e in m['edges']:
  assert isinstance(e,dict) and set(e)=={'id','from','to','label','createdAt'},'Mind edge';ident(e['id']);assert ref(e['from']) and ref(e['to']) and e['from']!=e['to'] and text(e['label'],80,True) and text(e['createdAt'],40,True),'Mind edge fields'
 for v in m['vectors']:
  assert isinstance(v,dict) and set(v)=={'id','source','model','digest','values'},'Embedding format';ident(v['id']);assert ref(v['source']) and text(v['model'],100,True) and doc_hash(v['digest']),'Embedding source/model'
  values=v['values'];assert isinstance(values,list) and 2<=len(values)<=1536 and all(type(x) in (int,float) and -1e6<=x<=1e6 for x in values) and any(x!=0 for x in values),'Embedding values'
  pair=(v['source'],v['model']);assert pair not in pairs and dims.setdefault(v['model'],len(values))==len(values),'Embedding duplicate/dimension';pairs.add(pair)

def validate(s):
 if not isinstance(s,dict) or s.get('format')!='forge-studio' or s.get('version')!=1 or not isinstance(s.get('apps'),list):raise ValueError('FORGE format')
 ids=set(); tables={}; relations=[]
 def ident(x):
  i=x['id'];assert isinstance(i,str) and 0<len(i)<=200 and i not in ('__proto__','constructor','prototype') and i not in ids,'Invalid ID';ids.add(i);return i
 def named(x):
  ident(x);assert isinstance(x['name'],str) and 0<len(x['name'].strip())<=150,'Invalid name'
 for a in s['apps']:
  named(a);assert isinstance(a['tables'],list)
  for t in a['tables']:
   named(t);tables[t['id']]=t;assert isinstance(t['fields'],list) and isinstance(t['records'],list)
   fields={}
   for f in t['fields']:
    named(f);fields[f['id']]=f;assert f['type'] in ('text','long','number','currency','date','boolean','select','email','url','relation','formula'),'Invalid type'
    if f['type']=='select':assert isinstance(f['options'],list) and all(isinstance(o,str) for o in f['options'])
    if f['type']=='relation':relations.append(f['target'])
    if f['type']=='formula':
     assert a['id']!='forge:leadership:v1' and not f.get('required') and f.get('resultType') in ('number','currency','text','date','boolean'),'Invalid formula type'
     assert isinstance(f.get('expression'),str) and 0<len(f['expression'].strip())<=4000,'Invalid formula expression'
   for r in t['records']:
    ident(r);assert isinstance(r['values'],dict)
    for k,v in r['values'].items():assert k in fields and fields[k]['type']!='formula' and (v is None or type(v) in (str,int,float,bool)),'Invalid value'
 assert all(t in tables for t in relations),'Missing relation target'
 if 'views' in s:
  views=s['views'];assert isinstance(views,list) and len(views)<=1000,'Invalid views';view_ids=set()
  for v in views:
   assert isinstance(v,dict) and isinstance(v.get('id'),str) and 0<len(v['id'])<=200 and v['id'] not in view_ids,'Invalid view ID';view_ids.add(v['id'])
   assert isinstance(v.get('name'),str) and 0<len(v['name'].strip())<=150 and v.get('kind') in ('table','kanban','calendar','gallery','timeline','graph'),'Invalid view definition'
   assert isinstance(v.get('tableId'),str),'Invalid view source'
   assert all(isinstance(v.get(k,''),str) for k in ('title','group','date','end','edge','sort','query')) and len(v.get('query',''))<=500,'Invalid view fields'
   assert isinstance(v.get('columns',[]),list) and all(isinstance(k,str) for k in v.get('columns',[])) and v.get('dir',1) in (-1,1),'Invalid view layout'
 if 'dashboards' in s:
  dashboards=s['dashboards'];assert isinstance(dashboards,list) and len(dashboards)<=100,'Invalid dashboards';dash_ids=set()
  def ds(v,n):return isinstance(v,str) and len(v)<=n
  def di(v):
   assert ds(v,200) and v and v not in dash_ids,'Invalid dashboard/widget ID';dash_ids.add(v)
  def dn(v):return ds(v,150) and bool(v.strip())
  for d in dashboards:
   assert isinstance(d,dict),'Invalid dashboard';di(d.get('id'))
   assert dn(d.get('name')) and ds(d.get('description'),2000) and type(d.get('nav')) is bool and ds(d.get('query'),500) and ds(d.get('filterField'),200) and ds(d.get('filterValue'),500),'Invalid dashboard definition'
   assert isinstance(d.get('widgets'),list) and len(d['widgets'])<=60,'Invalid widget list'
   for w in d['widgets']:
    assert isinstance(w,dict),'Invalid widget';di(w.get('id'))
    assert dn(w.get('name')) and w.get('kind') in ('kpi','bar','line','pie','view','form','text') and type(w.get('width')) is int and w['width'] in (3,4,6,8,12) and w.get('agg') in ('COUNT','SUM','AVG','MIN','MAX') and w.get('viewKind') in ('table','kanban','calendar','gallery','timeline','graph'),'Invalid widget definition'
    assert all(ds(w.get(k),200) for k in ('tableId','field','group','viewId')) and ds(w.get('text'),5000),'Invalid widget source'
 validate_formulas(s)
 validate_factory(s)
 validate_documents(s)
 validate_mind(s)
 js(s) # reject NaN and non-JSON values
 return s

def sqlite_backup(db):
 """Plain SQLite snapshot in Backups/, checked and limited to the newest 20."""
 folder=ROOT/'Backups';folder.mkdir(mode=0o700,exist_ok=True)
 path=folder/('FORGE_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.sqlite')
 with closing(sqlite3.connect(path)) as dst:
  db.backup(dst)
  if dst.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise ValueError('Backup integrity')
 path.chmod(0o600)
 for old in sorted(folder.glob('FORGE_*.sqlite'))[:-20]:old.unlink()

@dataclasses.dataclass(frozen=True)
class Settings:
 """Everything that differs between the server variants, chosen once at startup.

 FORGE_Server.py, FORGE_NodeRED.py and FORGE_Hardened.py build one Settings and
 pass it to configure(); nothing else replaces functions of this module.
 """
 connect:object=sqlite_connect   # () -> open SQLite connection
 backup:object=sqlite_backup     # (db) -> automatic snapshot before each write
 handler:object=None             # HTTP handler class; None means Handler
 require_auth:bool=False         # demand the password also on loopback
 database_encryption:str='none'  # 'none' | 'sqlcipher' (reported, and gates plaintext export)
 backup_encryption:str='none'    # 'none' | 'aes-gcm' | 'sqlcipher'

SETTINGS=Settings()

def configure(settings):
 """Activate settings for this process; returns them. Called once by each launcher."""
 global SETTINGS
 if not isinstance(settings,Settings) or not callable(settings.connect) or not callable(settings.backup):raise ValueError('Invalid server settings')
 if settings.handler is not None and not (isinstance(settings.handler,type) and issubclass(settings.handler,Handler)):raise ValueError('Handler must extend FORGE_Server.Handler')
 if settings.database_encryption not in ('none','sqlcipher') or settings.backup_encryption not in ('none','aes-gcm','sqlcipher'):raise ValueError('Unknown encryption mode')
 if settings.database_encryption=='sqlcipher' and settings.backup_encryption!='sqlcipher':raise ValueError('SQLCipher databases need SQLCipher snapshots')
 SETTINGS=settings
 return settings

def connect():return SETTINGS.connect()
def backup(db):return SETTINGS.backup(db)

class Handler(BaseHTTPRequestHandler):
 def setup(self):
  super().setup();self.connection.settimeout(20)
 def log_message(self,fmt,*args):
  # Do not log credentials or contents.
  print('[FORGE]',self.address_string(),fmt%args,flush=True)
 def send(self,code,body=b'',typ='application/json',extra=None):
  self.send_response(code);self.send_header('Content-Type',typ);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.send_header('X-Frame-Options','DENY');self.send_header('Content-Security-Policy',"frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
  for k,v in (extra or {}).items():self.send_header(k,v)
  self.end_headers();self.wfile.write(body)
 def error(self,code,msg):return self.send(code,js({'error':msg}).encode())
 def safe(self,write=False):
  host=self.headers.get('Host','');origin=self.headers.get('Origin');scheme=self.server.scheme
  if host not in self.server.hosts or (origin and origin!=scheme+'://'+host) or self.headers.get('Sec-Fetch-Site')=='cross-site':self.error(403,'Forbidden');return False
  if self.server.password:
   expected='Basic '+base64.b64encode(('forge:'+self.server.password).encode()).decode()
   if not hmac.compare_digest(self.headers.get('Authorization',''),expected):
    self.send(401,b'FORGE Login erforderlich','text/plain; charset=utf-8',{'WWW-Authenticate':'Basic realm="FORGE", charset="UTF-8"'});return False
  if write and self.headers.get('X-Forge-Write')!='1':self.error(403,'Write header missing');return False
  return True
 def security_status(self):
  with closing(connect()) as db:events=audit_read(db)
  return {'transport':self.server.scheme,'authentication':bool(self.server.password),'databaseEncryption':False,'audit':events}
 def do_GET(self):
  if not self.safe():return
  try:
   route=urlsplit(self.path).path
   if route=='/':
    if urlsplit(self.path).query!='mode=sqlite':return self.send(302,b'',extra={'Location':'/?mode=sqlite'})
    return self.send(200,HTML.read_bytes().replace(b'<head>',b'<head><script>window.FORGE_DELTA=true;</script>',1),'text/html; charset=utf-8')
   if route in ('/sw.js','/manifest.webmanifest','/icon-192.png','/icon-512.png'):
    types={'/sw.js':'text/javascript; charset=utf-8','/manifest.webmanifest':'application/manifest+json','/icon-192.png':'image/png','/icon-512.png':'image/png'}
    return self.send(200,(ROOT/route[1:]).read_bytes(),types[route])
   if route=='/api/sync':
    q=parse_qs(urlsplit(self.path).query);rev=q.get('revision',[''])[0];rev=int(rev) if rev else None
    with closing(connect()) as db:
     db.executescript(SCHEMA);delta_sync.init(db);result=pull_light(db,q.get('stream',[''])[0],q.get('token',[''])[0],rev)
     if result is None:result=delta_sync.pull(db,read(db),q.get('stream',[''])[0],q.get('token',[''])[0],rev)
    return self.send(200,js(result).encode())
   if route=='/api/sync/devices':
    with closing(connect()) as db:
     delta_sync.init(db);m=delta_sync.meta(db);rows=db.execute('SELECT id,name,stamp,revision FROM forge_sync_devices ORDER BY stamp DESC').fetchall();count=db.execute('SELECT COUNT(*) FROM forge_sync_journal').fetchone()[0]
    return self.send(200,js({'stream':m['stream'],'journal':count,'devices':[dict(zip(('id','name','lastSeen','revision'),r)) for r in rows]}).encode())
   if route=='/api/documents/inventory':
    with closing(connect()) as db:
     state=read(db);wanted=doc_versions(state);stored=doc_inventory(db)
    return self.send(200,js({'files':{h:n for h,n in stored.items() if h in wanted},'used':sum(stored.values()),'quota':DOC_QUOTA,'maxFile':DOC_MAX}).encode())
   if route=='/api/documents/blob':
    h=parse_qs(urlsplit(self.path).query).get('hash',[''])[0]
    if not doc_hash(h):return self.error(400,'Invalid hash')
    with closing(connect()) as db:
     if h not in doc_versions(read(db)):return self.error(404,'File not referenced')
     raw=doc_get(db,h)
    if raw is None:return self.error(404,'File pending')
    return self.send(200,raw,'application/octet-stream',{'Content-Disposition':'attachment; filename="'+h+'.bin"'})
   if route=='/api/ai/status':
    import intelligence_gateway as ai
    cfg=ai.config()
    if not self.server.password:cfg={**cfg,'enabled':False,'chatModels':[],'embeddingModels':[]}
    return self.send(200,js(cfg).encode())
   if route=='/api/security/status':return self.send(200,js(self.security_status()).encode())
   if route=='/api/workspace':
    with closing(connect()) as db:s=read(db)
    return self.send(200,js(s).encode() if s else b'')
   if route=='/api/database':
    with tempfile.TemporaryDirectory() as d:
     p=pathlib.Path(d)/'snapshot.sqlite'
     with closing(connect()) as src,closing(sqlite3.connect(p)) as dst:src.backup(dst)
     return self.send(200,p.read_bytes(),'application/vnd.sqlite3',{'Content-Disposition':'attachment; filename="FORGE.sqlite"'})
   return self.error(404,'Not found')
  except Exception as e:print('GET:',e,flush=True);return self.error(500,'Datenbankzugriff fehlgeschlagen')
 def do_POST(self):
  if not self.safe(True):return
  try:
   n=int(self.headers.get('Content-Length','0'))
   if self.path=='/api/ai/run':
    import intelligence_gateway as ai
    if not self.server.password or not ai.config()['enabled']:return self.error(403,'AI Gateway disabled or authentication required')
    if not 0<n<=ai.MAX_BODY or self.headers.get_content_type()!='application/json':return self.error(413,'Invalid AI request size/type')
    raw=self.rfile.read(n)
    try:
     if len(raw)!=n:raise ValueError('incomplete request')
     x=json.loads(raw,parse_constant=lambda _: (_ for _ in ()).throw(ValueError('nonfinite')))
     ai.validate(x)
    except Exception:return self.error(400,'Invalid AI request or model not allowed')
    try:return self.send(200,js(ai.run(x)).encode())
    except Exception:return self.error(502,'Local model unavailable or invalid response')
   if urlsplit(self.path).path=='/api/documents/blob':
    h=parse_qs(urlsplit(self.path).query).get('hash',[''])[0]
    if not doc_hash(h) or not 0<=n<=DOC_MAX or self.headers.get_content_type()!='application/octet-stream':return self.error(400,'Invalid binary upload')
    raw=self.rfile.read(n)
    if len(raw)!=n or hashlib.sha256(raw).hexdigest()!=h:return self.error(400,'Hash mismatch')
    with closing(connect()) as db:
     wanted=doc_versions(read(db))
     if wanted.get(h)!=n:return self.error(409,'Synchronize document metadata first')
     # Ensure schema exists for audit even after database migration.
     db.executescript(SCHEMA)
     try:created=doc_put(db,h,raw)
     except OverflowError:return self.error(413,'Document storage quota reached')
    return self.send(200,js({'hash':h,'created':created}).encode())
   if not 0<n<=50*1024*1024:return self.error(413,'Invalid size')
   raw=self.rfile.read(n)
   if len(raw)!=n:return self.error(400,'Incomplete request')
   if self.path in ('/api/sync','/api/sync/device','/api/sync/device/remove'):
    if self.headers.get_content_type()!='application/json':return self.error(415,'Invalid type')
    return self.delta_post(json.loads(raw))
   if self.path=='/api/workspace':
    if self.headers.get_content_type()!='application/json':return self.error(415,'Invalid type')
    request=json.loads(raw);s=validate(request['workspace']);base=request['baseRevision']
    with closing(connect()) as db:
     current=read(db);revision=current.get('revision',0) if current else None
     if base!=revision or (base is not None and type(base)!=int):return self.send(409,js({'error':'conflict','revision':revision}).encode())
     if current:backup(db)
     s['revision']=0 if revision is None else revision+1
     write(db,s)
    return self.send(200,js({'revision':s['revision']}).encode())
   if self.path=='/api/inspect':
    with tempfile.TemporaryDirectory() as d:
     p=pathlib.Path(d)/'import.sqlite';p.write_bytes(raw)
     with closing(sqlite3.connect(p.as_uri()+'?mode=ro',uri=True)) as db:
      db.execute('PRAGMA trusted_schema=OFF');s=read(db)
     if not s:raise ValueError('No workspace')
     return self.send(200,js(validate(s)).encode())
   return self.error(404,'Not found')
  except Exception as e:print('POST:',e,flush=True);return self.error(400,'Daten konnten nicht gespeichert oder gelesen werden')

 def delta_post(self,x):
  route=self.path
  if not isinstance(x,dict):raise ValueError('Invalid request')
  device=x.get('device');name=x.get('name','Gerät')
  if not isinstance(device,str) or str(uuid.UUID(device))!=device or not isinstance(name,str) or not 1<=len(name)<=80:raise ValueError('Invalid device')
  with closing(connect()) as db:
   db.executescript(SCHEMA);delta_sync.init(db);m=delta_sync.meta(db)
   if route=='/api/sync' and self.ops_sync(db,x,m,device,name):return
   current=read(db);rev=current['revision'] if current else None
   if route=='/api/sync/device/remove':
    if set(x)!={'device'}:raise ValueError('Invalid device removal')
    with db:db.execute('DELETE FROM forge_sync_devices WHERE id=?',(device,))
    return self.send(200,js({'ok':True}).encode())
   if route=='/api/sync/device':
    if set(x)!={'device','name'}:raise ValueError('Invalid device registration')
    with db:
     db.execute('INSERT INTO forge_sync_devices VALUES (?,?,?,NULL) ON CONFLICT(id) DO UPDATE SET name=excluded.name,stamp=excluded.stamp',(device,name,delta_sync.stamp()))
     db.execute('DELETE FROM forge_sync_devices WHERE id NOT IN (SELECT id FROM forge_sync_devices ORDER BY stamp DESC LIMIT 200)')
    return self.send(200,js({'ok':True}).encode())
   if set(x)!={'device','name','changeId','stream','token','baseRevision','patch'}:raise ValueError('Invalid delta request')
   answered,digest=self.sync_precheck(db,x,m,rev)
   if answered:return
   next_state=delta_sync.apply(current,x['patch']);validate(next_state)
   next_state['revision']=0 if rev is None else rev+1
   self.register_device(db,device,name)
   if current:backup(db)
   receipt=(x['changeId'],device,digest)
   token=write(db,next_state,actor='sync:'+device,receipt=receipt)
   return self.send(200,js({'revision':next_state['revision'],'token':token,'stream':m['stream'],'changeId':x['changeId'],'replayed':False}).encode())

 def sync_precheck(self,db,x,m,rev):
  """Replay and cursor checks shared by both sync writers.

  Returns (answered, digest). If answered, a response was sent and nothing may be written.
  """
  change=x['changeId'];assert isinstance(change,str) and str(uuid.UUID(change))==change,'Invalid change ID'
  digest=hashlib.sha256(delta_sync.encode(x).encode()).hexdigest()
  existing=db.execute('SELECT revision,token,device,digest FROM forge_sync_journal WHERE change_id=?',(change,)).fetchone()
  if existing:
   if existing[2:]!=(x['device'],digest):self.error(409,'Change ID already used with different content')
   else:self.send(200,js({'revision':existing[0],'token':existing[1],'stream':m['stream'],'changeId':change,'replayed':True}).encode())
   return True,digest
  if x['stream']!=m['stream'] or x['token']!=m['head'] or x['baseRevision']!=rev or (rev is not None and type(x['baseRevision'])!=int):
   self.send(409,js({'error':'conflict','revision':rev}).encode());return True,digest
  return False,digest

 def register_device(self,db,device,name):
  # Registration is metadata; the write receipt, revision, patch, audit and event rows commit together.
  with db:
   db.execute('INSERT INTO forge_sync_devices VALUES (?,?,?,NULL) ON CONFLICT(id) DO UPDATE SET name=excluded.name,stamp=excluded.stamp',(device,name,delta_sync.stamp()))
   db.execute('DELETE FROM forge_sync_devices WHERE id NOT IN (SELECT id FROM forge_sync_devices ORDER BY stamp DESC LIMIT 200)')

 def ops_sync(self,db,x,m,device,name):
  """Record-level sync without reading or validating the whole workspace.

  Only the touched records of the touched tables are loaded (see _plan_ops).
  SQLite integrity checks, replay and cursor checks, the automatic backup and
  the atomic commit stay unchanged. Returns True once a response was sent;
  False means nothing was written and the general path must decide.
  """
  if set(x)!={'device','name','changeId','stream','token','baseRevision','patch'}:return False
  plan=_plan_ops(db,x['patch'])
  if plan is None:return False
  # Every fallback lies above; from here on this path answers the request.
  integrity(db)
  rev=plan['meta']['revision']
  answered,digest=self.sync_precheck(db,x,m,rev)
  if answered:return True
  self.register_device(db,device,name)
  backup(db)
  receipt=(x['changeId'],device,digest);actor='sync:'+device
  token=_commit_ops(db,plan,actor,receipt)
  if token is None:
   # Metadata was rewritten with equivalent JSON meanwhile: normalize via the general writer.
   current=read(db)
   if current is None or current.get('revision')!=rev:raise ValueError('Workspace changed before sync commit')
   next_state=delta_sync.apply(current,x['patch']);validate(next_state);next_state['revision']=rev+1
   token=write(db,next_state,actor=actor,receipt=receipt)
  self.send(200,js({'revision':rev+1,'token':token,'stream':m['stream'],'changeId':x['changeId'],'replayed':False}).encode())
  return True

def certificates(ip):
 # A local private CA, then a leaf certificate with IP SAN. Keep keys on the Mac.
 tls=ROOT/'TLS';tls.mkdir(mode=0o700,exist_ok=True)
 ca=tls/'FORGE_CA.crt';key=tls/'FORGE_CA.key';cert=tls/'server.crt';serverkey=tls/'server.key'
 def run(*args):subprocess.run(['openssl',*map(str,args)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 if not ca.exists() or not key.exists():
  cfg=tls/'ca.cnf';cfg.write_text('[req]\ndistinguished_name=dn\nprompt=no\nx509_extensions=ca\n[dn]\nCN=FORGE Personal Root CA\n[ca]\nbasicConstraints=critical,CA:TRUE,pathlen:0\nkeyUsage=critical,keyCertSign,cRLSign\nsubjectKeyIdentifier=hash\n')
  run('req','-x509','-newkey','rsa:3072','-nodes','-sha256','-days','3650','-keyout',key,'-out',ca,'-config',cfg)
 # Regenerate leaf on each launch, preserving root trust; works if IP changes.
 csr=tls/'server.csr';ext=tls/'server.ext';ext.write_text(f'basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\nsubjectAltName=IP:{ip},IP:127.0.0.1,DNS:localhost\nauthorityKeyIdentifier=keyid,issuer\n')
 run('req','-new','-newkey','rsa:2048','-nodes','-keyout',serverkey,'-out',csr,'-subj','/CN=FORGE Local Server')
 run('x509','-req','-in',csr,'-CA',ca,'-CAkey',key,'-CAcreateserial','-out',cert,'-days','180','-sha256','-extfile',ext)
 for f in (key,serverkey):f.chmod(0o600)
 return ca,cert,serverkey

def main(argv=None):
 os.umask(0o077)
 p=argparse.ArgumentParser(description='FORGE Studio 1.0');p.add_argument('--lan',metavar='IP',help='Private IPv4 address of Mac, enable authenticated HTTPS');p.add_argument('--port',type=int,default=8765);p.add_argument('--no-browser',action='store_true');p.add_argument('--auth',action='store_true',help='Require password also on loopback');a=p.parse_args(argv)
 ip='127.0.0.1'
 if a.lan:
  addr=ipaddress.IPv4Address(a.lan)
  if not any(addr in ipaddress.IPv4Network(n) for n in ['10.0.0.0/8','172.16.0.0/12','192.168.0.0/16']):p.error('--lan requires private LAN IPv4 address')
  ip=str(addr)
 with closing(connect()) as db:db.executescript(SCHEMA)
 DB.chmod(0o600)
 # Bind only selected private IP in LAN mode, never all interfaces.
 server=HTTPServer((ip,a.port),SETTINGS.handler or Handler);server.scheme='http';server.password=None
 server.hosts={f'{ip}:{a.port}'}
 if a.lan:
  ca,cert,key=certificates(ip);ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);ctx.minimum_version=ssl.TLSVersion.TLSv1_2;ctx.load_cert_chain(cert,key);server.socket=ctx.wrap_socket(server.socket,server_side=True);server.scheme='https'
 else:server.hosts.add(f'localhost:{a.port}')
 if a.lan or a.auth or SETTINGS.require_auth:
  secret=ROOT/'FORGE_Passwort.txt'
  if not secret.exists():secret.write_text(secrets.token_urlsafe(24)+'\n')
  secret.chmod(0o600);server.password=secret.read_text().strip()
  if len(server.password)<16:raise ValueError('FORGE Passwortdatei ungültig')
  if a.lan:print('CA-Zertifikat (nur .crt übertragen):',ca,flush=True)
  print('Benutzer: forge · Passwortdatei:',secret,flush=True)
 url=f'{server.scheme}://{ip}:{a.port}/?mode=sqlite';print('FORGE:',url,'\nDatenbank:',DB,'\nBeenden: Ctrl+C',flush=True)
 if not a.no_browser and not a.lan:threading.Timer(.3,lambda:webbrowser.open(url)).start()
 try:server.serve_forever()
 except KeyboardInterrupt:pass
 finally:server.server_close()
if __name__=='__main__':main()

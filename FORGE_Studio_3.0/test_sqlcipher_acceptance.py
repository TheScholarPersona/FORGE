"""Opt-in acceptance test for actual SQLCipher; no production database access."""
import os,pathlib,tempfile
from contextlib import closing
import platform_hardening as h, FORGE_Server as core
with tempfile.TemporaryDirectory() as d:
 p=pathlib.Path(d);key=os.urandom(32)
 with closing(h.cipher_connect(p/'live',key,True)) as db:
  db.executescript(core.SCHEMA)
  s={'format':'forge-studio','version':1,'revision':0,'settings':{'theme':'dark'},'apps':[]};core.write(db,s)
  with closing(h.cipher_connect(p/'snapshot',key,True)) as dst:db.backup(dst);assert h.inspect_db(dst)['revision']==0
 for f in ('live','snapshot'):
  assert (p/f).read_bytes()[:16]!=b'SQLite format 3\x00'
  with closing(h.cipher_connect(p/f,key)) as db:assert h.inspect_db(db)['revision']==0
  try:h.cipher_connect(p/f,os.urandom(32))
  except Exception:pass
  else:raise AssertionError('wrong key accepted')
print('PASS real SQLCipher initialization, reopen, wrong key and encrypted snapshot')

"""Compare complete sync handler processing with/without the single-cell path.

The general path reads, patches and fully validates the whole workspace. The
single-cell path reads only the touched rows and checks the changed cell.
Both use the same large fixture and actual automatic SQLite backups.
HTTP transport/authentication and browser costs are excluded. All data is temporary.
"""
import argparse
import hashlib
import json
import pathlib
import platform
import sqlite3
import statistics
import tempfile
import time
import uuid
from unittest.mock import patch
import FORGE_Server as core
import delta_sync
from capacity_fixture import build_state
from platform_hardening import read_fast


def measure(folder, general, repeats):
    folder.mkdir()
    file = folder/'live.sqlite'
    expected = build_state()
    with sqlite3.connect(file) as db:
        core.write(db, expected)
        cursor = delta_sync.meta(db)
    handler = object.__new__(core.Handler)
    handler.path = '/api/sync'
    sent = []
    handler.send = lambda code, body, *a, **kw: sent.append((code, json.loads(body)))
    samples = []
    for revision in range(1, repeats+1):
        stamp = '2026-11-29T00:00:'+str(revision).zfill(2)+'Z'
        value = 'Cell change '+str(revision)
        operations = [dict(op='set', path=['apps',0,'tables',0,'records',24999,'values','f0'], value=value),
            dict(op='set', path=['apps',0,'tables',0,'records',24999,'updatedAt'], value=stamp),
            dict(op='set', path=['updatedAt'], value=stamp), dict(op='set', path=['revision'], value=revision)]
        request = dict(device='12345678-1234-4234-8234-123456789abc', name='Benchmark',
            changeId=str(uuid.uuid4()), stream=cursor['stream'], token=cursor['head'],
            baseRevision=revision-1, patch=operations)
        times = {'read_calls':0}
        def timed(name, fn):
            def wrapped(*a, **kw):
                started = time.perf_counter()
                if name == 'read_ms':
                    times['read_calls'] += 1
                try:
                    return fn(*a, **kw)
                finally:
                    times[name] = times.get(name, 0)+(time.perf_counter()-started)*1000
            return wrapped
        plan = (lambda *a, **kw:None) if general else core._cell_plan
        with patch.object(core, 'ROOT', folder), patch.object(core, 'DB', file), \
             patch.object(core, 'read', timed('read_ms', read_fast)), \
             patch.object(core, 'validate', timed('validation_ms', core.validate)), \
             patch.object(core, 'backup', timed('backup_ms', core.backup)), \
             patch.object(delta_sync, 'apply', timed('apply_ms', delta_sync.apply)), \
             patch.object(core, 'write', timed('general_commit_ms', core.write)), \
             patch.object(core, 'integrity', timed('integrity_ms', core.integrity)), \
             patch.object(core, '_cell_plan', plan), \
             patch.object(core, '_cell_context', timed('cell_context_ms', core._cell_context)), \
             patch.object(core, '_commit_cell', timed('cell_commit_ms', core._commit_cell)):
            started = time.perf_counter()
            sent.clear()
            handler.delta_post(request)
            assert len(sent) == 1, sent
            status, receipt = sent[0]
            times['sync_handler_total_ms'] = (time.perf_counter()-started)*1000
        assert status == 200 and receipt['revision'] == revision, (status, receipt)
        cursor['head'] = receipt['token']
        expected['revision'] = revision
        expected['updatedAt'] = stamp
        record = expected['apps'][0]['tables'][0]['records'][-1]
        record['values']['f0'], record['updatedAt'] = value, stamp
        with sqlite3.connect(file) as db:
            assert read_fast(db) == expected
        assert times['read_calls'] == (2 if general else 0), times
        samples.append(times)
    assert len(list((folder/'Backups').glob('*.sqlite'))) == repeats
    with sqlite3.connect(sorted((folder/'Backups').glob('*.sqlite'))[-1]) as backup:
        assert read_fast(backup)['revision'] == repeats-1
    return {key:round(statistics.median(row[key] for row in samples), 2) for key in samples[0]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=pathlib.Path)
    parser.add_argument('--repeats', type=int, default=3)
    args = parser.parse_args()
    if not 1 <= args.repeats <= 20:
        parser.error('--repeats must be between 1 and 20')
    with tempfile.TemporaryDirectory() as folder:
        result = dict(records=25000, notes=1000, repeats=args.repeats,
            python=platform.python_version(), sqlite=sqlite3.sqlite_version,
            server_sha256=hashlib.sha256(pathlib.Path(core.__file__).read_bytes()).hexdigest(),
            includes='sync handler, SQLite automatic backup; general path with full read and validation; excludes HTTP/browser',
            general=measure(pathlib.Path(folder)/'general', True, args.repeats),
            single_cell=measure(pathlib.Path(folder)/'single_cell', False, args.repeats))
    if args.report:
        args.report.write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()

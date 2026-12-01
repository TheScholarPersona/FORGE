"""Sync handler time for common record operations: general writer versus record-level path.

Large fixture (25,000 records, 1,000 notes), actual automatic SQLite backups,
temporary data only. Excludes HTTP transport, authentication and browser.
"""
import argparse
import copy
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

STAMP = '2026-12-01T10:00:00Z'


def scenarios():
    def cells(state, count):
        records = state['apps'][0]['tables'][0]['records']
        for i in range(count):
            records[-1-i*97]['values']['f1'] = 'changed %d' % i
            records[-1-i*97]['updatedAt'] = STAMP
    def insert(state):
        state['apps'][0]['tables'][0]['records'].append({'id': 'new-record', 'updatedAt': STAMP, 'values': {'f0': 'neu'}})
    def delete(state):
        state['apps'][0]['tables'][0]['records'].pop(12500)
    def insert_front(state):
        state['apps'][0]['tables'][0]['records'].insert(0, {'id': 'first-record', 'values': {'f0': 'vorne'}})
    return {'one_cell': lambda s: cells(s, 1), 'ten_cells': lambda s: cells(s, 10), 'insert_at_end': insert,
            'delete_in_middle': delete, 'insert_at_start': insert_front}


def measure(folder, edit, general, repeats):
    folder.mkdir()
    file = folder/'live.sqlite'
    with sqlite3.connect(file) as db:
        core.write(db, build_state())
    handler = object.__new__(core.Handler)
    handler.path = '/api/sync'
    sent = []
    handler.send = lambda code, body, *a, **kw: sent.append((code, json.loads(body)))
    samples = []
    for _ in range(repeats):
        with sqlite3.connect(file) as db:
            base = read_fast(db)
            cursor = delta_sync.meta(db)
        target = copy.deepcopy(base)
        target['updatedAt'] = STAMP
        edit(target)
        # Undo the previous run's edit so every repetition performs the same change.
        if 'new-record' in {r['id'] for r in base['apps'][0]['tables'][0]['records']} or len(base['apps'][0]['tables'][0]['records']) != 25000:
            raise RuntimeError('fixture drift')
        request = dict(device=str(uuid.UUID(int=1)), name='Benchmark', changeId=str(uuid.uuid4()),
                       stream=cursor['stream'], token=cursor['head'], baseRevision=base['revision'],
                       patch=delta_sync.diff(base, target))
        sent.clear()
        plan = (lambda *a, **kw: None) if general else core._plan_ops
        with patch.object(core, 'ROOT', folder), patch.object(core, 'DB', file), \
             patch.object(core, 'read', read_fast), patch.object(core, '_plan_ops', plan):
            started = time.perf_counter()
            handler.delta_post(request)
            samples.append((time.perf_counter()-started)*1000)
        assert len(sent) == 1 and sent[0][0] == 200, sent
        expected = copy.deepcopy(target)
        expected['revision'] = base['revision']+1
        with sqlite3.connect(file) as db:
            assert read_fast(db) == expected
            restore = read_fast(db)
        # Put the original records back with the general writer (not measured).
        restore['apps'][0]['tables'][0]['records'] = base['apps'][0]['tables'][0]['records']
        restore['revision'] += 1
        with sqlite3.connect(file) as db:
            core.write(db, restore)
    return round(statistics.median(samples), 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=pathlib.Path)
    parser.add_argument('--repeats', type=int, default=3)
    args = parser.parse_args()
    result = dict(records=25000, notes=1000, repeats=args.repeats, python=platform.python_version(),
                  sqlite=sqlite3.sqlite_version, unit='ms, median sync handler time incl. automatic SQLite backup',
                  includes='excludes HTTP/authentication/browser', scenarios={})
    with tempfile.TemporaryDirectory() as folder:
        for name, edit in scenarios().items():
            result['scenarios'][name] = {
                'general': measure(pathlib.Path(folder)/(name+'-general'), edit, True, args.repeats),
                'record_level': measure(pathlib.Path(folder)/(name+'-record'), edit, False, args.repeats)}
            print(name, result['scenarios'][name], flush=True)
    if args.report:
        args.report.write_text(json.dumps(result, indent=2)+'\n')


if __name__ == '__main__':
    main()

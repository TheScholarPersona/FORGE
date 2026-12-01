"""Measure GET /api/sync pulls on the large fixture: full read versus metadata/journal only.

Uses temporary data only. Excludes HTTP transport and authentication.
"""
import argparse
import json
import pathlib
import platform
import sqlite3
import statistics
import tempfile
import time

import FORGE_Server as core
import delta_sync
from capacity_fixture import build_state
from platform_hardening import read_fast


def median_ms(fn, repeats):
    samples = []
    for _ in range(repeats):
        started = time.perf_counter()
        result = fn()
        samples.append((time.perf_counter()-started)*1000)
    return round(statistics.median(samples), 2), result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=pathlib.Path)
    parser.add_argument('--repeats', type=int, default=5)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        file = pathlib.Path(folder)/'live.sqlite'
        with sqlite3.connect(file) as db:
            state = build_state()
            core.write(db, state)
            behind = dict(delta_sync.meta(db), revision=state['revision'])
            state['revision'] += 1
            state['apps'][0]['tables'][0]['records'][-1]['values']['f0'] = 'changed'
            core.write(db, state)
            current = dict(delta_sync.meta(db), revision=state['revision'])
        db = sqlite3.connect(file)
        result = dict(records=25000, notes=1000, repeats=args.repeats, python=platform.python_version(),
                      sqlite=sqlite3.sqlite_version, includes='pull processing only; excludes HTTP/authentication')
        for name, c in (('up_to_date', current), ('one_revision_behind', behind)):
            full, expected = median_ms(lambda: delta_sync.pull(db, read_fast(db), c['stream'], c['head'], c['revision']), args.repeats)
            light, actual = median_ms(lambda: core.pull_light(db, c['stream'], c['head'], c['revision']), args.repeats)
            assert actual == expected, name
            result[name] = {'full_read_ms': full, 'metadata_journal_ms': light, 'changes': len(actual['changes'])}
        db.close()
    if args.report:
        args.report.write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()

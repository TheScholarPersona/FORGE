"""Disposable single-cell write benchmark; optional comparison with an old server file.

python3 benchmark_storage.py --baseline /path/to/original/FORGE_Server.py
No application database or backups are opened. Timings exclude HTTP and backup.
"""
import argparse
import copy
import importlib.util
import json
import pathlib
import sqlite3
import statistics
import tempfile
import time

import FORGE_Server as current
from platform_hardening import read_fast


def measure(module, count, repeats):
    state = {'format': 'forge-studio', 'version': 1, 'revision': 0,
             'settings': {'theme': 'dark'}, 'apps': [
                 {'id': 'a', 'name': 'Benchmark', 'tables': [
                     {'id': 't', 'name': 'Rows',
                      'fields': [{'id': 'f' + str(i), 'name': 'Field ' + str(i), 'type': 'text'}
                                 for i in range(10)],
                      'records': [{'id': 'r' + str(j),
                                   'values': {'f' + str(i): 'Example value ' + str(j) for i in range(10)}}
                                  for j in range(count)]}]}]}
    # Both versions use the hardened launcher reader for a fair comparison.
    module.read = read_fast
    timings, changes = [], []
    with tempfile.TemporaryDirectory() as folder:
        with sqlite3.connect(str(pathlib.Path(folder) / 'benchmark.sqlite')) as db:
            module.write(db, state)
            for revision in range(1, repeats + 1):
                target = copy.deepcopy(state)
                target['revision'] = revision
                target['apps'][0]['tables'][0]['records'][0]['values']['f0'] = str(revision)
                before = db.total_changes
                start = time.perf_counter()
                module.write(db, target)
                timings.append((time.perf_counter() - start) * 1000)
                changes.append(db.total_changes - before)
                assert module.read(db) == target
                state = target
    return {'records': count, 'cells': count * 10,
            'median_write_ms': round(statistics.median(timings), 2),
            'median_sqlite_changes': statistics.median(changes)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline', type=pathlib.Path)
    parser.add_argument('--repeats', type=int, default=3)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error('--repeats must be positive')
    versions = [('incremental', current)]
    if args.baseline:
        spec = importlib.util.spec_from_file_location('forge_baseline', args.baseline)
        baseline = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(baseline)
        versions.insert(0, ('baseline', baseline))
    for count in (100, 1000, 10000):
        for name, module in versions:
            print(json.dumps({'version': name, **measure(module, count, args.repeats)}), flush=True)


if __name__ == '__main__':
    main()

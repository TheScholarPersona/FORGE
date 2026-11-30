"""Profile the large fixture without modifying application data or production code."""
import argparse
import copy
import cProfile
import io
import importlib.util
import hashlib
import json
import pathlib
import platform
import pstats
import secrets
import sqlite3
import statistics
import tempfile
import time
from unittest.mock import patch

import FORGE_Server as core
import delta_sync
import platform_hardening as hard
from capacity_fixture import build_state


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=pathlib.Path)
    parser.add_argument('--repeats', type=int, default=3)
    parser.add_argument('--encrypted-recovery', action='store_true')
    parser.add_argument('--delta-baseline', type=pathlib.Path,
                        help='Use diff() from an original delta_sync.py for comparison')
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error('--repeats must be positive')
    delta_source = pathlib.Path(delta_sync.__file__)
    if args.delta_baseline:
        spec = importlib.util.spec_from_file_location('delta_baseline', args.delta_baseline)
        baseline = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(baseline)
        delta_sync.diff = baseline.diff
        delta_source = args.delta_baseline
    samples = []
    with tempfile.TemporaryDirectory() as folder:
        folder = pathlib.Path(folder)
        core.read = hard.read_fast
        state = build_state()
        with sqlite3.connect(str(folder/'live.sqlite')) as db:
            core.write(db, state)
            for revision in range(1, args.repeats+1):
                target = copy.deepcopy(state)
                target['revision'] = revision
                target['apps'][0]['tables'][0]['records'][-1]['values']['f0'] = 'Änderung '+str(revision)
                target['mind']['notes'][-1]['title'] = 'Änderung '+str(revision)
                times = {}
                def timed(name, fn):
                    def wrapped(*a, **kw):
                        start = time.perf_counter()
                        try:
                            return fn(*a, **kw)
                        finally:
                            times[name] = times.get(name, 0)+(time.perf_counter()-start)*1000
                    return wrapped
                started = time.perf_counter()
                core.validate(target)
                times['validation_ms'] = (time.perf_counter()-started)*1000
                with patch.object(core, 'read', timed('read_ms', core.read)), \
                     patch.object(core, 'write_workspace_rows', timed('row_compare_and_write_ms', core.write_workspace_rows)), \
                     patch.object(core, 'append_events', timed('event_compare_ms', core.append_events)), \
                     patch.object(core, 'audit_event', timed('audit_ms', core.audit_event)), \
                     patch.object(delta_sync, 'append', timed('delta_journal_ms', delta_sync.append)):
                    started = time.perf_counter()
                    core.write(db, target)
                    times['write_total_ms'] = (time.perf_counter()-started)*1000
                assert hard.read_fast(db) == target
                samples.append(times)
                state = target
            # Separate profiled run: timings above do not include cProfile overhead.
            target = copy.deepcopy(state)
            target['revision'] += 1
            target['mind']['notes'][-1]['title'] = 'Profiling'
            target['apps'][0]['tables'][0]['records'][-1]['values']['f0'] = 'Profiling'
            profiler = cProfile.Profile()
            profiler.runcall(core.write, db, target)
            stream = io.StringIO()
            pstats.Stats(profiler, stream=stream).sort_stats('cumulative').print_stats(18)
            recovery = {'status': 'NOT RUN'}
            if args.encrypted_recovery:
                started = time.perf_counter()
                raw = hard.plain_snapshot(db)
                key = secrets.token_bytes(32)
                sealed = hard.seal(raw, key)
                unsealed = hard.unseal(sealed, key)
                assert unsealed == raw
                report = hard.restore_bytes(unsealed, folder/'restored.sqlite')
                with sqlite3.connect(str(folder/'restored.sqlite')) as restored:
                    assert hard.read_fast(restored) == target
                try:
                    hard.unseal(sealed, secrets.token_bytes(32))
                except Exception:
                    pass
                else:
                    raise AssertionError('Wrong backup key accepted')
                recovery = dict(status='PASS', elapsed_ms=round((time.perf_counter()-started)*1000, 2),
                    encrypted_bytes=len(sealed), journal_reset=report['restored']['journal']==0)
        result = dict(python=platform.python_version(), sqlite=sqlite3.sqlite_version,
            delta_sha256=hashlib.sha256(delta_source.read_bytes()).hexdigest(),
            delta_mode='baseline' if args.delta_baseline else 'current',
            records=25000, notes=1000, repeats=args.repeats,
            median_ms={k: round(statistics.median(s[k] for s in samples), 2) for k in samples[0]},
            encrypted_recovery=recovery, cumulative_profile=stream.getvalue())
        if args.report:
            args.report.write_text(json.dumps(result, indent=2)+'\n')
        print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()

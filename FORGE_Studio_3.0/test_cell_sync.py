"""Single-cell sync persistence versus the general writer, on real SQLite."""
import copy
import json
import pathlib
import sqlite3
import tempfile
import unittest
import uuid
from unittest.mock import patch

import FORGE_Server as core
import delta_sync as delta
from platform_hardening import read_fast
from test_incremental_storage import workspace


class CellSyncTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.file = pathlib.Path(self.folder.name)/'live.sqlite'
        self.state = workspace()
        with sqlite3.connect(self.file) as db:
            core.write(db, self.state)
            meta = delta.meta(db)
        self.request = dict(device=str(uuid.uuid4()), name='Cell client', changeId=str(uuid.uuid4()),
            stream=meta['stream'], token=meta['head'], baseRevision=0,
            patch=[dict(op='set', path=['apps',0,'tables',0,'records',0,'values','f'], value='changed')])

    def execute(self, request=None, general=False, backup_effect=None):
        """Run the sync handler; general=True disables both single-cell writers."""
        handler = object.__new__(core.Handler)
        handler.path = '/api/sync'
        # Like the real server, send() returns None; exactly one response is allowed.
        sent = []
        handler.send = lambda code, body, *a, **kw: sent.append((code, json.loads(body)))
        handler.error = lambda code, message: sent.append((code, {'error': message}))
        with patch.object(core, 'DB', self.file), patch.object(core, 'read', wraps=read_fast) as reads, \
             patch.object(core, 'validate', wraps=core.validate) as validations, \
             patch.object(core, 'backup', side_effect=backup_effect) as backup, \
             patch.object(core, 'write', wraps=core.write) as writes:
            if general:
                with patch.object(core, '_cell_plan', return_value=None):
                    returned = handler.delta_post(copy.deepcopy(request or self.request))
            else:
                returned = handler.delta_post(copy.deepcopy(request or self.request))
            self.assertIsNone(returned)
            self.assertEqual(len(sent), 1, sent)
            result = sent[0]
            self.validations = validations.call_count
            return result, reads.call_count, writes.call_count, backup.call_count

    def domain(self):
        with sqlite3.connect(self.file) as db:
            return dict(workspace=delta.encode(read_fast(db)),
                events=db.execute('SELECT revision,kind,table_id,record_id FROM forge_events ORDER BY seq').fetchall(),
                audit=db.execute('SELECT actor,kind,revision,detail FROM forge_audit ORDER BY seq').fetchall(),
                journal=db.execute('SELECT revision,previous,patch,change_id,device,digest FROM forge_sync_journal ORDER BY revision').fetchall())

    def test_fast_path_reads_no_workspace_and_preserves_backup(self):
        response, reads, writes, backups = self.execute()
        self.assertEqual(response[0], 200)
        self.assertEqual((reads, writes, backups, self.validations), (0, 0, 1, 0))
        with sqlite3.connect(self.file) as db:
            self.assertEqual(db.execute("SELECT value_json FROM forge_values WHERE record_id='r' AND field_id='f'").fetchone()[0], '"changed"')
            self.assertEqual(db.execute('SELECT revision FROM forge_sync_devices').fetchone()[0], 1)

    def test_exact_domain_and_canonical_journal_match_general_writer(self):
        for value in ('changed', 'first', None, False, True, 1, 1.0, 0.0, -0.0):
            for timestamps in (False, True):
                with self.subTest(value=value, timestamps=timestamps):
                    # Restore the same initial file for both paths, preserving stream/head.
                    initial = pathlib.Path(self.folder.name)/'initial.sqlite'
                    if not initial.exists():
                        with sqlite3.connect(self.file) as src, sqlite3.connect(initial) as dst:
                            src.backup(dst)
                    request = copy.deepcopy(self.request)
                    request['patch'][0]['value'] = value
                    if timestamps:
                        request['patch'] += [
                            dict(op='set', path=['apps',0,'tables',0,'records',0,'updatedAt'], value='2026-11-29'),
                            dict(op='set', path=['updatedAt'], value='2026-11-29'),
                            dict(op='set', path=['revision'], value=999)]
                    results = []
                    for general in (False, True):
                        with sqlite3.connect(initial) as src, sqlite3.connect(self.file) as dst:
                            src.backup(dst)
                        response, reads, writes, _ = self.execute(request, general)
                        self.assertEqual(response[0], 200)
                        self.assertEqual(writes, int(general))
                        results.append(self.domain())
                    self.assertEqual(results[0], results[1])

    def test_missing_cell_and_noop(self):
        request = copy.deepcopy(self.request)
        request['patch'][0]['path'][-2:] = ['values','g']
        request['patch'][0]['value'] = 1  # Existing value: no event, revision still committed.
        self.execute(request)
        self.assertEqual(self.domain()['events'], [])
        with sqlite3.connect(self.file) as db:
            self.assertEqual(json.loads(db.execute('SELECT patch FROM forge_sync_journal WHERE revision=1').fetchone()[0]),
                             [dict(op='set', path=['revision'], value=1)])

    def test_existing_stamps_missing_cell_and_unordered_operations(self):
        current = copy.deepcopy(self.state)
        current['revision'] = 1
        current['updatedAt'] = 'old-root'
        record = current['apps'][0]['tables'][0]['records'][0]
        record['updatedAt'] = 'old-record'
        del record['values']['f']
        with sqlite3.connect(self.file) as db:
            core.write(db, current)
        self.setUpFreshRequest()
        request = copy.deepcopy(self.request)
        request['patch'] = [
            dict(op='set', path=['revision'], value=17),
            dict(op='set', path=['updatedAt'], value='new-root'),
            dict(op='set', path=['apps',0,'tables',0,'records',0,'updatedAt'], value='new-record'),
            *request['patch']]
        expected = delta.apply(current, request['patch'])
        expected['revision'] = 2
        self.assertEqual(self.execute(request)[2], 0)
        with sqlite3.connect(self.file) as db:
            self.assertEqual(delta.encode(read_fast(db)), delta.encode(expected))
            actual = json.loads(db.execute('SELECT patch FROM forge_sync_journal WHERE revision=2').fetchone()[0])
            self.assertEqual(delta.encode(actual), delta.encode(delta.diff(current, expected)))

    def test_stale_commit_guard_is_atomic(self):
        target = delta.apply(self.state, self.request['patch'])
        target['revision'] = 1
        with sqlite3.connect(self.file) as db:
            replacement = copy.deepcopy(self.state)
            replacement['revision'] = 1
            replacement['apps'][0]['name'] = 'Other writer'
            core.write(db, replacement)
            with self.assertRaises(ValueError):
                core._write_cell_delta(db, self.state, target, self.request['patch'], 'test', None)
            self.assertEqual(read_fast(db), replacement)

    def test_formula_and_leadership_use_general_path(self):
        protected = copy.deepcopy(self.state)
        protected['apps'][0]['id'] = 'forge:leadership:v1'
        protected['revision'] = 1
        with sqlite3.connect(self.file) as db:
            core.write(db, protected)
        self.setUpFreshRequest()
        self.assertEqual(self.execute()[2], 1)
        # Stored formula values remain rejected by full validation, before any writer.
        with sqlite3.connect(self.file) as db:
            bad = read_fast(db)
            bad['apps'][0]['id'] = 'a'
            bad['revision'] += 1
            field = bad['apps'][0]['tables'][0]['fields'][0]
            field.update(type='formula', resultType='number', expression='1')
            for row in bad['apps'][0]['tables'][0]['records']:
                row['values'].pop('f', None)
            core.write(db, bad)
        self.setUpFreshRequest()
        before = self.domain()
        with self.assertRaises((ValueError, AssertionError)):
            self.execute()
        self.assertEqual(self.domain(), before)

    def test_fallback_for_multi_cell_structural_and_other_record_stamp(self):
        variants = [
            [dict(op='set', path=['apps',0,'tables',0,'records',0,'values'], value={'f':'whole'})],
            [*self.request['patch'], dict(op='set', path=['apps',0,'tables',0,'records',0,'values','g'], value=2)],
            [*self.request['patch'], dict(op='set', path=['apps',0,'tables',0,'records',1,'updatedAt'], value='2026-11-29')]]
        for operations in variants:
            with self.subTest(operations=operations):
                self.setUpFreshRequest()
                request = copy.deepcopy(self.request)
                request['patch'] = operations
                self.assertEqual(self.execute(request)[2], 1)

    def setUpFreshRequest(self):
        with sqlite3.connect(self.file) as db:
            state = read_fast(db)
            meta = delta.meta(db)
        self.request.update(changeId=str(uuid.uuid4()), baseRevision=state['revision'],
                            stream=meta['stream'], token=meta['head'])

    def test_idempotence_conflict_and_invalid_requests(self):
        first = self.execute()[0]
        again = self.execute()[0]
        self.assertTrue(again[1]['replayed'])
        self.assertEqual(again[1]['token'], first[1]['token'])
        changed = copy.deepcopy(self.request)
        changed['patch'][0]['value'] = 'different'
        self.assertEqual(self.execute(changed)[0][0], 409)
        changed['changeId'] = str(uuid.uuid4())
        self.assertEqual(self.execute(changed)[0][0], 409)

    def test_trigger_failures_roll_back_domain_and_device_revision(self):
        for table, operation, condition in [
            ('forge_meta','UPDATE',''), ('forge_values','INSERT',''),
            ('forge_records','UPDATE',''), ('forge_events','INSERT',''),
            ('forge_audit','INSERT',''), ('forge_sync_journal','INSERT',''),
            ('forge_sync_devices','UPDATE','WHEN NEW.revision IS NOT OLD.revision')]:
            with self.subTest(table=table):
                before = self.domain()
                request = copy.deepcopy(self.request)
                request['patch'].append(dict(op='set', path=['apps',0,'tables',0,'records',0,'updatedAt'], value='2026-11-29'))
                with sqlite3.connect(self.file) as db:
                    db.execute('CREATE TRIGGER fail_cell BEFORE '+operation+' ON '+table+' '+condition+
                               " BEGIN SELECT RAISE(ABORT,'test failure'); END")
                with self.assertRaises(sqlite3.IntegrityError):
                    self.execute(request)
                self.assertEqual(self.domain(), before)
                with sqlite3.connect(self.file) as db:
                    db.execute('DROP TRIGGER fail_cell')
                    self.assertFalse(db.execute('SELECT 1 FROM forge_sync_devices WHERE revision IS NOT NULL').fetchone())

    def test_noncanonical_legacy_metadata_falls_back(self):
        with sqlite3.connect(self.file) as db:
            raw = db.execute("SELECT value FROM forge_meta WHERE key='workspace'").fetchone()[0]
            db.execute("UPDATE forge_meta SET value=? WHERE key='workspace'", (json.dumps(json.loads(raw), indent=2),))
        self.assertEqual(self.execute()[2], 1)

    def test_bad_field_type_value_and_path_leave_state_unchanged(self):
        for path, value in [(['apps',True,'tables',0,'records',0,'values','f'],'bad'),
                            (['apps',0,'tables',0,'records',0,'values','missing'],'bad'),
                            (['apps',0,'tables',0,'records',0,'values','f'], {'nested':'bad'}),
                            (['apps',0,'tables',0,'records',0,'values','f'], float('nan'))]:
            before = self.domain()
            request = copy.deepcopy(self.request)
            request['patch'] = [dict(op='set', path=path, value=value)]
            with self.assertRaises((ValueError, AssertionError)):
                self.execute(request)
            self.assertEqual(self.domain(), before)


    def compare_with_general(self, state, operations):
        """Commit operations once per path from the same file; return both domains."""
        state = copy.deepcopy(state)
        with sqlite3.connect(self.file) as db:
            state['revision'] = read_fast(db)['revision']+1
            core.write(db, state)
        self.setUpFreshRequest()
        initial = pathlib.Path(self.folder.name)/'compare.sqlite'
        initial.unlink(missing_ok=True)
        with sqlite3.connect(self.file) as src, sqlite3.connect(initial) as dst:
            src.backup(dst)
        request = copy.deepcopy(self.request)
        request['patch'] = operations
        results = []
        for general in (False, True):
            with sqlite3.connect(initial) as src, sqlite3.connect(self.file) as dst:
                src.backup(dst)
            response, reads, writes, _ = self.execute(request, general)
            self.assertEqual(response[0], 200)
            self.assertEqual((reads, writes), (2, 1) if general else (0, 0))
            results.append(self.domain())
        return results

    def test_targeted_rows_match_general_writer_in_nested_positions(self):
        state = copy.deepcopy(self.state)
        state['apps'].append({'id': 'b', 'name': 'Second', 'tables': [
            {'id': 'v', 'name': 'Empty', 'fields': [], 'records': []},
            {'id': 'w', 'name': 'Wide', 'fields': [
                {'id': 'x', 'name': 'X', 'type': 'text'}, {'id': 'y', 'name': 'Y', 'type': 'boolean'}],
             'records': [{'id': 'w'+str(i), 'updatedAt': 'old', 'values': {'x': str(i)}} for i in range(4)]}]})
        for path in (['apps',1,'tables',1,'records',0,'values','x'], ['apps',1,'tables',1,'records',3,'values','y'],
                     ['apps',0,'tables',0,'records',1,'values','g']):
            with self.subTest(path=path):
                operations = [dict(op='set', path=path, value=True if path[-1] == 'y' else 7 if path[-1] == 'g' else 'new'),
                              dict(op='set', path=[*path[:6], 'updatedAt'], value='2026-12-01'),
                              dict(op='set', path=['updatedAt'], value='2026-12-01')]
                fast, general = self.compare_with_general(state, operations)
                self.assertEqual(fast, general)

    def test_irregular_positions_and_unknown_targets_use_general_path(self):
        with sqlite3.connect(self.file) as db:
            db.execute("UPDATE forge_records SET position=position*2+5 WHERE table_id='t'")
        request = copy.deepcopy(self.request)
        request['patch'][0]['path'][5] = 1
        response, reads, writes, _ = self.execute(request)
        self.assertEqual((response[0], reads, writes), (200, 1, 0))  # full read, existing tree-based cell writer
        with sqlite3.connect(self.file) as db:
            self.assertEqual(read_fast(db)['apps'][0]['tables'][0]['records'][1]['values']['f'], 'changed')
        for index in (1, 3, 5):
            with self.subTest(index=index):
                self.setUpFreshRequest()
                before = self.domain()
                request = copy.deepcopy(self.request)
                request['patch'][0]['path'][index] = 9
                with self.assertRaises(ValueError):
                    self.execute(request)
                self.assertEqual(self.domain(), before)

    def test_concurrent_commit_after_targeted_read_is_rejected(self):
        replacement = copy.deepcopy(self.state)
        replacement['revision'] = 1
        replacement['apps'][0]['tables'][0]['records'][0]['values']['f'] = 'other writer'
        def other_writer(db):
            core.write(db, replacement)
        with self.assertRaises(ValueError):
            self.execute(backup_effect=other_writer)
        with sqlite3.connect(self.file) as db:
            self.assertEqual(read_fast(db), replacement)
            self.assertIsNone(db.execute('SELECT change_id FROM forge_sync_journal WHERE revision=1').fetchone()[0])
            self.assertFalse(db.execute('SELECT 1 FROM forge_sync_devices WHERE revision IS NOT NULL').fetchone())

    def test_equivalent_metadata_rewrite_before_commit_uses_general_writer(self):
        def reformat(db):
            raw = db.execute("SELECT value FROM forge_meta WHERE key='workspace'").fetchone()[0]
            with db:
                db.execute("UPDATE forge_meta SET value=? WHERE key='workspace'", (json.dumps(json.loads(raw), indent=1),))
        response, reads, writes, _ = self.execute(backup_effect=reformat)
        self.assertEqual((response[0], writes), (200, 1))
        expected = delta.apply(self.state, self.request['patch'])
        expected['revision'] = 1
        with sqlite3.connect(self.file) as db:
            self.assertEqual(read_fast(db), expected)
            raw = db.execute("SELECT value FROM forge_meta WHERE key='workspace'").fetchone()[0]
            self.assertEqual(raw, core.js(json.loads(raw)))
            self.assertEqual(db.execute('SELECT revision FROM forge_sync_devices').fetchone()[0], 1)


if __name__ == '__main__':
    unittest.main()

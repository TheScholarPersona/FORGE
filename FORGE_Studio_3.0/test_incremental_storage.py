"""Real SQLite regression tests for incremental workspace persistence."""
import copy
import json
import sqlite3
import unittest

import FORGE_Server as core
import delta_sync
import platform_hardening


def workspace():
    return {'format': 'forge-studio', 'version': 1, 'revision': 0,
            'settings': {'theme': 'dark'}, 'apps': [
                {'id': 'a', 'name': 'App', 'tables': [
                    {'id': 't', 'name': 'Rows', 'fields': [
                        {'id': 'f', 'name': 'Title', 'type': 'text'},
                        {'id': 'g', 'name': 'Value', 'type': 'number'}],
                     'records': [{'id': 'r', 'values': {'f': 'first', 'g': 1}},
                                 {'id': 'q', 'values': {'f': 'second', 'g': None}}]},
                    {'id': 'u', 'name': 'Other', 'fields': [], 'records': []}]}]}


class IncrementalStorageTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.state = workspace()
        core.write(self.db, self.state)
        self.db.execute('CREATE TEMP TABLE writes(name TEXT, operation TEXT)')
        for table in ('apps', 'tables', 'fields', 'records', 'values'):
            for operation in ('INSERT', 'UPDATE', 'DELETE'):
                self.db.execute(
                    'CREATE TEMP TRIGGER watch_' + table + '_' + operation +
                    ' AFTER ' + operation + ' ON forge_' + table +
                    " BEGIN INSERT INTO writes VALUES ('" + table + "','" + operation + "'); END")

    def commit(self, target):
        target['revision'] = self.state['revision'] + 1
        core.validate(target)
        core.write(self.db, target)
        self.assertEqual(core.read(self.db), target)
        self.assertEqual(platform_hardening.read_fast(self.db), target)
        self.assertEqual(self.db.execute('PRAGMA foreign_key_check').fetchall(), [])
        patch = json.loads(self.db.execute(
            'SELECT patch FROM forge_sync_journal WHERE revision=?',
            (target['revision'],)).fetchone()[0])
        self.assertEqual(delta_sync.apply(self.state, patch), target)
        self.state = target

    def snapshot(self):
        names = [r[0] for r in self.db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        return {n: self.db.execute('SELECT * FROM ' + n + ' ORDER BY rowid').fetchall()
                for n in names}

    def test_single_cell_updates_only_one_cell(self):
        target = copy.deepcopy(self.state)
        target['apps'][0]['tables'][0]['records'][0]['values']['f'] = 'changed'
        self.commit(target)
        self.assertEqual(self.db.execute('SELECT * FROM writes').fetchall(), [('values', 'UPDATE')])
        self.assertEqual(self.db.execute('SELECT kind,record_id FROM forge_events').fetchall(),
                         [('record.updated', 'r')])

    def test_revision_only_does_not_touch_workspace_rows(self):
        self.commit(copy.deepcopy(self.state))
        self.assertEqual(self.db.execute('SELECT * FROM writes').fetchall(), [])

    def test_value_types_and_removed_cells(self):
        for value in (True, 1, 1.0, '1', None):
            target = copy.deepcopy(self.state)
            target['apps'][0]['tables'][0]['records'][0]['values']['g'] = value
            self.commit(target)
            raw = self.db.execute(
                "SELECT value_json FROM forge_values WHERE record_id='r' AND field_id='g'").fetchone()[0]
            self.assertEqual(raw, core.js(value))
        target = copy.deepcopy(self.state)
        del target['apps'][0]['tables'][0]['records'][0]['values']['g']
        self.commit(target)
        self.assertIsNone(self.db.execute(
            "SELECT 1 FROM forge_values WHERE record_id='r' AND field_id='g'").fetchone())

    def test_reorder_rename_add_delete_and_clear(self):
        target = copy.deepcopy(self.state)
        table = target['apps'][0]['tables'][0]
        table['fields'].reverse()
        table['records'].reverse()
        table['name'] = 'Renamed'
        table['records'].append({'id': 'new', 'values': {'f': 'added', 'g': 4}})
        self.commit(target)
        target = copy.deepcopy(self.state)
        table = target['apps'][0]['tables'][0]
        table['fields'] = [f for f in table['fields'] if f['id'] != 'g']
        table['records'] = table['records'][1:]
        for record in table['records']:
            record['values'].pop('g', None)
        self.commit(target)
        target = copy.deepcopy(self.state)
        target['apps'] = []
        self.commit(target)

    def test_move_table_to_new_app_then_remove_old_parent(self):
        target = copy.deepcopy(self.state)
        target['apps'] = [{'id': 'b', 'name': 'New', 'tables': target['apps'][0]['tables']}]
        self.commit(target)

    def test_move_fields_and_records_then_remove_old_table(self):
        target = copy.deepcopy(self.state)
        first, second = target['apps'][0]['tables']
        second['fields'], second['records'] = first['fields'], first['records']
        target['apps'][0]['tables'] = [second]
        self.commit(target)

    def test_failure_rolls_back_workspace_events_audit_and_journal(self):
        for table in ('forge_values', 'forge_sync_journal'):
            operation = 'UPDATE' if table == 'forge_values' else 'INSERT'
            self.db.execute('CREATE TEMP TRIGGER fail_write BEFORE ' + operation +
                            ' ON ' + table + " BEGIN SELECT RAISE(ABORT,'test failure'); END")
            self.db.commit()
            before = self.snapshot()
            target = copy.deepcopy(self.state)
            target['revision'] += 1
            target['apps'][0]['name'] = 'Must roll back'
            target['apps'][0]['tables'][0]['records'][0]['values']['f'] = 'Must roll back'
            with self.assertRaises(sqlite3.IntegrityError):
                core.write(self.db, target)
            self.assertEqual(self.snapshot(), before)
            self.assertEqual(self.db.execute('SELECT * FROM writes').fetchall(), [])
            self.db.execute('DROP TRIGGER fail_write')

    def test_duplicate_rows_are_rejected_without_data_loss(self):
        target = copy.deepcopy(self.state)
        target['apps'].append(copy.deepcopy(target['apps'][0]))
        before = self.snapshot()
        with self.assertRaises(ValueError):
            core.write(self.db, target)
        self.assertEqual(self.snapshot(), before)


if __name__ == '__main__':
    unittest.main()

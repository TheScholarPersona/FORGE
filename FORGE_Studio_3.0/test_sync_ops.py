"""Record-level sync path versus the general writer, on real SQLite.

Patches are produced like the client does: delta_sync.diff(base, edited copy).
Both paths must leave identical workspace, events, audit and canonical journal.
"""
import copy
import json
import pathlib
import random
import sqlite3
import tempfile
import unittest
import uuid
from unittest.mock import patch

import FORGE_Server as core
import delta_sync as delta
from platform_hardening import read_fast


def fixture():
    def rec(rid, **values):
        return {'id': rid, 'values': values}
    tasks = {'id': 'tasks', 'name': 'Aufgaben', 'fields': [
        {'id': 'title', 'name': 'Titel', 'type': 'text'},
        {'id': 'hours', 'name': 'Stunden', 'type': 'number'},
        {'id': 'state', 'name': 'Status', 'type': 'select', 'options': ['Offen', 'Erledigt']},
        {'id': 'project', 'name': 'Projekt', 'type': 'relation', 'target': 'projects'},
        {'id': 'double', 'name': 'Doppelt', 'type': 'formula', 'resultType': 'number', 'expression': '1'}],
        'records': [rec('t%d' % i, title='Aufgabe %d' % i, hours=i, state='Offen', project='p%d' % (i % 5)) for i in range(30)]}
    projects = {'id': 'projects', 'name': 'Projekte', 'fields': [{'id': 'name', 'name': 'Name', 'type': 'text'}],
                'records': [rec('p%d' % i, name='Projekt %d' % i) for i in range(8)]}
    notes = {'id': 'notes', 'name': 'Notizen', 'fields': [{'id': 'body', 'name': 'Text', 'type': 'long'}],
             'records': [rec('n%d' % i, body='Notiz %d' % i) for i in range(12)]}
    return {'format': 'forge-studio', 'version': 1, 'revision': 0, 'updatedAt': '2026-12-01T00:00:00Z',
            'settings': {'theme': 'dark'},
            'workflows': [{'id': 'w1', 'name': 'Projekt setzen', 'enabled': True, 'trigger': 'manual', 'op': 'always',
                           'action': 'set', 'tableId': 'tasks', 'target': 'tasks', 'conditionField': '',
                           'conditionValue': None, 'values': {'project': 'p7'}}],
            'apps': [{'id': 'work', 'name': 'Arbeit', 'tables': [tasks, projects]},
                     {'id': 'misc', 'name': 'Sonstiges', 'tables': [notes]}]}


SCALARS = ['neu', '', 'ä€😀', 0, 7, -3, 1.5, 0.0, -0.0, True, False, None]


def mutate(state, rng, steps):
    """Edit like the client UI: cells, stamps, removed cells, inserts, deletes with relation cleanup."""
    s = copy.deepcopy(state)
    tables = [(a, t) for a in s['apps'] for t in a['tables']]
    for _ in range(steps):
        a, t = rng.choice(tables)
        fields = [f['id'] for f in t['fields'] if f['type'] != 'formula']
        action = rng.choice(['cell', 'cell', 'cell', 'stamp', 'drop', 'insert', 'delete', 'root', 'extra'])
        if action in ('cell', 'stamp', 'drop', 'extra') and t['records']:
            r = rng.choice(t['records'])
            if action == 'cell':
                r['values'][rng.choice(fields)] = rng.choice(SCALARS)
            elif action == 'stamp':
                r['updatedAt'] = '2026-12-%02dT10:00:00Z' % rng.randint(1, 28)
            elif action == 'drop' and r['values']:
                del r['values'][rng.choice(sorted(r['values']))]
            elif action == 'extra':
                r['createdBy'] = rng.choice(['ui', 'import', 'node-red'])
        elif action == 'insert':
            new = {'id': 'x-'+uuid.UUID(int=rng.getrandbits(128)).hex[:12], 'updatedAt': '2026-12-01T12:00:00Z',
                   'values': {f: rng.choice(SCALARS) for f in fields if rng.random() < .7}}
            t['records'].insert(rng.randint(0, len(t['records'])), new)
        elif action == 'delete' and t['records']:
            victim = t['records'][rng.randrange(len(t['records']))]
            if victim['id'] == 'p7':  # referenced by workflow w1; covered by the rejection test
                continue
            t['records'].remove(victim)
            for _a, other in tables:  # like deleteRelations() in the client
                for f in other['fields']:
                    if f['type'] == 'relation' and f['target'] == t['id']:
                        for r in other['records']:
                            if r['values'].get(f['id']) == victim['id']:
                                r['values'][f['id']] = None
                                r['updatedAt'] = '2026-12-01T13:00:00Z'
        elif action == 'root':
            s['updatedAt'] = '2026-12-%02dT09:00:00Z' % rng.randint(1, 28)
    return s


class SyncOpsTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.file = pathlib.Path(self.folder.name)/'live.sqlite'
        self.initial = pathlib.Path(self.folder.name)/'initial.sqlite'
        self.base = fixture()
        core.validate(copy.deepcopy(self.base))
        with sqlite3.connect(self.file) as db:
            core.write(db, self.base)
        with sqlite3.connect(self.file) as src, sqlite3.connect(self.initial) as dst:
            src.backup(dst)

    def restore(self):
        with sqlite3.connect(self.initial) as src, sqlite3.connect(self.file) as dst:
            src.backup(dst)

    def request(self, operations):
        with sqlite3.connect(self.file) as db:
            m = delta.meta(db)
            revision = read_fast(db)['revision']
        return dict(device='12345678-1234-4234-8234-123456789abc', name='Test', changeId=str(uuid.uuid4()),
                    stream=m['stream'], token=m['head'], baseRevision=revision, patch=operations)

    def execute(self, request, general=False):
        handler = object.__new__(core.Handler)
        handler.path = '/api/sync'
        sent = []
        handler.send = lambda code, body, *a, **kw: sent.append((code, json.loads(body)))
        handler.error = lambda code, message: sent.append((code, {'error': message}))
        with patch.object(core, 'DB', self.file), patch.object(core, 'read', wraps=read_fast) as reads, \
             patch.object(core, 'backup'), patch.object(core, 'write', wraps=core.write) as writes:
            if general:
                with patch.object(core, '_plan_ops', return_value=None):
                    handler.delta_post(copy.deepcopy(request))
            else:
                handler.delta_post(copy.deepcopy(request))
        self.assertEqual(len(sent), 1, sent)
        return sent[0], reads.call_count, writes.call_count

    def domain(self):
        with sqlite3.connect(self.file) as db:
            return dict(workspace=delta.encode(read_fast(db)),
                        events=db.execute('SELECT revision,kind,table_id,record_id FROM forge_events ORDER BY seq').fetchall(),
                        audit=db.execute('SELECT actor,kind,revision,detail FROM forge_audit ORDER BY seq').fetchall(),
                        journal=db.execute('SELECT revision,previous,patch,change_id,device,digest FROM forge_sync_journal ORDER BY revision').fetchall(),
                        rows=db.execute('SELECT id,table_id,position,definition FROM forge_records ORDER BY id').fetchall())

    def compare(self, target, expect_targeted=True):
        """Send diff(base, target) through both paths from the same file; both domains must match."""
        operations = delta.diff(self.base, target)
        self.restore()
        request = self.request(operations)
        results = []
        for general in (False, True):
            self.restore()
            (code, body), reads, writes = self.execute(request, general)
            self.assertEqual(code, 200, body)
            if not general:
                self.assertEqual((reads, writes) == (0, 0), expect_targeted, (reads, writes, operations))
            results.append(self.domain())
        self.assertEqual(results[0], results[1])
        expected = copy.deepcopy(target)
        expected['revision'] = 1
        self.assertEqual(json.loads(results[0]['workspace']), expected)
        return operations

    def test_random_client_edits_match_general_writer(self):
        rng = random.Random(20261201)
        kinds = set()
        for case in range(120):
            with self.subTest(case=case):
                operations = self.compare(mutate(self.base, rng, rng.randint(1, 8)))
                kinds.update(op['op'] for op in operations)
        self.assertEqual(kinds, {'set', 'del', 'splice'})

    def test_insert_at_start_middle_end_and_delete_with_relation_cleanup(self):
        for index in (0, 15, 30):
            with self.subTest(index=index):
                target = copy.deepcopy(self.base)
                target['apps'][0]['tables'][0]['records'].insert(index, {'id': 'new', 'values': {'title': 'Neu'}})
                self.compare(target)
        target = copy.deepcopy(self.base)
        projects = target['apps'][0]['tables'][1]['records']
        projects.pop(2)
        for r in target['apps'][0]['tables'][0]['records']:
            if r['values'].get('project') == 'p2':
                r['values']['project'] = None
                r['updatedAt'] = 'now'
        self.compare(target)

    def test_insert_and_delete_far_apart_resend_unchanged_records(self):
        target = copy.deepcopy(self.base)
        records = target['apps'][0]['tables'][0]['records']
        del records[3]
        records[10]['values']['hours'] = 99
        records.insert(20, {'id': 'late', 'values': {}})
        operations = self.compare(target)
        splice = [op for op in operations if op['op'] == 'splice']
        self.assertTrue(splice and len(splice[0]['items']) > 1, operations)

    def test_rejected_batches_leave_state_unchanged(self):
        def inserted(**record):
            target = copy.deepcopy(self.base)
            target['apps'][1]['tables'][0]['records'].append(record)
            return target
        workflow_target = copy.deepcopy(self.base)
        workflow_target['apps'][0]['tables'][1]['records'].pop(7)  # p7 is used by workflow w1
        cases = {
            'record ID used by another table': inserted(id='t1', values={}),
            'record ID equal to a field ID': inserted(id='title', values={}),
            'reserved ID': inserted(id='__proto__', values={}),
            'unknown field': inserted(id='a', values={'nope': 1}),
            'nested value': inserted(id='b', values={'body': {'x': 1}}),
            'missing values': inserted(id='c'),
            'deleted record used by workflow': workflow_target,
        }
        formula = copy.deepcopy(self.base)
        formula['apps'][0]['tables'][0]['records'][0]['values']['double'] = 2
        cases['stored formula value'] = formula
        for name, target in cases.items():
            with self.subTest(name):
                self.restore()
                before = self.domain()
                request = self.request(delta.diff(self.base, target))
                with patch.object(core, '_commit_ops', side_effect=AssertionError('targeted commit')):
                    with self.assertRaises((ValueError, AssertionError, KeyError, TypeError)) as raised:
                        self.execute(request)
                self.assertNotEqual(str(raised.exception), 'targeted commit')
                self.assertEqual(self.domain(), before)

    def test_moves_protected_tables_and_schema_changes_use_general_path(self):
        moved = copy.deepcopy(self.base)
        record = moved['apps'][0]['tables'][1]['records'].pop(0)
        record['values'] = {'body': 'verschoben'}
        moved['apps'][1]['tables'][0]['records'].append(record)
        for r in moved['apps'][0]['tables'][0]['records']:
            if r['values'].get('project') == 'p0':
                r['values']['project'] = None
        reordered = copy.deepcopy(self.base)
        rows = reordered['apps'][1]['tables'][0]['records']
        rows.insert(0, rows.pop())
        schema = copy.deepcopy(self.base)
        schema['apps'][1]['tables'][0]['fields'].append({'id': 'tag', 'name': 'Tag', 'type': 'text'})
        renamed = copy.deepcopy(self.base)
        renamed['apps'][1]['name'] = 'Anders'
        for name, target in {'move between tables': moved, 'reorder': reordered, 'schema': schema, 'rename app': renamed}.items():
            with self.subTest(name):
                self.compare(target, expect_targeted=(name == 'reorder'))

    def test_leadership_records_use_general_path(self):
        protected = copy.deepcopy(self.base)
        protected['apps'][1]['id'] = 'forge:leadership:v1'
        protected['revision'] = 1
        with sqlite3.connect(self.file) as db:
            core.write(db, protected)
        target = copy.deepcopy(protected)
        target['apps'][1]['tables'][0]['records'][0]['values']['body'] = 'x'
        request = self.request(delta.diff(protected, target))
        (code, _), reads, writes = self.execute(request)
        self.assertEqual((code, writes), (200, 1))


if __name__ == '__main__':
    unittest.main()

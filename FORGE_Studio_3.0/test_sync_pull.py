"""GET /api/sync answers polls and journal deltas without reading the whole workspace."""
import json
import pathlib
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import FORGE_Server as core
import delta_sync as delta
from platform_hardening import read_fast
from test_incremental_storage import workspace


class SyncPullTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.file = pathlib.Path(self.folder.name)/'live.sqlite'
        self.db = sqlite3.connect(self.file)
        self.addCleanup(self.db.close)
        core.write(self.db, workspace())
        self.cursors = [self.cursor()]
        for revision in range(1, 4):  # three journalled revisions
            state = read_fast(self.db)
            state['revision'] = revision
            state['apps'][0]['tables'][0]['records'][0]['values']['f'] = 'v'+str(revision)
            core.write(self.db, state)
            self.cursors.append(self.cursor())

    def cursor(self):
        m = delta.meta(self.db)
        return dict(stream=m['stream'], token=m['head'], revision=read_fast(self.db)['revision'])

    def get(self, query):
        """Run the real GET handler; return (response, number of full workspace reads)."""
        handler = object.__new__(core.Handler)
        handler.path = '/api/sync'+query
        handler.headers = {'Host': 'test'}
        handler.server = type('Server', (), {'hosts': {'test'}, 'scheme': 'http', 'password': None})()
        sent = []
        handler.send = lambda code, body=b'', *a, **kw: sent.append((code, json.loads(body)))
        handler.error = lambda code, message: sent.append((code, message))
        with patch.object(core, 'DB', self.file), patch.object(core, 'read', wraps=read_fast) as reads:
            self.assertIsNone(handler.do_GET())
        self.assertEqual(len(sent), 1, sent)
        self.assertEqual(sent[0][0], 200)
        return sent[0][1], reads.call_count

    def expected(self, stream, token, revision):
        return json.loads(core.js(delta.pull(self.db, read_fast(self.db), stream, token, revision)))

    def query(self, stream, token, revision):
        return '?stream='+stream+'&token='+token+'&revision='+('' if revision is None else str(revision))

    def test_current_and_behind_clients_need_no_full_read(self):
        for behind, c in enumerate(reversed(self.cursors)):
            with self.subTest(behind=behind):
                response, reads = self.get(self.query(c['stream'], c['token'], c['revision']))
                self.assertEqual(reads, 0)
                self.assertEqual(response, self.expected(c['stream'], c['token'], c['revision']))
                self.assertEqual((response['kind'], len(response['changes'])), ('delta', behind))
                self.assertEqual(response['revision'], 3)
        # Applying the delta to the old state reproduces the current workspace.
        old = workspace()
        response, _ = self.get(self.query(self.cursors[0]['stream'], self.cursors[0]['token'], 0))
        for change in response['changes']:
            old = delta.apply(old, change['patch'])
        self.assertEqual(old, read_fast(self.db))

    def test_snapshot_cases_match_previous_behaviour(self):
        c = self.cursors[1]
        cases = {
            'first connection': ('', '', None),
            'other stream': ('00000000-0000-4000-8000-000000000000', c['token'], c['revision']),
            'wrong token': (c['stream'], 'unknown', c['revision']),
            'client ahead': (c['stream'], c['token'], 9),
            'non-numeric revision': (c['stream'], c['token'], None),
        }
        for name, (stream, token, revision) in cases.items():
            with self.subTest(name):
                response, reads = self.get(self.query(stream, token, revision))
                self.assertEqual(response, self.expected(stream, token, revision))
                self.assertEqual(response['kind'], 'snapshot')
                self.assertEqual(reads, 1)

    def test_journal_gap_falls_back_to_snapshot(self):
        self.db.execute('DELETE FROM forge_sync_journal WHERE revision=2')
        self.db.commit()
        c = self.cursors[0]
        response, reads = self.get(self.query(c['stream'], c['token'], c['revision']))
        self.assertEqual((response['kind'], reads), ('snapshot', 1))
        self.assertEqual(response, self.expected(c['stream'], c['token'], c['revision']))

    def test_empty_database_and_unusual_metadata(self):
        self.db.execute("DELETE FROM forge_meta WHERE key='workspace'")
        self.db.commit()
        m = delta.meta(self.db)
        response, reads = self.get(self.query(m['stream'], m['head'], None))
        self.assertEqual(response, {'protocol': 1, 'stream': m['stream'], 'token': m['head'], 'revision': None,
                                    'kind': 'delta', 'changes': []})
        self.assertEqual(reads, 0)
        # Metadata without an integer revision is left to the previous code path.
        self.db.execute("INSERT INTO forge_meta VALUES ('workspace', ?)", (json.dumps({'format': 'forge-studio', 'revision': '1'}),))
        self.db.commit()
        self.assertIsNone(core.pull_light(self.db, m['stream'], m['head'], None))

    def test_pull_light_leaves_no_open_transaction(self):
        c = self.cursors[-1]
        core.pull_light(self.db, c['stream'], c['token'], c['revision'])
        self.assertFalse(self.db.in_transaction)
        with patch.object(delta, 'pull_head', side_effect=RuntimeError('boom')):
            with self.assertRaises(RuntimeError):
                core.pull_light(self.db, c['stream'], c['token'], c['revision'])
        self.assertFalse(self.db.in_transaction)


if __name__ == '__main__':
    unittest.main()

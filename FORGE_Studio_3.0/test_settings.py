"""Server variants are selected by explicit Settings, not by replacing module functions."""
import json
import os
import pathlib
import secrets
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import FORGE_Server as core
import FORGE_Hardened as hardened
import FORGE_NodeRED as nodered
from capacity_fixture import build_state


def reference_read(db):
    """The original per-parent reader, kept here as an independent reference."""
    row = db.execute("SELECT value FROM forge_meta WHERE key='workspace'").fetchone()
    if not row:
        return None
    s = json.loads(row[0]); s['apps'] = []
    for aid, definition in db.execute('SELECT id,definition FROM forge_apps ORDER BY position'):
        a = json.loads(definition); a['tables'] = []; s['apps'].append(a)
        for tid, td in db.execute('SELECT id,definition FROM forge_tables WHERE app_id=? ORDER BY position', (aid,)).fetchall():
            t = json.loads(td); a['tables'].append(t)
            t['fields'] = [json.loads(f[0]) for f in db.execute('SELECT definition FROM forge_fields WHERE table_id=? ORDER BY position', (tid,))]
            t['records'] = []
            for rid, rd in db.execute('SELECT id,definition FROM forge_records WHERE table_id=? ORDER BY position', (tid,)).fetchall():
                r = json.loads(rd)
                r['values'] = {k: json.loads(v) for k, v in db.execute('SELECT field_id,value_json FROM forge_values WHERE record_id=?', (rid,))}
                t['records'].append(r)
    return s


class SettingsTests(unittest.TestCase):
    def setUp(self):
        self.previous = core.SETTINGS
        self.addCleanup(core.configure, self.previous)
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = pathlib.Path(self.folder.name)

    def key(self, name):
        path = self.root/name
        path.write_bytes(secrets.token_bytes(32))
        path.chmod(0o600)
        return str(path)

    def test_defaults_are_plain_sqlite_and_module_functions_delegate(self):
        s = core.Settings()
        self.assertIs(s.connect, core.sqlite_connect)
        self.assertIs(s.backup, core.sqlite_backup)
        self.assertEqual((s.handler, s.require_auth, s.database_encryption, s.backup_encryption), (None, False, 'none', 'none'))
        calls = []
        core.configure(core.Settings(connect=lambda: calls.append('connect') or 'db', backup=lambda db: calls.append(('backup', db))))
        self.assertEqual(core.connect(), 'db')
        core.backup('db')
        self.assertEqual(calls, ['connect', ('backup', 'db')])

    def test_invalid_settings_are_rejected_and_keep_the_active_ones(self):
        active = core.SETTINGS
        for bad in (None, core.Settings(connect=None), core.Settings(backup='x'), core.Settings(handler=dict),
                    core.Settings(database_encryption='aes'), core.Settings(backup_encryption='zip'),
                    core.Settings(database_encryption='sqlcipher', backup_encryption='aes-gcm')):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                core.configure(bad)
            self.assertIs(core.SETTINGS, active)
        with self.assertRaises(Exception):
            core.SETTINGS.require_auth = True  # frozen: no later mutation

    def test_hardened_settings_from_environment(self):
        with patch.object(core, 'ROOT', self.root):
            plain = hardened.settings_from_env({})
            self.assertIs(plain.handler, hardened.Gateway)
            self.assertTrue(plain.require_auth)
            self.assertEqual((plain.connect, plain.backup), (core.sqlite_connect, core.sqlite_backup))
            self.assertEqual((plain.database_encryption, plain.backup_encryption), ('none', 'none'))
            try:
                import cryptography  # noqa: F401
            except ImportError:
                cryptography = None
            if cryptography:
                aes = hardened.settings_from_env({'FORGE_BACKUP_KEY_FILE': self.key('backup.key')})
                self.assertEqual(aes.backup_encryption, 'aes-gcm')
                self.assertIsNot(aes.backup, core.sqlite_backup)
            cipher = hardened.settings_from_env({'FORGE_SQLCIPHER_KEY_FILE': self.key('cipher.key')})
            self.assertEqual((cipher.database_encryption, cipher.backup_encryption), ('sqlcipher', 'sqlcipher'))
            self.assertIsNot(cipher.connect, core.sqlite_connect)
            with self.assertRaises(ValueError):
                hardened.settings_from_env({'FORGE_SQLCIPHER_KEY_FILE': self.key('c.key'), 'FORGE_BACKUP_KEY_FILE': self.key('b.key')})
            (self.root/'Backups').mkdir()
            (self.root/'Backups'/'FORGE_1.forgebackup').write_bytes(b'x')
            with self.assertRaises(RuntimeError):
                hardened.settings_from_env({})
            loose = self.root/'loose.key'
            loose.write_bytes(secrets.token_bytes(32)); loose.chmod(0o644)
            with self.assertRaises(ValueError):
                hardened.settings_from_env({'FORGE_BACKUP_KEY_FILE': str(loose)})

    def test_aes_backup_writes_only_encrypted_snapshots(self):
        try:
            import cryptography  # noqa: F401
            import platform_hardening as hard
        except ImportError:
            self.skipTest('braucht das Paket cryptography')
        key = secrets.token_bytes(32)
        backup = hardened.aes_backup(key)
        with patch.object(core, 'ROOT', self.root), sqlite3.connect(self.root/'live.sqlite') as db:
            core.write(db, build_state())
            backup(db)
        files = list((self.root/'Backups').iterdir())
        self.assertEqual([f.suffix for f in files], ['.forgebackup'])
        raw = files[0].read_bytes()
        self.assertNotIn(b'SQLite format 3', raw)
        self.assertTrue(hard.unseal(raw, key).startswith(b'SQLite format 3'))

    def test_launchers_select_their_handler_through_settings(self):
        self.assertTrue(issubclass(hardened.Gateway, nodered.Gateway) and issubclass(nodered.Gateway, core.Handler))
        self.assertEqual(core.Handler.__name__, 'Handler')
        started = []
        with patch.object(core, 'main', lambda *a, **kw: started.append(core.SETTINGS)), \
             patch.object(nodered, 'load_config'), patch.object(nodered, 'secret_file', return_value='t'*32), \
             patch.object(os, 'umask'):
            nodered.main()
        self.assertIs(started[0].handler, nodered.Gateway)
        self.assertFalse(started[0].require_auth)

    def test_single_reader_matches_original_reader(self):
        with sqlite3.connect(':memory:') as db:
            core.write(db, build_state())
            self.assertEqual(core.read(db), reference_read(db))


if __name__ == '__main__':
    unittest.main()

"""Betrieb: Start, Migration, automatische Sicherung, Diagnose, Release-Prüfung, Server-Backups."""
import importlib.util
import json
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from tests.support.forge import ForgeServer, clone, copy_app, sample_workspace

HAS_SERIALIZE = hasattr(sqlite3.Connection, "serialize")
HAS_CRYPTO = importlib.util.find_spec("cryptography") is not None


class StartTest(unittest.TestCase):
    """betrieb.server-starten"""

    def test_start_page_served_with_login(self):
        with ForgeServer(script="FORGE_Hardened.py") as server:
            r = server.get("/?mode=sqlite")
            self.assertEqual(r.status, 200)
            self.assertIn(b"<title>FORGE Studio 3.0</title>", r.body)
            self.assertIn(b"window.FORGE_HARDENED=true", r.body)

    def test_offline_shell_files_served(self):
        with ForgeServer() as server:
            sw = server.get("/sw.js")
            self.assertIn(b"forge-shell-", sw.body)
            manifest = server.get("/manifest.webmanifest").json()
            self.assertEqual(manifest["start_url"], "/?mode=sqlite")
            for icon in manifest["icons"]:
                self.assertEqual(server.get(icon["src"]).body[:8], b"\x89PNG\r\n\x1a\n")
            self.assertEqual(server.get("/icon-192.png").headers["Content-Type"], "image/png")
            self.assertEqual(server.get("/icon-512.png").headers["Content-Type"], "image/png")

    def test_second_process_in_same_folder_aborts(self):
        with ForgeServer() as first:
            second = subprocess.run([sys.executable, "FORGE_Hardened.py", "--port", "0", "--no-browser"], cwd=first.dir,
                                    capture_output=True, text=True, timeout=30)
            self.assertNotEqual(second.returncode, 0)
            self.assertIn("BlockingIOError", second.stderr + second.stdout)
            self.assertEqual(first.get("/api/workspace").status, 200)


class MigrationTest(unittest.TestCase):
    """betrieb.migration"""

    def test_unversioned_db_migrated_and_backed_up(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = copy_app(Path(tmp))
            with ForgeServer(script="FORGE_Server.py", folder=folder) as legacy:
                legacy.save(sample_workspace())
            with sqlite3.connect(folder / "FORGE.sqlite") as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 0)
            backups_before = set((folder / "Backups").glob("FORGE_*")) if (folder / "Backups").exists() else set()
            with ForgeServer(script="FORGE_Hardened.py", folder=folder) as hardened:
                self.assertEqual(hardened.workspace()["apps"][0]["name"], "CRM")
            with sqlite3.connect(folder / "FORGE.sqlite") as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 29)
            self.assertTrue(set((folder / "Backups").glob("FORGE_*")) - backups_before)

    def test_foreign_db_not_initialised(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = copy_app(Path(tmp))
            with sqlite3.connect(folder / "FORGE.sqlite") as db:
                db.execute("CREATE TABLE kunden(id INTEGER)")
            r = subprocess.run([sys.executable, "FORGE_Hardened.py", "--port", "0", "--no-browser"], cwd=folder,
                               capture_output=True, text=True, timeout=30)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("Refusing to initialize unrelated database", r.stderr + r.stdout)
            with sqlite3.connect(folder / "FORGE.sqlite") as db:
                names = {n for (n,) in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertEqual(names, {"kunden"})


class AutoBackupTest(unittest.TestCase):
    """betrieb.auto-backup"""

    def test_backup_contains_previous_state(self):
        with ForgeServer(script="FORGE_Hardened.py") as server:
            state = sample_workspace()
            server.save(state)
            changed = clone(state)
            changed["apps"][0]["name"] = "CRM neu"
            server.save(changed)
            newest = sorted((server.dir / "Backups").glob("FORGE_*.sqlite"))[-1]
            with sqlite3.connect(newest) as db:
                meta = dict(db.execute("SELECT id, definition FROM forge_apps"))
            self.assertEqual(json.loads(meta["a-crm"])["name"], "CRM")
            self.assertEqual(server.workspace()["apps"][0]["name"], "CRM neu")

    def test_only_twenty_backups_kept(self):
        with ForgeServer(script="FORGE_Hardened.py") as server:
            state = sample_workspace()
            for i in range(23):
                state = clone(state)
                state["apps"][0]["name"] = f"CRM {i}"
                self.assertEqual(server.save(state).status, 200)
            self.assertEqual(len(list((server.dir / "Backups").glob("FORGE_*.sqlite"))), 20)


class HealthTest(unittest.TestCase):
    """betrieb.system-health"""

    def test_health_reports_release_and_revision(self):
        with ForgeServer() as server:
            rev = server.save(sample_workspace()).json()["revision"]
            h = server.get("/api/hardening/health").json()
            self.assertEqual(h["release"], "3.0")
            self.assertEqual(h["integrity"], "ok")
            self.assertEqual(h["revision"], rev)

    def test_without_login_rejected_401(self):
        with ForgeServer() as server:
            r = server.get("/api/hardening/health", auth=False)
            self.assertEqual(r.status, 401)
            self.assertNotIn(b"integrity", r.body)


class ReleaseCheckTest(unittest.TestCase):
    """betrieb.release-pruefung"""

    def run_check(self, folder):
        return subprocess.run([sys.executable, "platform_hardening.py", "release-check", "--root", str(folder)], cwd=folder,
                              capture_output=True, text=True, timeout=120)

    def test_unchanged_package_has_no_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = copy_app(Path(tmp))
            for sub in ("AppleRuntime", "web"):
                import shutil
                shutil.copytree(Path(__file__).resolve().parents[2] / sub, folder / sub)
            r = self.run_check(folder)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            out = json.loads(r.stdout)
            self.assertEqual(out["mismatches"], [])
            self.assertGreater(out["checked"], 100)

    def test_changed_file_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = copy_app(Path(tmp))
            import shutil
            shutil.copytree(Path(__file__).resolve().parents[2] / "AppleRuntime", folder / "AppleRuntime")
            (folder / "sw.js").write_text("// verändert\n")
            r = self.run_check(folder)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("sw.js", json.loads(r.stdout)["mismatches"])


@unittest.skipUnless(HAS_SERIALIZE and HAS_CRYPTO, "braucht Python 3.11+ (sqlite3 serialize) und das Paket cryptography")
class ServerBackupCliTest(unittest.TestCase):
    """betrieb.serverbackup-cli"""

    def cli(self, folder, *args):
        return subprocess.run([sys.executable, "platform_hardening.py", *args], cwd=folder, capture_output=True, text=True, timeout=120)

    def saved_folder(self):
        """App copy with a saved workspace that outlives the server (until the test ends)."""
        tmp = tempfile.TemporaryDirectory(prefix="forge-test-")
        self.addCleanup(tmp.cleanup)
        folder = copy_app(Path(tmp.name))
        with ForgeServer(folder=folder) as server:
            self.revision = server.save(sample_workspace()).json()["revision"]
        return folder

    def test_snapshot_verify_restore_roundtrip(self):
        folder = self.saved_folder()
        rev = self.revision
        self.assertEqual(self.cli(folder, "keygen", "backup.key").returncode, 0)
        self.assertEqual(self.cli(folder, "snapshot", "FORGE.sqlite", "b.forgebackup", "--key", "backup.key").returncode, 0)
        self.assertEqual(self.cli(folder, "verify", "b.forgebackup", "--key", "backup.key").returncode, 0)
        r = self.cli(folder, "restore", "b.forgebackup", "restored.sqlite", "--key", "backup.key")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["restored"]["revision"], rev)

    def test_verify_with_wrong_key_fails(self):
        folder = self.saved_folder()
        self.cli(folder, "keygen", "a.key")
        self.cli(folder, "keygen", "b.key")
        self.cli(folder, "snapshot", "FORGE.sqlite", "b.forgebackup", "--key", "a.key")
        self.assertNotEqual(self.cli(folder, "verify", "b.forgebackup", "--key", "b.key").returncode, 0)

    def test_restore_onto_existing_file_aborts(self):
        folder = self.saved_folder()
        self.cli(folder, "keygen", "a.key")
        self.cli(folder, "snapshot", "FORGE.sqlite", "b.forgebackup", "--key", "a.key")
        (folder / "vorhanden.sqlite").write_bytes(b"x")
        self.assertNotEqual(self.cli(folder, "restore", "b.forgebackup", "vorhanden.sqlite", "--key", "a.key").returncode, 0)
        self.assertEqual((folder / "vorhanden.sqlite").read_bytes(), b"x")


class SqliteExchangeTest(unittest.TestCase):
    """anwendungen.sqlite-austausch"""

    @classmethod
    def setUpClass(cls):
        cls.server = ForgeServer().start()
        cls.server.save(sample_workspace())

    @classmethod
    def tearDownClass(cls):
        cls.server.stop()

    def test_exported_database_readable_and_intact(self):
        r = self.server.get("/api/database")
        self.assertEqual(r.status, 200)
        with tempfile.NamedTemporaryFile(suffix=".sqlite") as f:
            f.write(r.body)
            f.flush()
            with sqlite3.connect(f.name) as db:
                self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
                names = [json.loads(d)["name"] for (d,) in db.execute("SELECT definition FROM forge_apps")]
        self.assertEqual(names, ["CRM"])

    def test_inspect_returns_workspace_without_changing_server(self):
        export = self.server.get("/api/database").body
        before = self.server.workspace()
        r = self.server.post("/api/inspect", raw=export)
        self.assertEqual(r.status, 200)
        self.assertEqual(r.json()["apps"][0]["tables"][0]["name"], "Kontakte")
        self.assertEqual(self.server.workspace(), before)

    def test_sqlite_without_workspace_rejected_400(self):
        with tempfile.NamedTemporaryFile(suffix=".sqlite") as f:
            with sqlite3.connect(f.name) as db:
                db.execute("CREATE TABLE forge_meta(key TEXT PRIMARY KEY, value TEXT NOT NULL)")
            r = self.server.post("/api/inspect", raw=Path(f.name).read_bytes())
        self.assertEqual(r.status, 400)


if __name__ == "__main__":
    unittest.main()

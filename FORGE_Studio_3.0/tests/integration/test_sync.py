"""Speicherung und Synchronisation über die echte HTTP-API mit SQLite."""
import unittest

import delta_sync
from tests.support.forge import ForgeServer, clone, new_id, sample_workspace


def pull(server, cursor=None):
    if cursor is None:
        return server.get("/api/sync").json()
    return server.get(f"/api/sync?stream={cursor['stream']}&token={cursor['token']}&revision={cursor['revision']}").json()


def push(server, cursor, old, new, change=None, device=None):
    body = {"device": device or new_id(), "name": "Testgerät", "changeId": change or new_id(),
            "stream": cursor["stream"], "token": cursor["token"], "baseRevision": cursor["revision"],
            "patch": delta_sync.diff(old, new)}
    return server.post("/api/sync", body), body


class SnapshotTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ForgeServer().start()

    @classmethod
    def tearDownClass(cls):
        cls.server.stop()

    def test_saved_workspace_readable_with_new_revision(self):
        state = sample_workspace()
        first = self.server.save(state)
        self.assertEqual(first.status, 200)
        rev = first.json()["revision"]
        changed = clone(state)
        changed["apps"][0]["tables"][0]["records"][0]["values"]["f-name"] = "Anna Neu"
        r = self.server.post("/api/workspace", {"workspace": changed, "baseRevision": rev})
        self.assertEqual(r.json()["revision"], rev + 1)
        stored = self.server.get("/api/workspace").json()
        self.assertEqual(stored["revision"], rev + 1)
        self.assertEqual(stored["apps"][0]["tables"][0]["records"][0]["values"]["f-name"], "Anna Neu")

    def test_stale_base_revision_rejected_409(self):
        self.server.save(sample_workspace())
        current = self.server.workspace()["revision"]
        r = self.server.post("/api/workspace", {"workspace": sample_workspace(), "baseRevision": current - 1 if current else -1})
        self.assertEqual(r.status, 409)
        self.assertEqual(r.json()["revision"], current)
        self.assertEqual(self.server.workspace()["revision"], current)

    def test_invalid_format_rejected_400(self):
        before = self.server.workspace()
        bad = sample_workspace()
        bad["format"] = "kein-forge"
        r = self.server.post("/api/workspace", {"workspace": bad, "baseRevision": before and before["revision"]})
        self.assertEqual(r.status, 400)
        self.assertEqual(self.server.workspace(), before)


class DeltaSyncTest(unittest.TestCase):
    def setUp(self):
        self.server = ForgeServer().start()
        self.state = sample_workspace()
        self.assertEqual(self.server.save(self.state).status, 200)
        self.state["revision"] = self.server.workspace()["revision"]

    def tearDown(self):
        self.server.stop()

    def test_change_reaches_second_device(self):
        device_b = pull(self.server)
        cursor_a = pull(self.server)
        new = clone(self.state)
        new["apps"][0]["tables"][1]["records"][0]["values"]["f-betrag"] = 1500
        r, _ = push(self.server, cursor_a, self.state, new)
        self.assertEqual(r.status, 200)
        self.assertEqual(r.json()["revision"], self.state["revision"] + 1)
        update = pull(self.server, device_b)
        self.assertEqual(update["kind"], "delta")
        merged = clone(device_b["workspace"])
        for change in update["changes"]:
            merged = delta_sync.apply(merged, change["patch"])
        self.assertEqual(merged["apps"][0]["tables"][1]["records"][0]["values"]["f-betrag"], 1500)

    def test_current_cursor_gets_delta_not_snapshot(self):
        cursor = pull(self.server)
        self.assertEqual(cursor["kind"], "snapshot")
        new = clone(self.state)
        new["apps"][0]["tables"][0]["records"][0]["values"]["f-name"] = "Anna Delta"
        push(self.server, cursor, self.state, new)
        update = pull(self.server, cursor)
        self.assertEqual(update["kind"], "delta")
        self.assertNotIn("workspace", update)
        self.assertEqual(len(update["changes"]), 1)
        self.assertIn("Anna Delta", str(update["changes"][0]["patch"]))

    def test_stale_base_revision_rejected_409(self):
        cursor = pull(self.server)
        first = clone(self.state)
        first["apps"][0]["tables"][0]["records"][0]["values"]["f-name"] = "Erster"
        push(self.server, cursor, self.state, first)
        second = clone(self.state)
        second["apps"][0]["tables"][0]["records"][0]["values"]["f-name"] = "Zweiter"
        r, _ = push(self.server, cursor, self.state, second)
        self.assertEqual(r.status, 409)
        self.assertEqual(self.server.workspace()["apps"][0]["tables"][0]["records"][0]["values"]["f-name"], "Erster")

    def test_same_change_replayed_without_second_write(self):
        cursor = pull(self.server)
        new = clone(self.state)
        new["apps"][0]["tables"][0]["records"][0]["values"]["f-name"] = "Einmal"
        change, device = new_id(), new_id()
        first, _ = push(self.server, cursor, self.state, new, change, device)
        again, _ = push(self.server, cursor, self.state, new, change, device)
        self.assertEqual(again.status, 200)
        self.assertTrue(again.json()["replayed"])
        self.assertEqual(again.json()["revision"], first.json()["revision"])
        self.assertEqual(self.server.workspace()["revision"], first.json()["revision"])

    def test_reused_change_id_with_other_content_rejected_409(self):
        cursor = pull(self.server)
        change, device = new_id(), new_id()
        a = clone(self.state)
        a["apps"][0]["tables"][0]["records"][0]["values"]["f-name"] = "A"
        push(self.server, cursor, self.state, a, change, device)
        b = clone(self.state)
        b["apps"][0]["tables"][0]["records"][0]["values"]["f-name"] = "B"
        r, _ = push(self.server, cursor, self.state, b, change, device)
        self.assertEqual(r.status, 409)

    def test_invalid_patch_rejected_400(self):
        cursor = pull(self.server)
        bad = clone(self.state)
        bad["apps"][0]["tables"][0]["fields"][0]["type"] = "unbekannt"
        r, _ = push(self.server, cursor, self.state, bad)
        self.assertEqual(r.status, 400)
        self.assertEqual(self.server.workspace()["revision"], self.state["revision"])


class DevicesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ForgeServer().start()

    @classmethod
    def tearDownClass(cls):
        cls.server.stop()

    def test_named_device_listed_and_removed(self):
        device = new_id()
        r = self.server.post("/api/sync/device", {"device": device, "name": "iPad Küche"})
        self.assertEqual(r.status, 200)
        listed = self.server.get("/api/sync/devices").json()["devices"]
        self.assertIn(("iPad Küche", device), [(d["name"], d["id"]) for d in listed])
        self.server.post("/api/sync/device/remove", {"device": device})
        listed = self.server.get("/api/sync/devices").json()["devices"]
        self.assertNotIn(device, [d["id"] for d in listed])

    def test_non_uuid_device_rejected_400(self):
        r = self.server.post("/api/sync/device", {"device": "kein-uuid", "name": "Gerät"})
        self.assertEqual(r.status, 400)
        self.assertNotIn("kein-uuid", [d["id"] for d in self.server.get("/api/sync/devices").json()["devices"]])


if __name__ == "__main__":
    unittest.main()

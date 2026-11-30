"""Node-RED-Schnittstelle und Freigaben über die echte HTTP-API (gehärteter Server)."""
import hashlib
import unittest

from tests.support.forge import (ForgeServer, StubService, app, field, free_port, new_id, record,
                                 sample_workspace, table)

DOC_BYTES = b"Lieferschein 4711"
DOC_HASH = hashlib.sha256(DOC_BYTES).hexdigest()


def nodered_workspace():
    s = sample_workspace()
    s["apps"].append(app("forge:leadership:v1", "Project Leadership OS",
                         table("pl:projects", "Projekte", [field("pl:name", "Name")], [record("pl:p1", **{"pl:name": "Umzug"})])))
    version = {"id": "v-1", "hash": DOC_HASH, "size": len(DOC_BYTES), "name": "lieferschein.txt", "mime": "text/plain",
               "createdAt": "2026-11-01T10:00:00Z", "text": "Lieferschein alt"}
    s["documents"] = [
        {"id": "d-auftrag", "title": "Lieferschein", "links": [{"tableId": "t-auftraege", "recordId": "r-a1"}], "versions": [version]},
        {"id": "d-projekt", "title": "Projektplan", "links": [{"tableId": "pl:projects", "recordId": "pl:p1"}],
         "versions": [dict(version, id="v-2", text="Plan")]},
    ]
    return s


class NodeRedTest(unittest.TestCase):
    """Kontakte: lesen; Aufträge: schreiben; Leadership: nicht freigegeben."""

    def setUp(self):
        self.flow = StubService(lambda path, body: (200, {"pong": True, "echo": body}))
        cfg = {"port": self.flow.port, "tables": {"t-kontakte": "read", "t-auftraege": "write"}, "flows": {"ping": "/forge/ping"}}
        self.server = ForgeServer(nodered_config=cfg).start()
        self.assertEqual(self.server.save(nodered_workspace()).status, 200)

    def tearDown(self):
        self.server.stop()
        self.flow.close()

    def rev(self):
        return self.server.workspace()["revision"]

    def machine_get(self, path):
        return self.server.get(path, auth=self.server.machine)

    def machine_post(self, path, body):
        return self.server.post(path, body, auth=self.server.machine, write=False)

    # nodered.tabellen-lesen
    def test_granted_table_records_listed(self):
        catalog = self.machine_get("/api/nodered/catalog").json()
        self.assertEqual({t["id"] for t in catalog["tables"]}, {"t-kontakte", "t-auftraege"})
        r = self.machine_get("/api/nodered/records?table=t-kontakte&offset=0&limit=50").json()
        self.assertEqual(r["total"], 1)
        self.assertEqual(r["records"][0]["values"]["f-name"], "Anna Beispiel")

    def test_missing_token_or_ungranted_table_rejected_403(self):
        self.assertEqual(self.server.get("/api/nodered/catalog", auth=False).status, 403)
        self.assertEqual(self.server.get("/api/nodered/catalog", auth=self.server.machine,
                                         headers={"Origin": f"http://127.0.0.1:{self.server.port}"}).status, 403)
        self.assertEqual(self.machine_get("/api/nodered/records?table=pl:projects").status, 403)

    def test_page_size_500_rejected_400(self):
        self.assertEqual(self.machine_get("/api/nodered/records?table=t-kontakte&limit=500").status, 400)

    # nodered.datensatz-schreiben
    def test_created_record_visible_and_revision_incremented(self):
        before, rid = self.rev(), new_id()
        r = self.machine_post("/api/nodered/record", {"table": "t-auftraege", "operation": "create", "id": rid,
                                                      "values": {"f-titel": "Folgeauftrag", "f-betrag": 300}, "baseRevision": before})
        self.assertEqual(r.status, 200)
        self.assertEqual(r.json()["revision"], before + 1)
        rows = self.server.workspace()["apps"][0]["tables"][1]["records"]
        self.assertEqual([x["values"]["f-titel"] for x in rows if x["id"] == rid], ["Folgeauftrag"])

    def test_read_only_table_rejected_403(self):
        r = self.machine_post("/api/nodered/record", {"table": "t-kontakte", "operation": "update", "id": "r-anna",
                                                      "values": {"f-name": "Geändert"}, "baseRevision": self.rev()})
        self.assertEqual(r.status, 403)
        self.assertEqual(self.server.workspace()["apps"][0]["tables"][0]["records"][0]["values"]["f-name"], "Anna Beispiel")

    def test_stale_revision_rejected_409(self):
        r = self.machine_post("/api/nodered/record", {"table": "t-auftraege", "operation": "update", "id": "r-a1",
                                                      "values": {"f-betrag": 1}, "baseRevision": self.rev() - 1})
        self.assertEqual(r.status, 409)

    def test_text_in_number_field_rejected_400(self):
        before = self.rev()
        r = self.machine_post("/api/nodered/record", {"table": "t-auftraege", "operation": "update", "id": "r-a1",
                                                      "values": {"f-betrag": "zwölf"}, "baseRevision": before})
        self.assertEqual(r.status, 400)
        self.assertEqual(self.rev(), before)

    # nodered.ereignisse
    def test_feed_lists_created_then_updated(self):
        rid = new_id()
        self.machine_post("/api/nodered/record", {"table": "t-auftraege", "operation": "create", "id": rid,
                                                  "values": {"f-titel": "Neu"}, "baseRevision": self.rev()})
        self.machine_post("/api/nodered/record", {"table": "t-auftraege", "operation": "update", "id": rid,
                                                  "values": {"f-betrag": 5}, "baseRevision": self.rev()})
        feed = self.machine_get("/api/nodered/events?after=0&limit=100").json()
        mine = [e["kind"] for e in feed["events"] if e["recordId"] == rid]
        self.assertEqual(mine, ["record.created", "record.updated"])

    def test_foreign_stream_requires_reset_409(self):
        r = self.machine_get("/api/nodered/events?after=0&limit=10&stream=" + new_id())
        self.assertEqual(r.status, 409)
        self.assertEqual(r.json()["error"], "cursor_reset_required")

    def test_events_contain_no_values(self):
        self.machine_post("/api/nodered/record", {"table": "t-auftraege", "operation": "update", "id": "r-a1",
                                                  "values": {"f-titel": "Geheimtitel"}, "baseRevision": self.rev()})
        feed = self.machine_get("/api/nodered/events?after=0&limit=100")
        self.assertTrue(feed.json()["events"])
        self.assertNotIn(b"Geheimtitel", feed.body)
        self.assertEqual(set(feed.json()["events"][0]), {"seq", "revision", "kind", "tableId", "recordId", "timestamp"})

    # nodered.dokumente
    def test_changed_index_text_visible(self):
        r = self.machine_post("/api/nodered/document/text", {"document": "d-auftrag", "version": "v-1",
                                                             "text": "Lieferschein geprüft", "baseRevision": self.rev()})
        self.assertEqual(r.status, 200)
        doc = next(d for d in self.server.workspace()["documents"] if d["id"] == "d-auftrag")
        self.assertEqual(doc["versions"][0]["text"], "Lieferschein geprüft")
        self.assertEqual(self.machine_get("/api/nodered/document/text?document=d-auftrag&version=v-1").json()["text"],
                         "Lieferschein geprüft")

    def test_document_linked_to_ungranted_table_rejected_403(self):
        self.assertEqual(self.machine_get("/api/nodered/document/text?document=d-projekt&version=v-2").status, 403)
        listed = self.machine_get("/api/nodered/documents").json()["documents"]
        self.assertEqual([d["id"] for d in listed], ["d-auftrag"])

    def test_stale_revision_text_update_rejected_409(self):
        r = self.machine_post("/api/nodered/document/text", {"document": "d-auftrag", "version": "v-1",
                                                             "text": "zu spät", "baseRevision": self.rev() - 1})
        self.assertEqual(r.status, 409)

    # nodered.wissensquellen
    def test_record_sources_with_field_values(self):
        r = self.machine_get("/api/nodered/knowledge/sources?kind=record&offset=0&limit=20").json()
        refs = {s["ref"]: s for s in r["sources"]}
        self.assertIn("record:r-anna", refs)
        self.assertIn({"name": "Name", "value": "Anna Beispiel"}, refs["record:r-anna"]["fields"])
        self.assertNotIn("record:pl:p1", refs)

    def test_page_size_100_rejected_400(self):
        self.assertEqual(self.machine_get("/api/nodered/knowledge/sources?limit=100").status, 400)

    def test_granted_document_file_downloaded(self):
        up = self.server.post("/api/documents/blob?hash=" + DOC_HASH, raw=DOC_BYTES, content_type="application/octet-stream")
        self.assertEqual(up.status, 200)
        r = self.machine_get("/api/nodered/document/blob?document=d-auftrag&version=v-1")
        self.assertEqual(r.body, DOC_BYTES)
        self.assertEqual(self.machine_get("/api/nodered/document/blob?document=d-projekt&version=v-2").status, 403)

    def test_panel_lists_released_flows(self):
        self.assertEqual(self.server.get("/api/nodered/panel").json()["flows"], ["ping"])
        self.assertIn(b"<html", self.server.get("/nodered").body.lower())

    # nodered.flow-starten
    def test_flow_response_returned(self):
        r = self.server.post("/api/nodered/trigger", {"flow": "ping", "payload": {"auftrag": "r-a1"}})
        self.assertEqual(r.status, 200)
        self.assertEqual(r.json()["status"], 200)
        self.assertIn('"pong": true', r.json()["response"])
        self.assertEqual(self.flow.calls[-1][0], "/forge/ping")
        self.assertEqual(self.flow.calls[-1][1], {"auftrag": "r-a1"})


class NodeRedUnreachableTest(unittest.TestCase):
    def test_unreachable_node_red_502(self):
        cfg = {"port": free_port(), "tables": {}, "flows": {"ping": "/forge/ping"}}
        with ForgeServer(nodered_config=cfg) as server:
            r = server.post("/api/nodered/trigger", {"flow": "ping", "payload": {}})
            self.assertEqual(r.status, 502)


class PermissionsTest(unittest.TestCase):
    """sicherheit.nodered-freigaben"""

    def setUp(self):
        self.server = ForgeServer(nodered_config={"port": 1880, "tables": {}, "flows": {}}).start()
        self.server.save(nodered_workspace())

    def tearDown(self):
        self.server.stop()

    def revision(self):
        return self.server.get("/api/security/status").json()["permissions"]["revision"]

    def test_granted_read_table_appears_in_catalog(self):
        self.assertEqual(self.server.get("/api/nodered/catalog", auth=self.server.machine).json()["tables"], [])
        r = self.server.post("/api/security/permissions", {"revision": self.revision(), "tables": {"t-kontakte": "read"}})
        self.assertEqual(r.status, 200)
        tables = self.server.get("/api/nodered/catalog", auth=self.server.machine).json()["tables"]
        self.assertEqual([(t["id"], t["access"]) for t in tables], [("t-kontakte", "read")])

    def test_stale_config_revision_rejected_409(self):
        old = self.revision()
        self.server.post("/api/security/permissions", {"revision": old, "tables": {"t-kontakte": "read"}})
        r = self.server.post("/api/security/permissions", {"revision": old, "tables": {"t-auftraege": "write"}})
        self.assertEqual(r.status, 409)

    def test_write_on_leadership_rejected_400(self):
        r = self.server.post("/api/security/permissions", {"revision": self.revision(), "tables": {"pl:projects": "write"}})
        self.assertEqual(r.status, 400)
        self.assertEqual(self.server.get("/api/nodered/catalog", auth=self.server.machine).json()["tables"], [])


class DocumentSyncTest(unittest.TestCase):
    """dokumente.dateien-abgleichen"""

    def setUp(self):
        self.server = ForgeServer().start()

    def tearDown(self):
        self.server.stop()

    def with_versions(self, *blobs):
        s = sample_workspace()
        s["documents"] = [{"id": "d-1", "title": "Akte", "links": [], "versions": [
            {"id": f"v-{i}", "hash": hashlib.sha256(b).hexdigest(), "size": len(b), "name": f"teil{i}.bin",
             "mime": "application/octet-stream", "createdAt": "2026-11-01T10:00:00Z", "text": ""} for i, b in enumerate(blobs)]}]
        self.assertEqual(self.server.save(s).status, 200)

    def upload(self, data, digest=None):
        return self.server.post("/api/documents/blob?hash=" + (digest or hashlib.sha256(data).hexdigest()), raw=data,
                                content_type="application/octet-stream")

    def test_file_from_device_a_downloadable_on_device_b(self):
        self.with_versions(DOC_BYTES)
        self.assertEqual(self.upload(DOC_BYTES).status, 200)
        inventory = self.server.get("/api/documents/inventory").json()
        self.assertEqual(inventory["files"], {DOC_HASH: len(DOC_BYTES)})
        r = self.server.get("/api/documents/blob?hash=" + DOC_HASH)
        self.assertEqual(r.status, 200)
        self.assertEqual(hashlib.sha256(r.body).hexdigest(), DOC_HASH)

    def test_wrong_hash_rejected_400(self):
        self.with_versions(DOC_BYTES)
        self.assertEqual(self.upload(b"andere Bytes", DOC_HASH).status, 400)
        self.assertEqual(self.server.get("/api/documents/inventory").json()["files"], {})

    def test_upload_before_metadata_rejected_409(self):
        self.server.save(sample_workspace())
        self.assertEqual(self.upload(DOC_BYTES).status, 409)

    def test_upload_over_quota_rejected_413(self):
        size = 10 * 1024 * 1024
        blobs = [bytes([i]) * size for i in range(11)]
        self.with_versions(*blobs)
        for b in blobs[:10]:
            self.assertEqual(self.upload(b).status, 200)
        self.assertEqual(self.upload(blobs[10]).status, 413)
        self.assertEqual(len(self.server.get("/api/documents/inventory").json()["files"]), 10)

    def test_unreferenced_hash_not_served_404(self):
        self.with_versions(DOC_BYTES)
        other = hashlib.sha256(b"nicht referenziert").hexdigest()
        self.assertEqual(self.server.get("/api/documents/blob?hash=" + other).status, 404)


if __name__ == "__main__":
    unittest.main()

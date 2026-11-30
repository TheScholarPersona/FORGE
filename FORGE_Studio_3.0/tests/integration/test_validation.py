"""Serverseitige Prüfung des Workspace an der SQLite-Grenze (Regeln mit Code 400).

Jeder Test schickt einen sonst gültigen Workspace mit genau einem Regelverstoß
und prüft, dass der Server ablehnt und der gespeicherte Stand unverändert bleibt.
"""
import unittest

from tests.support.forge import ForgeServer, clone, field, sample_workspace

DIGEST = "a" * 64


def valid_workflow():
    return {"id": "w-pruefung", "name": "Große Aufträge prüfen", "enabled": True, "trigger": "update", "op": "gt",
            "tableId": "t-auftraege", "conditionField": "f-betrag", "conditionValue": 1000, "action": "set",
            "target": "t-auftraege", "values": {"f-titel": "Prüfen"}}


def mind(**parts):
    m = {"version": 1, "notes": [], "edges": [], "vectors": []}
    m.update(parts)
    return m


class ValidationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ForgeServer().start()
        cls.server.save(sample_workspace())

    @classmethod
    def tearDownClass(cls):
        cls.server.stop()

    def assertRejected(self, state):
        before = self.server.workspace()
        r = self.server.post("/api/workspace", {"workspace": state, "baseRevision": before["revision"]})
        self.assertEqual(r.status, 400)
        self.assertEqual(self.server.workspace(), before)

    def assertAccepted(self, state):
        before = self.server.workspace()
        r = self.server.post("/api/workspace", {"workspace": state, "baseRevision": before["revision"]})
        self.assertEqual(r.status, 200, r.body)
        return self.server.workspace()

    def base(self):
        return clone(self.server.workspace())

    # anwendungen.anwendung-verwalten
    def test_duplicate_ids_rejected_400(self):
        s = self.base()
        s["apps"][0]["tables"][1]["records"][0]["id"] = "r-anna"
        self.assertRejected(s)

    # anwendungen.tabellen-felder
    def test_unknown_field_type_rejected_400(self):
        s = self.base()
        s["apps"][0]["tables"][0]["fields"].append(field("f-neu", "Neu", "farbe"))
        self.assertRejected(s)

    def test_relation_to_missing_table_rejected_400(self):
        s = self.base()
        s["apps"][0]["tables"][1]["fields"].append(field("f-lager", "Lager", "relation", target="t-gibt-es-nicht"))
        self.assertRejected(s)

    # ansichten.ansicht-speichern
    def test_view_with_unknown_kind_rejected_400(self):
        s = self.base()
        s["views"] = [{"id": "v-1", "name": "Pinnwand", "kind": "pinnwand", "tableId": "t-auftraege"}]
        self.assertRejected(s)

    # ansichten.dashboard-seiten
    def test_dashboard_with_61_widgets_rejected_400(self):
        widget = {"name": "Anzahl", "kind": "kpi", "width": 3, "agg": "COUNT", "viewKind": "table", "tableId": "t-auftraege",
                  "field": "", "group": "", "viewId": "", "text": ""}
        page = {"id": "d-1", "name": "Übersicht", "description": "", "nav": True, "query": "", "filterField": "", "filterValue": ""}
        s = self.base()
        s["dashboards"] = [dict(page, widgets=[dict(widget, id=f"w-{i}") for i in range(60)])]
        self.assertAccepted(s)
        s = self.base()
        s["dashboards"][0]["widgets"].append(dict(widget, id="w-60"))
        self.assertRejected(s)

    # automatisierung.formelfeld
    def test_cyclic_formulas_rejected_400(self):
        s = self.base()
        s["apps"][0]["tables"][1]["fields"] += [
            field("f-a", "A", "formula", expression="[f-b] + 1", resultType="number"),
            field("f-b", "B", "formula", expression="[f-a] + 1", resultType="number")]
        self.assertRejected(s)

    # automatisierung.workflow
    def test_workflow_with_unknown_action_rejected_400(self):
        s = self.base()
        s["workflows"] = [valid_workflow()]
        self.assertAccepted(s)
        s = self.base()
        s["workflows"][0]["action"] = "loeschen"
        self.assertRejected(s)

    # wissen.beziehungen
    def test_relation_to_itself_rejected_400(self):
        s = self.base()
        s["mind"] = mind(edges=[{"id": "e-1", "from": "record:r-anna", "to": "record:r-anna", "label": "widerspricht",
                                 "createdAt": "2026-11-01T10:00:00Z"}])
        self.assertRejected(s)

    # wissen.semantische-suche
    def test_vectors_with_mixed_dimensions_rejected_400(self):
        s = self.base()
        s["mind"] = mind(vectors=[
            {"id": "x-1", "source": "record:r-anna", "model": "embed:1", "digest": DIGEST, "values": [0.1, 0.2]},
            {"id": "x-2", "source": "record:r-a1", "model": "embed:1", "digest": DIGEST, "values": [0.1, 0.2, 0.3]}])
        self.assertRejected(s)

    # wissen.wiki
    def test_wiki_article_over_50000_chars_not_saved(self):
        note = {"id": "n-1", "title": "Protokoll", "body": "x" * 50_000, "createdAt": "2026-11-01", "updatedAt": "2026-11-01"}
        s = self.base()
        s["mind"] = mind(notes=[note])
        self.assertAccepted(s)
        s = self.base()
        s["mind"]["notes"][0]["body"] += "y"
        self.assertRejected(s)


if __name__ == "__main__":
    unittest.main()

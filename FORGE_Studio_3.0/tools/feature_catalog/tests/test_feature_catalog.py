"""Tests des Katalog-Werkzeugs: Schema, Abgleich, Nachweisregeln, Ansicht."""
import hashlib
import re
import shutil
import tempfile
import textwrap
import unittest
from pathlib import Path

from .. import analysis, discovery, model, reports, view

ROOT = Path(__file__).resolve().parents[3]


def codes(findings, level=None):
    return [f["code"] for f in findings if level is None or f["level"] == level]


def feature(**over):
    f = {"id": "demo.anlegen", "area": "demo", "group": "demo.g", "title": "Anlegen", "summary": "s", "usage": [],
         "rules": ["Doppelte Nummer wird abgelehnt (`409`)."],
         "technical": {"endpoints": ["POST /api/demo"], "components": []},
         "acceptance": [{"id": "angelegt", "kind": "effekt", "text": "angelegt"},
                        {"id": "doppelt", "kind": "regel", "text": "doppelt", "code": "409"}],
         "evidence": [{"kind": "integration", "file": "tests/test_demo.py", "test": "DemoTest::test_create", "covers": ["angelegt"]},
                      {"kind": "integration", "file": "tests/test_demo.py", "test": "DemoTest::test_duplicate", "covers": ["doppelt"]}],
         "_review": False, "_file": "catalog/features/demo.yaml"}
    f.update(over)
    return f


GOOD_TESTS = '''
class DemoTest:
    def test_create(self):
        r = self.client.post("/api/demo", {"nummer": 1})
        self.assertEqual(r.json()["nummer"], 1)

    def test_duplicate(self):
        r = self.client.post("/api/demo", {"nummer": 1})
        self.assertEqual(r.status, 409)

    def test_without_assertion(self):
        self.client.post("/api/demo", {"nummer": 1})

    def test_status_only(self):
        r = self.client.post("/api/demo", {"nummer": 1})
        self.assertEqual(r.status, 200)

    def test_unrelated(self):
        self.assertEqual(1 + 1, 2)

    def test_duplicate_without_code(self):
        r = self.client.post("/api/demo", {"nummer": 1})
        self.assertFalse(r.json()["ok"])
'''


class Synthetic:
    """A minimal project folder with one test file and optional JUnit report."""

    def __init__(self, tests=GOOD_TESTS, junit=None):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "tests").mkdir()
        (self.root / "tests" / "test_demo.py").write_text(textwrap.dedent(tests))
        self.reports = None
        if junit is not None:
            self.reports = self.root / "reports"
            self.reports.mkdir()
            cases = "".join(f'<testcase classname="tests.test_demo.DemoTest" name="{n}">{body}</testcase>' for n, body in junit.items())
            (self.reports / "unit.xml").write_text(f'<testsuites><testsuite name="t">{cases}</testsuite></testsuites>')

    def run(self, *features, discovered=None, exclusions=None):
        catalog = {"meta": {"exclusions": exclusions or {}}, "features": list(features),
                   "areas": [{"id": "demo", "title": "Demo", "status": "offen", "owns": {"endpoints": ["/api/demo"]}, "groups": []}]}
        disc = discovered or {"endpoints": {"POST /api/demo": {"roles": ["nutzer"]}}, "uiRoutes": {}, "commands": {}, "events": {}, "jobs": {}}
        cases = reports.load(self.reports) if self.reports else None
        return analysis.analyse(self.root, catalog, disc, cases)

    def close(self):
        self.tmp.cleanup()


class RealCatalogTest(unittest.TestCase):
    """katalog.datenmodell und katalog.abgleich am echten Katalog."""

    @classmethod
    def setUpClass(cls):
        cls.catalog, cls.problems = model.load(ROOT)
        cls.discovered = discovery.discover(ROOT)

    def test_real_catalog_read_without_schema_errors(self):
        self.assertEqual(self.problems, [])
        self.assertGreater(len(self.catalog["features"]), 80)

    def test_every_discovered_component_assigned_to_area_and_feature(self):
        findings = analysis.analyse(ROOT, self.catalog, self.discovered)
        self.assertEqual([f for f in findings if f["code"] in ("UNOWNED", "UNASSIGNED")], [])
        self.assertGreater(len(self.discovered["endpoints"]), 40)

    def test_check_never_creates_features(self):
        files = sorted((ROOT / "catalog").rglob("*.yaml"))
        before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
        count = len(self.catalog["features"])
        analysis.analyse(ROOT, self.catalog, self.discovered)
        self.assertEqual(len(self.catalog["features"]), count)
        self.assertEqual({p: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((ROOT / "catalog").rglob("*.yaml"))}, before)


class SchemaTest(unittest.TestCase):
    """katalog.datenmodell, katalog.capability-map: Schemaregeln."""

    def copy_catalog(self):
        tmp = tempfile.TemporaryDirectory()
        shutil.copytree(ROOT / "catalog", Path(tmp.name) / "catalog", ignore=shutil.ignore_patterns("dist"))
        self.addCleanup(tmp.cleanup)
        return Path(tmp.name)

    def test_unknown_feature_field_reported_as_schema_error(self):
        root = self.copy_catalog()
        p = root / "catalog" / "features" / "nodered.yaml"
        p.write_text(re.sub(r"(?m)^(    title: .*\n)", r"\1    farbe: blau\n", p.read_text(), count=1))
        _, problems = model.load(root)
        self.assertTrue(any("unbekanntes Feld 'farbe'" in x for x in problems), problems)

    def test_area_without_valid_layer_reported_as_schema_error(self):
        root = self.copy_catalog()
        p = root / "catalog" / "catalog.yaml"
        p.write_text(p.read_text().replace("    layer: einstieg\n", "    layer: keller\n", 1))
        _, problems = model.load(root)
        self.assertTrue(any("unbekannte oder fehlende Ebene 'keller'" in x for x in problems), problems)


class MatchingTest(unittest.TestCase):
    """katalog.abgleich: Verweise und Aufruferkennung."""

    def test_reference_to_removed_endpoint_reported(self):
        s = Synthetic()
        self.addCleanup(s.close)
        f = feature(technical={"endpoints": ["POST /api/demo", "GET /api/demo/weg"], "components": ["fehlt.py"]})
        found = codes(s.run(f))
        self.assertIn("UNKNOWN_ENDPOINT", found)
        self.assertIn("UNKNOWN_COMPONENT", found)

    def test_calls_with_method_detected_but_not_bare_path_lists(self):
        s = Synthetic(tests='PATHS = ["/api/liste"]\nclient.get("/api/mit-methode")\nserver.request("POST", "/api/explizit")\n')
        self.addCleanup(s.close)
        found = analysis.called_endpoints(s.root)
        self.assertEqual(found, {"GET /api/mit-methode", "POST /api/explizit"})


class EvidenceRulesTest(unittest.TestCase):
    """katalog.nachweise: Regeln für Funktionsnachweise."""

    def test_feature_without_evidence_rejected(self):
        s = Synthetic()
        self.addCleanup(s.close)
        self.assertIn("EVIDENCE_MISSING", codes(s.run(feature(evidence=[]))))

    def test_feature_proven_only_with_passed_test_per_criterion(self):
        ok = '<system-out/>'
        s = Synthetic(junit={"test_create": ok, "test_duplicate": '<failure message="x"/>'})
        self.addCleanup(s.close)
        f = feature()
        found = s.run(f)
        self.assertIn(("ACCEPTANCE_UNCOVERED", "doppelt"), [(x["code"], x["item"]) for x in found])
        self.assertEqual(f["_evidenceStatus"], "teilweise")
        s2 = Synthetic(junit={"test_create": ok, "test_duplicate": ok})
        self.addCleanup(s2.close)
        f2 = feature()
        self.assertEqual(codes(s2.run(f2), analysis.ERROR), [])
        self.assertEqual(f2["_evidenceStatus"], "nachgewiesen")

    def test_failed_skipped_and_missing_results_flagged(self):
        s = Synthetic(junit={"test_create": '<failure message="kaputt"/>', "test_duplicate": '<skipped/>'})
        self.addCleanup(s.close)
        found = codes(s.run(feature()))
        self.assertIn("EVIDENCE_FAILED", found)
        self.assertIn("EVIDENCE_SKIPPED", found)
        s2 = Synthetic(junit={"test_create": ""})
        self.addCleanup(s2.close)
        self.assertIn("EVIDENCE_NOT_RUN", codes(s2.run(feature())))

    def test_test_without_assertion_rejected(self):
        s = Synthetic()
        self.addCleanup(s.close)
        f = feature(evidence=[{"kind": "unit", "file": "tests/test_demo.py", "test": "DemoTest::test_without_assertion", "covers": ["angelegt"]}])
        self.assertIn("EVIDENCE_NO_ASSERTION", codes(s.run(f), analysis.ERROR))

    def test_status_only_and_unrelated_tests_warned(self):
        s = Synthetic()
        self.addCleanup(s.close)
        f = feature(evidence=[{"kind": "unit", "file": "tests/test_demo.py", "test": "DemoTest::test_status_only", "covers": ["angelegt"]},
                              {"kind": "unit", "file": "tests/test_demo.py", "test": "DemoTest::test_unrelated", "covers": ["angelegt"]}])
        found = s.run(f)
        self.assertIn(("EVIDENCE_STATUS_ONLY", "DemoTest::test_status_only"), [(x["code"], x["item"]) for x in found])
        self.assertIn(("EVIDENCE_UNRELATED", "DemoTest::test_unrelated"), [(x["code"], x["item"]) for x in found])
        self.assertNotIn(("EVIDENCE_STATUS_ONLY", "DemoTest::test_unrelated"), [(x["code"], x["item"]) for x in found])

    def test_rule_code_must_be_asserted(self):
        s = Synthetic()
        self.addCleanup(s.close)
        f = feature(evidence=[{"kind": "unit", "file": "tests/test_demo.py", "test": "DemoTest::test_create", "covers": ["angelegt"]},
                              {"kind": "unit", "file": "tests/test_demo.py", "test": "DemoTest::test_duplicate_without_code", "covers": ["doppelt"]}])
        self.assertIn("RULE_CODE_NOT_ASSERTED", codes(s.run(f)))
        f_ok = feature()
        self.assertNotIn("RULE_CODE_NOT_ASSERTED", codes(s.run(f_ok)))

    def test_rule_with_code_requires_rule_criterion(self):
        s = Synthetic()
        self.addCleanup(s.close)
        f = feature(acceptance=[{"id": "angelegt", "kind": "effekt", "text": "x"}],
                    evidence=[{"kind": "unit", "file": "tests/test_demo.py", "test": "DemoTest::test_create", "covers": ["angelegt"]}])
        self.assertIn("RULE_WITHOUT_ACCEPTANCE", codes(s.run(f)))


class ViewTest(unittest.TestCase):
    """katalog.ansicht"""

    def test_built_view_contains_all_features_and_loads_nothing_external(self):
        catalog, problems = model.load(ROOT)
        self.assertEqual(problems, [])
        discovered = discovery.discover(ROOT)
        data = view.build_data(catalog, discovered, analysis.analyse(ROOT, catalog, discovered))
        with tempfile.TemporaryDirectory() as tmp:
            page = view.write(tmp, data).read_text(encoding="utf-8")
            capability = (Path(tmp) / "capability-map.html").read_text(encoding="utf-8")
        for f in catalog["features"]:
            self.assertIn('"id":"%s"' % f["id"], page)
            self.assertIn('"id":"%s"' % f["id"], capability)
        for html in (page, capability):
            self.assertEqual(re.findall(r"""<(?:script|link|img|iframe)[^>]+(?:src|href)=["']?https?:""", html), [])
            self.assertNotIn("@import", html)


if __name__ == "__main__":
    unittest.main()

"""Runs unittest modules and writes a JUnit XML report (standard library only).

Usage: python3 tests/support/junit.py REPORT.xml MODULE [MODULE ...]
classname = <dotted module>.<TestCase class>, name = <test method>.
Skipped tests are reported as <skipped/> and never count as passed.
"""
import importlib
import sys
import time
import traceback
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class Collect(unittest.TestResult):
    def __init__(self):
        super().__init__()
        self.cases, self._t = [], {}

    def startTest(self, test):
        super().startTest(test)
        self._t[test.id()] = time.monotonic()

    def _add(self, test, outcome, detail=""):
        cls = type(test)
        name = getattr(test, "_testMethodName", str(test))
        self.cases.append((cls.__module__ + "." + cls.__name__, name, outcome, detail,
                           time.monotonic() - self._t.get(test.id(), time.monotonic())))

    def addSuccess(self, test):
        super().addSuccess(test)
        self._add(test, "passed")

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._add(test, "failure", self._exc_info_to_string(err, test))

    def addError(self, test, err):
        super().addError(test, err)
        if isinstance(test, unittest.TestCase):
            self._add(test, "error", self._exc_info_to_string(err, test))
        else:  # setUpClass / module errors
            self.cases.append((str(test), "setup", "error", self._exc_info_to_string(err, test), 0.0))

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self._add(test, "skipped", reason)


def main(argv):
    out, modules = Path(argv[0]), argv[1:]
    sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
    suite = unittest.TestSuite()
    result = Collect()
    for m in modules:
        try:
            suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(importlib.import_module(m)))
        except Exception:
            result.cases.append((m, "import", "error", traceback.format_exc(), 0.0))
    suite.run(result)
    root = ET.Element("testsuites")
    ts = ET.SubElement(root, "testsuite", name=out.stem, tests=str(len(result.cases)),
                       failures=str(sum(c[2] == "failure" for c in result.cases)),
                       errors=str(sum(c[2] == "error" for c in result.cases)),
                       skipped=str(sum(c[2] == "skipped" for c in result.cases)))
    for classname, name, outcome, detail, secs in result.cases:
        tc = ET.SubElement(ts, "testcase", classname=classname, name=name, time=f"{secs:.3f}")
        if outcome in ("failure", "error"):
            ET.SubElement(tc, outcome, message=detail.strip().splitlines()[-1][:300] if detail.strip() else outcome).text = detail
        elif outcome == "skipped":
            ET.SubElement(tc, "skipped", message=detail)
    out.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(root).write(out, encoding="utf-8", xml_declaration=True)
    bad = [c for c in result.cases if c[2] in ("failure", "error")]
    for c in bad:
        print(f"FAIL {c[0]}::{c[1]}\n{c[3]}", file=sys.stderr)
    counts = {k: sum(c[2] == k for c in result.cases) for k in ("passed", "failure", "error", "skipped")}
    print(f"{out.name}: " + ", ".join(f"{v} {k}" for k, v in counts.items()))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

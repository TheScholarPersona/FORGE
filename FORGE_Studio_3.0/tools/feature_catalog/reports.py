"""Reads JUnit XML reports (unittest runner, pytest, node --test, Surefire/Failsafe)."""
import re
import xml.etree.ElementTree as ET
from pathlib import Path

PARAM = re.compile(r"\s*\[[^\]]*\]$")


def load(reports_dir):
    """Returns a list of test cases: {classname, name, file, outcome, report}."""
    cases = []
    for path in sorted(Path(reports_dir).rglob("*.xml")):
        try:
            tree = ET.parse(path)
        except ET.ParseError:
            continue
        for tc in tree.iter("testcase"):
            children = {c.tag for c in tc}
            outcome = ("failed" if children & {"failure", "error"} else "skipped" if "skipped" in children else "passed")
            cases.append({"classname": tc.get("classname", ""), "name": tc.get("name", ""), "file": tc.get("file", ""),
                          "outcome": outcome, "report": path.name})
    return cases


def _module(file):
    p = Path(file)
    return ".".join(p.with_suffix("").parts)


def match(cases, file, test):
    """Finds the report entries for one evidence (file + test name)."""
    file = file.replace("\\", "/")
    if file.endswith(".py"):
        module = _module(file)
        cls, _, func = test.rpartition("::")
        hits = [c for c in cases if PARAM.sub("", c["name"]) == func and
                (c["classname"] == f"{module}.{cls}" if cls else (c["classname"] == module or c["classname"].startswith(module + ".")))]
        return hits
    if file.endswith(".java"):
        cls = _module(file.split("src/test/java/")[-1]) if "src/test/java/" in file else _module(file).split(".")[-1]
        return [c for c in cases if (c["classname"] == cls or c["classname"].endswith("." + cls) or c["classname"].startswith(cls + "$"))
                and PARAM.sub("", c["name"]) in (test, test + "()")]
    return [c for c in cases if c["file"].replace("\\", "/").endswith("/" + file) and PARAM.sub("", c["name"]) == test]


def outcome(hits):
    """passed only if every instance passed (parameterised tests included)."""
    if not hits:
        return "not-run"
    if any(h["outcome"] == "failed" for h in hits):
        return "failed"
    if any(h["outcome"] == "skipped" for h in hits):
        return "skipped"
    return "passed"

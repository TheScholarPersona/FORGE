"""Check rules (section 5.1 of the catalogue guide). Reports only, never creates features."""
import re
from pathlib import Path

from . import reports, testbody

ERROR, WARNING, NOTE = "Fehler", "Warnung", "Hinweis"
CODE = re.compile(r"`([0-9]{3}|[A-Z][A-Z0-9_]{2,})`")
UNKNOWN = {"endpoints": "UNKNOWN_ENDPOINT", "events": "UNKNOWN_EVENT", "jobs": "UNKNOWN_JOB",
           "commands": "UNKNOWN_COMMAND", "uiRoutes": "UNKNOWN_UIROUTE"}
KIND_TITLE = {"endpoints": "Endpunkt", "events": "Ereignis", "jobs": "Job", "commands": "Befehl", "uiRoutes": "Seite"}


def finding(code, level, message, feature=None, item=None):
    return {"code": code, "level": level, "message": message, "feature": feature, "item": item}


def _path_of(kind, item):
    return item.split(" ", 1)[1] if kind == "endpoints" else item


def owns(prefix, kind, item):
    """Prefix rule: '/v1/a' matches '/v1/a' and '/v1/a/…', never '/v1/a-b'."""
    value = _path_of(kind, item)
    sep = {"endpoints": "/", "events": ".", "commands": ":"}.get(kind)
    if sep is None or prefix == sep:  # "/" owns only the root page, not every path
        return value == prefix
    return value == prefix or value.startswith(prefix.rstrip(sep) + sep)


def feature_refs(f):
    t = f.get("technical", {}) or {}
    ev = t.get("events", {}) or {}
    return {
        "endpoints": list(t.get("endpoints", [])),
        "uiRoutes": list(t.get("uiRoutes", [])),
        "commands": list(t.get("commands", [])),
        "jobs": list(t.get("jobs", [])),
        "events": list(ev.get("emits", [])) + list(ev.get("consumes", [])),
    }


def owner_of(areas, kind, item):
    hits = [a["id"] for a in areas for p in (a.get("owns", {}) or {}).get(kind, []) if owns(p, kind, item)]
    return sorted(set(hits))


def evidence_status(f):
    """nachgewiesen | teilweise | fehlt (set by analyse; falls back to a static view)."""
    if "_evidenceStatus" in f:
        return f["_evidenceStatus"]
    criteria = [a["id"] for a in f.get("acceptance", []) or []]
    covered = {c for e in f.get("evidence", []) or [] for c in e.get("covers", []) or []}
    if not f.get("evidence"):
        return "fehlt"
    return "nachgewiesen" if criteria and all(c in covered for c in criteria) else "teilweise"


def _tokens(f):
    """Strings that tie a test to this feature: endpoint paths, component names, commands, events."""
    t = f.get("technical", {}) or {}
    out = set()
    for e in t.get("endpoints", []):
        out.add(e.split(" ", 1)[-1])
    for c in t.get("components", []):
        out.add(Path(c).stem)
        out.add(Path(c).name)
    for c in t.get("commands", []):
        out.add(c.split(":", 1)[-1])
    for r in t.get("uiRoutes", []):  # a page of the feature, as opened in browser tests: navigate('views')
        out.update({f"'{r}'", f'"{r}"'})
    ev = t.get("events", {}) or {}
    out.update(ev.get("emits", []) + ev.get("consumes", []))
    return {x for x in out if len(x) > 2}


def _related(root, f, e, body):
    text = body.full_text
    tokens = _tokens(f)
    if any(tok in text for tok in tokens):
        return True
    if e["file"].endswith((".js", ".mjs", ".cjs", ".ts")):
        stems = {Path(c).stem for c in (f.get("technical", {}) or {}).get("components", [])}
        for name, stem in testbody.requires(Path(root) / e["file"]).items():
            if stem in stems and re.search(r"(?<![\w$])" + re.escape(name) + r"(?![\w$])", text):
                return True
    return False


CALL = re.compile(r"""[._](get|post|put|patch|delete)\(\s*f?["'](/[^"'?{\s]*)""", re.I)
CALL_EXPLICIT = re.compile(r"""request\(\s*["'](GET|POST|PUT|PATCH|DELETE)["']\s*,\s*f?["'](/[^"'?{\s]*)""")


def called_endpoints(root):
    """Endpoints that some test calls with an explicit method (heuristic). Bare path lists do not count."""
    found = set()
    for path in list(Path(root, "tests").rglob("*.py")) + list(Path(root, "tests").rglob("*.js")):
        text = path.read_text(encoding="utf-8")
        for method, p in CALL.findall(text) + CALL_EXPLICIT.findall(text):
            found.add(f"{method.upper()} {p}")
    return found


def analyse(root, catalog, discovered, cases=None):
    """cases: JUnit test cases (reports.load) or None for a static check."""
    root = Path(root)
    out = []
    areas = catalog["areas"]
    area_by_id = {a["id"]: a for a in areas}
    features = catalog["features"]
    by_id = {f["id"]: f for f in features}
    exclusions = catalog["meta"].get("exclusions", {}) or {}
    excluded = {k: {x["item"] for x in v} for k, v in exclusions.items()}

    referenced = {k: set() for k in UNKNOWN}
    for f in features:
        for kind, items in feature_refs(f).items():
            referenced[kind].update(items)
            for item in items:
                if item not in discovered[kind]:
                    out.append(finding(UNKNOWN[kind], ERROR, f"{KIND_TITLE[kind]} {item!r} wurde im Code nicht gefunden", f["id"], item))
        for comp in (f.get("technical", {}) or {}).get("components", []):
            if not (root / comp).exists():
                out.append(finding("UNKNOWN_COMPONENT", ERROR, f"Quelldatei {comp!r} fehlt", f["id"], comp))
        for dep in f.get("dependsOn", []) or []:
            if dep not in by_id:
                out.append(finding("UNKNOWN_DEPENDENCY", ERROR, f"dependsOn verweist auf unbekanntes Feature {dep!r}", f["id"], dep))

    for kind, items in excluded.items():
        for item in items:
            if item not in discovered.get(kind, {}):
                out.append(finding(UNKNOWN[kind], ERROR, f"Ausnahme für nicht vorhandenen {KIND_TITLE[kind]} {item!r}", None, item))

    for kind, items in discovered.items():
        for item in items:
            owners = owner_of(areas, kind, item)
            if not owners:
                out.append(finding("UNOWNED", ERROR, f"{KIND_TITLE[kind]} {item!r} beansprucht kein Bereich", None, item))
            elif len(owners) > 1:
                out.append(finding("UNOWNED", ERROR, f"{KIND_TITLE[kind]} {item!r} beanspruchen mehrere Bereiche: {', '.join(owners)}", None, item))
            if item not in referenced[kind] and item not in excluded.get(kind, set()):
                done = any(area_by_id[o]["status"] == "katalogisiert" for o in owners)
                out.append(finding("UNASSIGNED", ERROR if done else NOTE,
                                   f"{KIND_TITLE[kind]} {item!r} ist keinem Feature zugeordnet", None, item))

    for f in features:
        # Review entries get the same evaluation for the view, but their findings are not errors.
        sink = [] if f.get("_review") else out
        acc = f.get("acceptance", []) or []
        kinds = {a["kind"] for a in acc}
        kinds_by_id = {a["id"]: a["kind"] for a in acc}
        if "effekt" not in kinds:
            sink.append(finding("ACCEPTANCE_MISSING", ERROR, "kein Akzeptanzkriterium der Art effekt", f["id"]))
        rule_codes = {c for r in f.get("rules", []) or [] for c in CODE.findall(r)}
        accepted = {str(a.get("code")) for a in acc if a["kind"] == "regel" and a.get("code")}
        for code in sorted(rule_codes - accepted):
            sink.append(finding("RULE_WITHOUT_ACCEPTANCE", ERROR, f"Regel mit Code {code} hat kein Kriterium der Art regel mit code", f["id"], code))
        ids = {a["id"] for a in acc}
        evidence = f.get("evidence", []) or []
        if not evidence:
            sink.append(finding("EVIDENCE_MISSING", ERROR, "kein Nachweis eingetragen", f["id"]))
            f["_evidenceStatus"] = "fehlt"
            continue
        covered, passed, bodies = set(), set(), {}
        for e in evidence:
            covers = [c for c in e.get("covers", []) or [] if c in ids]
            unknown = [c for c in e.get("covers", []) or [] if c not in ids]
            if not e.get("covers") or unknown:
                sink.append(finding("EVIDENCE_UNLINKED", ERROR, f"Nachweis {e['test']!r} ohne gültiges covers ({', '.join(unknown) or 'leer'})", f["id"], e["test"]))
            body = testbody.extract(root, e["file"], e["test"])
            if body is None:
                sink.append(finding("UNKNOWN_TEST", ERROR, f"Test {e['test']!r} nicht in {e['file']} gefunden", f["id"], e["test"]))
                e["_result"] = "unbekannt"
                continue
            bodies[e["test"]] = body
            if not body.assertions:
                sink.append(finding("EVIDENCE_NO_ASSERTION", ERROR, f"Test {e['test']!r} enthält keine Zusicherung", f["id"], e["test"]))
            elif any(kinds_by_id[c] == "effekt" for c in covers) and testbody.status_only(body.assertions):
                sink.append(finding("EVIDENCE_STATUS_ONLY", WARNING, f"Test {e['test']!r} sichert nur Status oder Existenz zu – Review nötig", f["id"], e["test"]))
            if not _related(root, f, e, body):
                sink.append(finding("EVIDENCE_UNRELATED", WARNING, f"Test {e['test']!r} berührt keinen Bestandteil des Features – Review nötig", f["id"], e["test"]))
            covered.update(covers)
            if cases is None:
                e["_result"] = "nicht geprüft"
                passed.update(covers)
                continue
            result = reports.outcome(reports.match(cases, e["file"], e["test"]))
            e["_result"] = result
            if result == "passed":
                if body.assertions:
                    passed.update(covers)
            elif result == "failed":
                sink.append(finding("EVIDENCE_FAILED", ERROR, f"Test {e['test']!r} ist im letzten Lauf fehlgeschlagen", f["id"], e["test"]))
            elif result == "skipped":
                sink.append(finding("EVIDENCE_SKIPPED", ERROR, f"Test {e['test']!r} wurde übersprungen – zählt nicht als bestanden", f["id"], e["test"]))
            else:
                sink.append(finding("EVIDENCE_NOT_RUN", ERROR, f"Test {e['test']!r} kommt in keinem Testbericht vor", f["id"], e["test"]))
        for a in acc:
            if a["kind"] == "regel" and a.get("code"):
                code = re.compile(r"(?<![\w])" + re.escape(str(a["code"])) + r"(?![\w])")
                covering = [bodies[e["test"]] for e in evidence if a["id"] in (e.get("covers") or []) and e["test"] in bodies]
                if covering and not any(code.search(x) for b in covering for x in b.assertions):
                    sink.append(finding("RULE_CODE_NOT_ASSERTED", ERROR, f"Kriterium {a['id']!r}: kein Test sichert den Code {a['code']} zu", f["id"], a["id"]))
            if a["id"] not in covered:
                sink.append(finding("ACCEPTANCE_UNCOVERED", ERROR, f"Kriterium {a['id']!r} hat keinen Nachweis", f["id"], a["id"]))
            elif a["id"] not in passed:
                sink.append(finding("ACCEPTANCE_UNCOVERED", ERROR, f"Kriterium {a['id']!r} hat keinen bestandenen Nachweis", f["id"], a["id"]))
        f["_evidenceStatus"] = "nachgewiesen" if ids and ids <= passed else "teilweise"
    tested = called_endpoints(root)
    for item in discovered.get("endpoints", {}):
        if item not in tested and item not in excluded.get("endpoints", set()):
            out.append(finding("ENDPOINT_UNTESTED", WARNING, f"Kein Test ruft {item!r} erkennbar auf", None, item))
    order = {ERROR: 0, WARNING: 1, NOTE: 2}
    out.sort(key=lambda x: (order[x["level"]], x["code"], x["feature"] or "", x["item"] or ""))
    return out

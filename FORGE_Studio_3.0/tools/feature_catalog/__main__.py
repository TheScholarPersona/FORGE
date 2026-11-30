"""CLI: python3 -m feature_catalog check | build [--out DIR] [--json] [--root DIR]

Run from the FORGE folder with PYTHONPATH=tools.
"""
import argparse
import json
import sys
from pathlib import Path

from . import analysis, discovery, model, reports, view

DEFAULT_ROOT = Path(__file__).resolve().parents[2]


def run(root, reports_dir=None):
    catalog, problems = model.load(root)
    if problems or catalog is None:
        return catalog, None, [analysis.finding("SCHEMA", analysis.ERROR, p) for p in problems]
    discovered = discovery.discover(root)
    cases = reports.load(reports_dir) if reports_dir else None
    if catalog is not None:
        catalog["reports"] = None if cases is None else {"dir": str(reports_dir), "cases": len(cases),
                                                           "files": sorted({c["report"] for c in cases})}
    return catalog, discovered, analysis.analyse(root, catalog, discovered, cases)


def report(findings, as_json):
    if as_json:
        print(json.dumps(findings, ensure_ascii=False, indent=1))
        return
    by_code = {}
    for f in findings:
        by_code.setdefault((f["level"], f["code"]), []).append(f)
    for (level, code), items in by_code.items():
        print(f"\n{level} {code} ({len(items)})")
        for f in items[:12]:
            where = f["feature"] or f["item"] or ""
            print(f"  {where}: {f['message']}" if f["feature"] else f"  {f['message']}")
        if len(items) > 12:
            print(f"  … und {len(items) - 12} weitere")
    levels = {}
    for f in findings:
        levels[f["level"]] = levels.get(f["level"], 0) + 1
    print("\nErgebnis: " + (", ".join(f"{n} {lvl}" for lvl, n in levels.items()) or "keine Befunde"))


def main(argv=None):
    p = argparse.ArgumentParser(prog="feature_catalog", description="Feature-Katalog prüfen und Ansicht erzeugen")
    p.add_argument("command", choices=("check", "build"))
    p.add_argument("--root", default=str(DEFAULT_ROOT), help="FORGE-Ordner (Standard: zwei Ebenen über dem Werkzeug)")
    p.add_argument("--out", default=None, help="Zielordner für build (Standard: catalog/dist)")
    p.add_argument("--reports", default=None, help="Ordner mit JUnit-Berichten (*.xml) des letzten Testlaufs")
    p.add_argument("--json", action="store_true", help="Befunde als JSON ausgeben")
    a = p.parse_args(argv)
    root = Path(a.root).resolve()
    reports_dir = Path(a.reports).resolve() if a.reports else None
    if reports_dir and not reports_dir.is_dir():
        p.error(f"Berichtsordner {reports_dir} fehlt")
    if not reports_dir:
        print("Statische Prüfung ohne Testberichte: Nachweise gelten nicht als bestanden geprüft.", file=sys.stderr)
    catalog, discovered, findings = run(root, reports_dir)
    if reports_dir and catalog and catalog.get("reports"):
        r = catalog["reports"]
        print(f"Testberichte: {r['cases']} Testfälle aus {len(r['files'])} Datei(en) in {reports_dir}", file=sys.stderr)
    if a.command == "build":
        if discovered is None:
            report(findings, a.json)
            print("Ansicht nicht erzeugt: Katalog ist ungültig.", file=sys.stderr)
            return 2
        out = view.write(a.out or root / "catalog" / "dist", view.build_data(catalog, discovered, findings))
        print(f"Ansicht: {out}\nCapability Map: {out.with_name('capability-map.html')}", file=sys.stderr)
        report(findings, a.json)
        return 0
    report(findings, a.json)
    return 1 if any(f["level"] == analysis.ERROR for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main())

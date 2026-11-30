"""Builds catalog.json and the standalone HTML view."""
import datetime
import json
from pathlib import Path

from .analysis import evidence_status, feature_refs

TEMPLATE = Path(__file__).with_name("view_template.html")
MAP_TEMPLATE = Path(__file__).with_name("map_template.html")


def _strip(f):
    return {k: v for k, v in f.items() if not k.startswith("_")}


def build_data(catalog, discovered, findings):
    meta = catalog["meta"]
    per_feature = {}
    for x in findings:
        if x["feature"]:
            per_feature.setdefault(x["feature"], []).append({"code": x["code"], "level": x["level"], "message": x["message"]})
    features = []
    area_order = {a["id"]: i for i, a in enumerate(catalog["areas"])}
    ordered = sorted(catalog["features"], key=lambda f: (bool(f.get("_review")), area_order.get(f.get("area"), len(area_order))))
    for f in ordered:
        refs = feature_refs(f)
        roles = set()
        for kind, items in refs.items():
            for item in items:
                roles.update(discovered[kind].get(item, {}).get("roles", []))
        tech = dict(f.get("technical", {}) or {})
        tech["endpoints"] = [{"id": e, **{k: v for k, v in discovered["endpoints"].get(e, {}).items() if k in ("roles", "sources")}}
                             for e in refs["endpoints"]]
        item = _strip(f)
        item["evidence"] = [{**{k: v for k, v in e.items() if not k.startswith("_")}, "result": e.get("_result", "nicht geprüft")}
                            for e in f.get("evidence", []) or []]
        passed = {c for e in f.get("evidence", []) or [] if e.get("_result") in ("passed", "nicht geprüft") for c in e.get("covers", [])}
        item.update(
            review=bool(f.get("_review")),
            file=f["_file"],
            channels=sorted({u["channel"] for u in f.get("usage", [])}),
            roles=sorted(roles) or (["nutzer"] if any(u["channel"] in ("web", "apple") for u in f.get("usage", [])) else []),
            evidenceStatus=evidence_status(f),
            acceptance=[dict(a, covered=a["id"] in passed) for a in f.get("acceptance", [])],
            technical=tech,
            findings=per_feature.get(f["id"], []),
        )
        features.append(item)
    counts = {}
    for x in findings:
        counts[x["level"]] = counts.get(x["level"], 0) + 1
    discovered_total = {k: len(v) for k, v in discovered.items()}
    assigned = {k: sum(1 for i in v if any(i in feature_refs(f)[k] for f in catalog["features"])) for k, v in discovered.items()}
    return {
        "title": meta["title"],
        "generated": datetime.datetime.now().astimezone().isoformat(timespec="minutes"),
        "channels": meta["channels"],
        "roles": meta["roles"],
        "layers": meta.get("layers", []),
        "areas": [{k: v for k, v in a.items()} for a in catalog["areas"]],
        "features": features,
        "findings": findings,
        "stats": {
            "features": len([f for f in features if not f["review"]]),
            "review": len([f for f in features if f["review"]]),
            "areas": len(catalog["areas"]),
            "areasDone": len([a for a in catalog["areas"] if a["status"] == "katalogisiert"]),
            "evidence": {s: len([f for f in features if not f["review"] and f["evidenceStatus"] == s]) for s in ("nachgewiesen", "teilweise", "fehlt")},
            "criteria": sum(len(f["acceptance"]) for f in features),
            "discovered": discovered_total,
            "assigned": assigned,
            "findings": counts,
            "reportsRead": bool(catalog.get("reports")),
            "reports": catalog.get("reports"),
        },
    }


def render(data, template=TEMPLATE):
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    html = template.read_text(encoding="utf-8")
    return html.replace("__CATALOG_TITLE__", data["title"]).replace("__CATALOG_DATA__", payload)


def write(out_dir, data):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "catalog.json").write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (out / "feature-katalog.html").write_text(render(data), encoding="utf-8")
    (out / "capability-map.html").write_text(render(data, MAP_TEMPLATE), encoding="utf-8")
    return out / "feature-katalog.html"

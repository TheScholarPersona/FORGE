"""Loads catalog/ into plain dicts after a strict schema check."""
from pathlib import Path

from . import schema, yamlish


def _read(path, root):
    rel = path.relative_to(root).as_posix()
    try:
        return yamlish.load(path.read_text(encoding="utf-8"), rel), rel, []
    except yamlish.YamlError as e:
        return None, rel, [f"{e}"]


def load(root):
    """Returns (catalog, problems). catalog is None if the base file is unusable."""
    root = Path(root)
    base = root / "catalog" / "catalog.yaml"
    problems = []
    data, rel, errs = _read(base, root)
    problems += errs
    if data is None:
        return None, problems
    problems += schema.check_catalog(data, rel)
    areas = {a.get("id"): a for a in data.get("areas", []) if isinstance(a, dict)}
    groups = {g.get("id"): a.get("id") for a in areas.values() for g in a.get("groups", []) if isinstance(g, dict)}
    channels = {c.get("id") for c in data.get("channels", []) if isinstance(c, dict)}
    features, seen_files = [], set()
    for path in sorted((root / "catalog" / "features").glob("*.yaml")):
        fdata, frel, errs = _read(path, root)
        problems += errs
        if fdata is None:
            continue
        found = schema.check_feature_file(fdata, frel)
        problems += found
        if not isinstance(fdata, dict):
            continue
        area = fdata.get("area")
        if area not in areas:
            problems.append(f"{frel}: area: unbekannter Bereich {area!r}")
        if path.stem != area:
            problems.append(f"{frel}: Dateiname muss dem Bereich entsprechen ({area}.yaml)")
        seen_files.add(area)
        for f in fdata.get("features", []) or []:
            if isinstance(f, dict):
                features.append(dict(f, area=area, _file=frel, _review=False))
    review_path = root / "catalog" / "review.yaml"
    if review_path.exists():
        rdata, rrel, errs = _read(review_path, root)
        problems += errs
        if rdata is not None:
            problems += schema.check_review_file(rdata, rrel)
            for f in (rdata or {}).get("features", []) or []:
                if isinstance(f, dict):
                    features.append(dict(f, _file=rrel, _review=True))
    ids = {}
    for f in features:
        fid, where = f.get("id"), f["_file"]
        if fid in ids:
            problems.append(f"{where}: Feature-ID {fid!r} doppelt (auch in {ids[fid]})")
        ids[fid] = where
        area = f.get("area")
        if isinstance(fid, str) and isinstance(area, str) and not fid.startswith(area + "."):
            problems.append(f"{where}: {fid}: ID muss mit '{area}.' beginnen")
        if groups.get(f.get("group")) != area:
            problems.append(f"{where}: {fid}: Gruppe {f.get('group')!r} gehört nicht zum Bereich {area!r}")
        for u in f.get("usage", []) or []:
            if isinstance(u, dict) and u.get("channel") not in channels:
                problems.append(f"{where}: {fid}: unbekannter Bedienweg {u.get('channel')!r}")
    catalog = {"meta": data, "areas": list(areas.values()), "features": features}
    return catalog, problems

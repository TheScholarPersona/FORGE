"""Strict schema for catalog/ (unknown keys are errors, like extra="forbid")."""
import re

ID = re.compile(r"^[a-z0-9][a-z0-9.-]*$")
AREA_STATUS = ("offen", "katalogisiert")
REVIEW_STATE = ("unvollstaendig", "deaktiviert", "nicht-nachgewiesen")
ACCEPTANCE_KIND = ("effekt", "regel")
EVIDENCE_KIND = ("unit", "integration", "e2e", "scenario", "ui", "manual-review")
OWN_KINDS = ("endpoints", "events", "jobs", "commands", "uiRoutes")


class SchemaErrors(Exception):
    def __init__(self, problems):
        super().__init__("\n".join(problems))
        self.problems = problems


class _Check:
    def __init__(self, where):
        self.where, self.problems = where, []

    def fail(self, path, msg):
        self.problems.append(f"{self.where}: {path}: {msg}")

    def obj(self, value, path, required, optional=()):
        if not isinstance(value, dict):
            self.fail(path, "Objekt erwartet")
            return False
        for k in required:
            if k not in value:
                self.fail(path, f"Pflichtfeld '{k}' fehlt")
        for k in value:
            if k not in required and k not in optional:
                self.fail(path, f"unbekanntes Feld '{k}'")
        return True

    def text(self, value, path, empty=False):
        if not isinstance(value, str) or (not empty and not value.strip()):
            self.fail(path, "Text erwartet")

    def ident(self, value, path):
        if not isinstance(value, str) or not ID.match(value):
            self.fail(path, f"ungültige ID {value!r} (a-z, 0-9, Punkt, Bindestrich)")

    def texts(self, value, path):
        if not isinstance(value, list):
            self.fail(path, "Liste erwartet")
            return []
        for i, v in enumerate(value):
            self.text(v, f"{path}[{i}]")
        return value

    def items(self, value, path):
        if not isinstance(value, list):
            self.fail(path, "Liste erwartet")
            return []
        return value

    def choice(self, value, path, options):
        if value not in options:
            self.fail(path, f"{value!r} ist keiner von {', '.join(options)}")


def check_catalog(data, where="catalog/catalog.yaml"):
    c = _Check(where)
    if c.obj(data, "", ("schemaVersion", "title", "channels", "roles", "areas"), ("services", "exclusions", "comparisons", "layers")):
        if data.get("schemaVersion") != 1:
            c.fail("schemaVersion", "nur Version 1 wird unterstützt")
        c.text(data.get("title"), "title")
        layers = set()
        for i, x in enumerate(c.items(data.get("layers", []), "layers")):
            if c.obj(x, f"layers[{i}]", ("id", "title", "summary")):
                c.ident(x["id"], f"layers[{i}].id")
                c.text(x["title"], f"layers[{i}].title")
                c.text(x["summary"], f"layers[{i}].summary")
                layers.add(x["id"])
        for key in ("channels", "roles", "services"):
            for i, x in enumerate(c.items(data.get(key, []), key)):
                if c.obj(x, f"{key}[{i}]", ("id", "title")):
                    c.ident(x["id"], f"{key}[{i}].id")
                    c.text(x["title"], f"{key}[{i}].title")
        for i, a in enumerate(c.items(data.get("areas"), "areas")):
            p = f"areas[{i}]"
            if not c.obj(a, p, ("id", "title", "summary", "status", "owns", "groups"), ("layer",)):
                continue
            c.ident(a["id"], p + ".id")
            if layers and a.get("layer") not in layers:
                c.fail(p + ".layer", f"unbekannte oder fehlende Ebene {a.get('layer')!r}")
            c.text(a["title"], p + ".title")
            c.text(a["summary"], p + ".summary")
            c.choice(a["status"], p + ".status", AREA_STATUS)
            if c.obj(a["owns"], p + ".owns", (), OWN_KINDS):
                for k, v in a["owns"].items():
                    c.texts(v, f"{p}.owns.{k}")
            for j, g in enumerate(c.items(a["groups"], p + ".groups")):
                if c.obj(g, f"{p}.groups[{j}]", ("id", "title", "summary")):
                    c.ident(g["id"], f"{p}.groups[{j}].id")
                    if isinstance(g["id"], str) and not g["id"].startswith(str(a["id"]) + "."):
                        c.fail(f"{p}.groups[{j}].id", f"muss mit '{a['id']}.' beginnen")
                    c.text(g["title"], f"{p}.groups[{j}].title")
                    c.text(g["summary"], f"{p}.groups[{j}].summary")
        if c.obj(data.get("exclusions", {}), "exclusions", (), OWN_KINDS):
            for k, v in data.get("exclusions", {}).items():
                for j, x in enumerate(c.items(v, f"exclusions.{k}")):
                    if c.obj(x, f"exclusions.{k}[{j}]", ("item", "reason")):
                        c.text(x["item"], f"exclusions.{k}[{j}].item")
                        c.text(x["reason"], f"exclusions.{k}[{j}].reason")
    return c.problems


FEATURE_REQUIRED = ("id", "title", "group", "summary", "usage", "acceptance", "evidence")
FEATURE_OPTIONAL = ("description", "rules", "dependsOn", "technical", "comparisons", "settings")
TECH_KEYS = ("service", "components", "endpoints", "uiRoutes", "commands", "events", "jobs", "notes")


def check_feature(c, f, p, review=False):
    required = FEATURE_REQUIRED + (("area", "state", "reason") if review else ())
    if not c.obj(f, p, required, FEATURE_OPTIONAL):
        return
    c.ident(f["id"], p + ".id")
    for k in ("title", "summary"):
        c.text(f[k], f"{p}.{k}")
    if "description" in f:
        c.text(f["description"], p + ".description")
    if review:
        c.choice(f["state"], p + ".state", REVIEW_STATE)
        c.text(f["reason"], p + ".reason")
    for i, u in enumerate(c.items(f["usage"], p + ".usage")):
        if c.obj(u, f"{p}.usage[{i}]", ("channel", "text")):
            c.text(u["text"], f"{p}.usage[{i}].text")
    if not f["usage"]:
        c.fail(p + ".usage", "mindestens ein Bedienweg")
    c.texts(f.get("rules", []), p + ".rules")
    c.texts(f.get("dependsOn", []), p + ".dependsOn")
    tech = f.get("technical", {})
    if c.obj(tech, p + ".technical", (), TECH_KEYS):
        for k in ("components", "endpoints", "uiRoutes", "commands", "jobs", "notes"):
            c.texts(tech.get(k, []), f"{p}.technical.{k}")
        ev = tech.get("events", {"emits": [], "consumes": []})
        if c.obj(ev, p + ".technical.events", (), ("emits", "consumes")):
            for k in ("emits", "consumes"):
                c.texts(ev.get(k, []), f"{p}.technical.events.{k}")
    ids = set()
    for i, a in enumerate(c.items(f["acceptance"], p + ".acceptance")):
        q = f"{p}.acceptance[{i}]"
        if c.obj(a, q, ("id", "kind", "text"), ("code",)):
            c.ident(a["id"], q + ".id")
            if a["id"] in ids:
                c.fail(q + ".id", f"doppelte Kriteriums-ID {a['id']!r}")
            ids.add(a["id"])
            c.choice(a["kind"], q + ".kind", ACCEPTANCE_KIND)
            c.text(a["text"], q + ".text")
            if "code" in a:
                c.text(a["code"], q + ".code")
                if a["kind"] != "regel":
                    c.fail(q + ".code", "code nur bei kind: regel")
    for i, e in enumerate(c.items(f["evidence"], p + ".evidence")):
        q = f"{p}.evidence[{i}]"
        if c.obj(e, q, ("kind", "file", "test", "covers")):
            c.choice(e["kind"], q + ".kind", EVIDENCE_KIND)
            c.text(e["file"], q + ".file")
            c.text(e["test"], q + ".test")
            c.texts(e["covers"], q + ".covers")


def check_feature_file(data, where):
    c = _Check(where)
    if c.obj(data, "", ("area", "features")):
        c.ident(data["area"], "area")
        for i, f in enumerate(c.items(data["features"], "features")):
            check_feature(c, f, f"features[{i}]")
    return c.problems


def check_review_file(data, where):
    c = _Check(where)
    if c.obj(data, "", ("features",)):
        for i, f in enumerate(c.items(data["features"], "features")):
            check_feature(c, f, f"features[{i}]", review=True)
    return c.problems

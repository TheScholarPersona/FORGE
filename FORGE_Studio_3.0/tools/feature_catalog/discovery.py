"""Reads FORGE components from the code without changing or importing it.

Detected component kinds:
  endpoints  "GET /api/sync" from the HTTP handlers (Python ast)
  uiRoutes   page names of the web UI (ui.page==='…' in the portable HTML)
  commands   CLI sub-commands and server options (argparse calls, Python ast)
  events     event-bus kinds written by the server (Python ast)

Each endpoint also carries the access role derived from the guard that
precedes it in the handler (browser login vs. Node-RED bearer token).
"""
import ast
import re
from pathlib import Path

HANDLER_FILES = ("FORGE_Server.py", "FORGE_NodeRED.py", "FORGE_Hardened.py")
AGENT_FILE = "agent_gateway.py"
AGENT_PREFIX = "/api/agents/"
HTML_FILE = "FORGE_Studio_1.0.html"
CLI_FILES = {"platform_hardening.py": "platform_hardening", "FORGE_Server.py": "server"}
EVENT_FILE = "FORGE_Server.py"

ROLE_USER = "nutzer"         # browser login (Basic auth / loopback) + CSRF checks
ROLE_AUTOMATION = "automation"  # Node-RED bearer token, no browser origin
ROLE_OPERATOR = "betrieb"     # command line on the Mac

METHODS = {"do_GET": "GET", "do_POST": "POST", "delta_post": "POST", "save_permissions": "POST"}


def _consts(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        return [e.value for e in node.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)]
    return []


def _path_strings(compare):
    found = []
    for part in [compare.left, *compare.comparators]:
        found += [v for v in _consts(part) if v.startswith("/")]
    return found


def _is_machine_guard(stmt):
    """`if not self.machine(): return` switches the remaining body to the token role."""
    if not isinstance(stmt, ast.If):
        return False
    t = stmt.test
    return (isinstance(t, ast.UnaryOp) and isinstance(t.op, ast.Not) and isinstance(t.operand, ast.Call)
            and isinstance(t.operand.func, ast.Attribute) and t.operand.func.attr == "machine")


def _walk_role(stmts, role, out, method, source):
    for stmt in stmts:
        if _is_machine_guard(stmt):
            role = ROLE_AUTOMATION
            continue
        for node in ast.walk(stmt):
            if isinstance(node, ast.Compare):
                for path in _path_strings(node):
                    key = f"{method} {path}"
                    out.setdefault(key, {"id": key, "method": method, "path": path, "roles": set(), "sources": set()})
                    out[key]["roles"].add(role)
                    out[key]["sources"].add(source)


def _handler_endpoints(root, out):
    for name in HANDLER_FILES:
        tree = ast.parse((root / name).read_text(encoding="utf-8"), name)
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name in METHODS:
                _walk_role(node.body, ROLE_USER, out, METHODS[node.name], name)
        # save_permissions is dispatched from do_POST by a fixed route
    return out


def _agent_endpoints(root, out):
    tree = ast.parse((root / AGENT_FILE).read_text(encoding="utf-8"), AGENT_FILE)
    handle = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "handle")
    for node in ast.walk(handle):
        if not isinstance(node, ast.If):
            continue
        t = node.test
        if isinstance(t, ast.UnaryOp) and isinstance(t.op, ast.Not) and isinstance(t.operand, ast.Name) and t.operand.id == "post":
            for method, body in (("GET", node.body), ("POST", node.orelse)):
                for sub in body:
                    for c in ast.walk(sub):
                        if isinstance(c, ast.Compare) and isinstance(c.left, ast.Name) and c.left.id == "route":
                            for comp in c.comparators:
                                for v in _consts(comp):
                                    path = AGENT_PREFIX + v
                                    key = f"{method} {path}"
                                    out.setdefault(key, {"id": key, "method": method, "path": path, "roles": set(), "sources": set()})
                                    out[key]["roles"].add(ROLE_USER)
                                    out[key]["sources"].add(AGENT_FILE)
    return out


def endpoints(root):
    out = {}
    _handler_endpoints(root, out)
    _agent_endpoints(root, out)
    for e in out.values():
        e["roles"] = sorted(e["roles"])
        e["sources"] = sorted(e["sources"])
    return dict(sorted(out.items()))


def ui_routes(root):
    html = (root / HTML_FILE).read_text(encoding="utf-8")
    names = sorted(set(re.findall(r"ui\.page===['\"]([a-z][a-z-]*)['\"]", html)))
    return {n: {"id": n, "roles": [ROLE_USER], "sources": [HTML_FILE]} for n in names}


def commands(root):
    out = {}
    for name, prefix in CLI_FILES.items():
        tree = ast.parse((root / name).read_text(encoding="utf-8"), name)
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.args):
                continue
            first = node.args[0]
            if not (isinstance(first, ast.Constant) and isinstance(first.value, str)):
                continue
            if node.func.attr == "add_parser":
                cid = f"{prefix}:{first.value}"
            elif node.func.attr == "add_argument" and prefix == "server" and first.value.startswith("--"):
                cid = f"{prefix}:{first.value}"
            else:
                continue
            out[cid] = {"id": cid, "roles": [ROLE_OPERATOR], "sources": [name]}
        # sub-commands created in a loop: for cmd in ('snapshot', …): s.add_parser(cmd)
        for node in ast.walk(tree):
            if isinstance(node, ast.For) and isinstance(node.target, ast.Name):
                values = _consts(node.iter)
                uses = any(isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute) and c.func.attr == "add_parser"
                           and c.args and isinstance(c.args[0], ast.Name) and c.args[0].id == node.target.id
                           for c in ast.walk(node))
                if uses:
                    for v in values:
                        cid = f"{prefix}:{v}"
                        out[cid] = {"id": cid, "roles": [ROLE_OPERATOR], "sources": [name]}
    return dict(sorted(out.items()))


def events(root):
    tree = ast.parse((root / EVENT_FILE).read_text(encoding="utf-8"), EVENT_FILE)
    fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "append_events")
    kinds = set()
    for node in ast.walk(fn):
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "kind" for t in node.targets):
            kinds.update(_consts(node.value))
    return {k: {"id": k, "roles": [ROLE_AUTOMATION], "sources": [EVENT_FILE]} for k in sorted(kinds)}


def discover(root):
    root = Path(root)
    return {
        "endpoints": endpoints(root),
        "uiRoutes": ui_routes(root),
        "commands": commands(root),
        "events": events(root),
        "jobs": {},  # FORGE has no scheduler; background work starts only on request
    }

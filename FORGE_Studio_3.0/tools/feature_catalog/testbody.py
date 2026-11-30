"""Static look into a test body (heuristic; supplements the review, never replaces it).

Finds the body of one test plus the helper functions it calls in the same file,
and extracts the assertions. Python via ast, JavaScript/TypeScript via brace
counting after the test title.
"""
import ast
import re
from pathlib import Path

PY_ASSERT = re.compile(r"^(assert\w*|fail\w*)$")
JS_ASSERT = re.compile(r"\b(assert(\.\w+)?\s*\(|expect\s*\(|\.rejects\s*\(|\.throws\s*\()")
STATUS_ONLY = re.compile(r"(\.status\b|statusCode|returncode|isOk\(\)|is not None|IsNotNone|toBeTruthy)", re.I)
# Anything that inspects content: string literals, indexing, JSON, membership, collections, lengths.
VALUE = re.compile(r"""(["'`][^"'`]+["'`]|\[|\{|\.json\(|\bIn\(|\bin\b|deepEqual|deepStrictEqual|len\(|\.length|\.body)""")


class Body:
    def __init__(self, text, assertions, helpers=()):
        self.text, self.assertions, self.helpers = text, assertions, list(helpers)

    @property
    def full_text(self):
        return "\n".join([self.text, *self.helpers])


def _py_assertions(node, source):
    out = []
    for n in ast.walk(node):
        if isinstance(n, ast.Assert):
            out.append(ast.get_source_segment(source, n) or "assert")
        elif isinstance(n, ast.Call):
            f = n.func
            name = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else ""
            if PY_ASSERT.match(name):
                out.append(ast.get_source_segment(source, n) or name)
    return out


def python(path, test):
    source = Path(path).read_text(encoding="utf-8")
    tree = ast.parse(source)
    cls_name, _, func = test.rpartition("::")
    scope = tree
    if cls_name:
        scope = next((n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == cls_name), None)
        if scope is None:
            return None
    fn = next((n for n in getattr(scope, "body", []) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == func), None)
    if fn is None:
        return None
    local = {n.name: n for n in getattr(scope, "body", []) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    module = {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    # Methods of helper classes in the same file (e.g. a fixture object's run()).
    others = {}
    for c in tree.body:
        if isinstance(c, ast.ClassDef) and c is not scope:
            for n in c.body:
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and not n.name.startswith("test"):
                    others.setdefault(n.name, n)
    helpers, assertions = [], _py_assertions(fn, source)
    called = set()
    for n in ast.walk(fn):
        if isinstance(n, ast.Call):
            f = n.func
            if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id in ("self", "cls") and f.attr in local:
                called.add(local[f.attr])
            elif isinstance(f, ast.Name) and f.id in module:
                called.add(module[f.id])
            elif isinstance(f, ast.Attribute) and f.attr in others and not f.attr.startswith("__"):
                called.add(others[f.attr])
    for h in called:
        if h is fn:
            continue
        helpers.append(ast.get_source_segment(source, h) or "")
        assertions += _py_assertions(h, source)
    return Body(ast.get_source_segment(source, fn) or "", assertions, helpers)


def _block(text, start):
    """Text from the first '{' after start up to its matching '}' (strings and comments skipped)."""
    i = text.find("{", start)
    if i < 0:
        return ""
    depth, j, quote = 0, i, None
    while j < len(text):
        c = text[j]
        if quote:
            if c == "\\":
                j += 2
                continue
            if c == quote:
                quote = None
        elif c in "'\"`":
            quote = c
        elif text.startswith("//", j):
            j = text.find("\n", j)
            if j < 0:
                break
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return text[i:j + 1]
        j += 1
    return text[i:]


def javascript(path, test):
    text = Path(path).read_text(encoding="utf-8")
    m = re.search(r"\b(?:test|it)\s*\(\s*(['\"`])" + re.escape(test) + r"\1", text)
    if not m:
        return None
    body = _block(text, m.end())
    helpers = []
    for name in set(re.findall(r"\b([A-Za-z_$][\w$]*)\s*\(", body)):
        d = re.search(r"(?:function\s+" + re.escape(name) + r"\s*\(|(?:const|let)\s+" + re.escape(name) + r"\s*=\s*(?:async\s*)?\()", text)
        if d and d.start() < m.start():
            line = text[d.start():text.find("\n", d.start())]
            # Arrow functions without a block end on their line; others span a {...} block.
            helpers.append(_block(text, d.end()) if line.rstrip().endswith("{") or line.lstrip().startswith("function") else line)
    assertions = []
    for chunk in (body, *helpers):
        for x in JS_ASSERT.finditer(chunk):
            end = chunk.find("\n", x.start())
            assertions.append(chunk[x.start():end if end > 0 else None])
    return Body(body, assertions, helpers)


def requires(path):
    """JS module bindings: {'F': 'formula-engine', ...} for related-code checks."""
    text = Path(path).read_text(encoding="utf-8")
    out = {}
    for name, target in re.findall(r"(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*require\(\s*['\"]([^'\"]+)['\"]\s*\)", text):
        out[name] = Path(target).stem
    for names, target in re.findall(r"(?:const|let|var)\s*\{([^}]*)\}\s*=\s*require\(\s*['\"]([^'\"]+)['\"]\s*\)", text):
        for n in names.split(","):
            out[n.split(":")[-1].strip()] = Path(target).stem
    for path_ in re.findall(r"path\.join\(\s*root\s*,\s*['\"]([^'\"]+)['\"]\s*\)", text):
        out[Path(path_).stem.replace("-", "_")] = Path(path_).stem
    return out


def extract(root, file, test):
    path = Path(root) / file
    if not path.exists():
        return None
    if path.suffix == ".py":
        return python(path, test)
    if path.suffix in (".js", ".mjs", ".cjs", ".ts"):
        return javascript(path, test)
    return None


def status_only(assertions):
    """True if every assertion only checks a status/existence (no business value)."""
    return bool(assertions) and all(STATUS_ONLY.search(a) and not VALUE.search(a) for a in assertions)

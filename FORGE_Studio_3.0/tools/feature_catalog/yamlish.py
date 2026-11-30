"""Strict YAML subset reader (standard library only).

Uses PyYAML or ruamel.yaml when installed. Otherwise this reader handles the
subset used in catalog/: block mappings and sequences, flow sequences and
mappings on one line, quoted and plain scalars, integers, true/false/null,
literal blocks (|) and comments. Anything else is rejected with a line number
instead of being guessed.
"""
import re

__all__ = ["load", "YamlError"]


class YamlError(ValueError):
    pass


def load(text, name="<yaml>"):
    try:
        import yaml  # type: ignore
        return yaml.safe_load(text)
    except ImportError:
        pass
    try:
        from ruamel.yaml import YAML  # type: ignore
        return YAML(typ="safe").load(text)
    except ImportError:
        pass
    return _Parser(text, name).parse()


_INT = re.compile(r"^-?\d+$")


def _strip_comment(line):
    out, quote = [], None
    for i, c in enumerate(line):
        if quote:
            if c == quote:
                if quote == "'" and i + 1 < len(line) and line[i + 1] == "'":
                    out.append(c)
                    continue
                quote = None
        elif c in "\"'" and (i == 0 or line[i - 1] in " [{,:"):
            quote = c
        elif c == "#" and (i == 0 or line[i - 1] in " \t"):
            break
        out.append(c)
    return "".join(out).rstrip()


class _Parser:
    def __init__(self, text, name):
        self.name = name
        self.lines = []  # (lineno, indent, content, raw)
        for no, raw in enumerate(text.splitlines(), 1):
            if "\t" in raw[: len(raw) - len(raw.lstrip())]:
                raise YamlError(f"{name}:{no}: tabs for indentation are not allowed")
            body = _strip_comment(raw)
            if body.strip() in ("", "---"):
                self.lines.append((no, None, "", raw))
                continue
            self.lines.append((no, len(body) - len(body.lstrip()), body.strip(), raw))
        self.i = 0

    def err(self, msg, no=None):
        if no is None:
            no = self.lines[self.i][0] if self.i < len(self.lines) else len(self.lines)
        return YamlError(f"{self.name}:{no}: {msg}")

    def skip(self):
        while self.i < len(self.lines) and self.lines[self.i][1] is None:
            self.i += 1

    def parse(self):
        self.skip()
        if self.i >= len(self.lines):
            return None
        value = self.block(self.lines[self.i][1])
        self.skip()
        if self.i < len(self.lines):
            raise self.err("unexpected content (indentation?)")
        return value

    def block(self, indent):
        self.skip()
        no, ind, content, _ = self.lines[self.i]
        if ind != indent:
            raise self.err("unexpected indentation")
        if content == "-" or content.startswith("- "):
            return self.seq(indent)
        return self.mapping(indent)

    def seq(self, indent):
        out = []
        while True:
            self.skip()
            if self.i >= len(self.lines):
                return out
            no, ind, content, _ = self.lines[self.i]
            if ind < indent:
                return out
            if ind > indent:
                raise self.err("unexpected indentation in list")
            if not (content == "-" or content.startswith("- ")):
                return out
            rest = content[1:].strip()
            if not rest:
                self.i += 1
                self.skip()
                if self.i < len(self.lines) and self.lines[self.i][1] > indent:
                    out.append(self.block(self.lines[self.i][1]))
                else:
                    out.append(None)
                continue
            if self.is_key(rest):
                # "- key: value" starts a mapping indented at the item's text.
                child = indent + (len(content) - len(rest))
                self.lines[self.i] = (no, child, rest, self.lines[self.i][3])
                out.append(self.mapping(child))
                continue
            self.i += 1
            out.append(self.scalar_or_flow(rest, no, indent))

    def is_key(self, s):
        if s[:1] in "[{\"'" and not re.match(r"^(\"[^\"]*\"|'[^']*')\s*:(\s|$)", s):
            return False
        return re.match(r"^(\"[^\"]*\"|'[^']*'|[^\s:][^:]*?)\s*:(\s|$)", s) is not None

    def split_key(self, s, no):
        m = re.match(r"^(\"[^\"]*\"|'[^']*'|[^\s:][^:]*?)\s*:(?:\s+(.*))?$", s)
        if not m:
            raise self.err("expected 'key: value'", no)
        key = m.group(1)
        if key[:1] in "\"'":
            key = key[1:-1]
        return key, (m.group(2) or "").strip()

    def mapping(self, indent):
        out = {}
        while True:
            self.skip()
            if self.i >= len(self.lines):
                return out
            no, ind, content, _ = self.lines[self.i]
            if ind < indent:
                return out
            if ind > indent:
                raise self.err("unexpected indentation in mapping")
            if content.startswith("- "):
                return out
            key, rest = self.split_key(content, no)
            if key in out:
                raise self.err(f"duplicate key '{key}'", no)
            self.i += 1
            if rest in ("|", "|-", ">", ">-"):
                out[key] = self.literal(indent, rest)
            elif rest == "":
                self.skip()
                if self.i < len(self.lines) and self.lines[self.i][1] > indent:
                    out[key] = self.block(self.lines[self.i][1])
                elif (self.i < len(self.lines) and self.lines[self.i][1] == indent
                      and self.lines[self.i][2].startswith("- ")):
                    out[key] = self.seq(indent)
                else:
                    out[key] = None
            else:
                out[key] = self.scalar_or_flow(rest, no, indent)

    def literal(self, indent, style):
        rows, block_indent = [], None
        while self.i < len(self.lines):
            no, ind, content, raw = self.lines[self.i]
            if ind is not None and ind <= indent:
                break
            if ind is None:
                rows.append("")
            else:
                if block_indent is None:
                    block_indent = len(raw) - len(raw.lstrip())
                rows.append(raw[block_indent:].rstrip())
            self.i += 1
        while rows and rows[-1] == "":
            rows.pop()
        if style.startswith(">"):
            text = " ".join(r for r in rows if r)
        else:
            text = "\n".join(rows)
        return text if style.endswith("-") else text + "\n"

    def scalar_or_flow(self, s, no, indent):
        if s[0] in "[{":
            # flow collections may span lines until brackets balance
            while _depth(s) > 0:
                if self.i >= len(self.lines):
                    raise self.err("unclosed flow collection", no)
                nxt = self.lines[self.i]
                self.i += 1
                if nxt[1] is not None:
                    s += " " + nxt[2]
            value, pos = _Flow(s, self.name, no).value(0)
            if s[pos:].strip():
                raise self.err("unexpected text after flow collection", no)
            return value
        return _scalar(s, self.name, no)


def _depth(s):
    depth, quote = 0, None
    for c in s:
        if quote:
            if c == quote:
                quote = None
        elif c in "\"'":
            quote = c
        elif c in "[{":
            depth += 1
        elif c in "]}":
            depth -= 1
    return depth


def _scalar(s, name, no):
    s = s.strip()
    if s[:1] == '"':
        if not s.endswith('"') or len(s) < 2:
            raise YamlError(f"{name}:{no}: unterminated double-quoted string")
        body = s[1:-1]
        return bytes(body, "utf-8").decode("unicode_escape").encode("latin-1").decode("utf-8") if "\\" in body else body
    if s[:1] == "'":
        if not s.endswith("'") or len(s) < 2:
            raise YamlError(f"{name}:{no}: unterminated single-quoted string")
        return s[1:-1].replace("''", "'")
    if s in ("null", "~"):
        return None
    if s == "true":
        return True
    if s == "false":
        return False
    if _INT.match(s):
        return int(s)
    if s[:1] in "&*!%@`|>":
        raise YamlError(f"{name}:{no}: unsupported YAML syntax '{s[:1]}' (quote the value)")
    if ": " in s or s.endswith(":"):
        raise YamlError(f"{name}:{no}: plain value contains ': ' – put it in quotes")
    return s


class _Flow:
    def __init__(self, s, name, no):
        self.s, self.name, self.no = s, name, no

    def err(self, msg):
        return YamlError(f"{self.name}:{self.no}: {msg}")

    def ws(self, p):
        while p < len(self.s) and self.s[p] == " ":
            p += 1
        return p

    def value(self, p):
        p = self.ws(p)
        c = self.s[p:p + 1]
        if c == "[":
            out, p = [], self.ws(p + 1)
            if self.s[p:p + 1] == "]":
                return out, p + 1
            while True:
                v, p = self.value(p)
                out.append(v)
                p = self.ws(p)
                if self.s[p:p + 1] == ",":
                    p += 1
                    continue
                if self.s[p:p + 1] == "]":
                    return out, p + 1
                raise self.err("expected ',' or ']'")
        if c == "{":
            out, p = {}, self.ws(p + 1)
            if self.s[p:p + 1] == "}":
                return out, p + 1
            while True:
                k, p = self.atom(p, key=True)
                p = self.ws(p)
                if self.s[p:p + 1] != ":":
                    raise self.err("expected ':' in flow mapping")
                v, p = self.value(p + 1)
                if k in out:
                    raise self.err(f"duplicate key '{k}'")
                out[k] = v
                p = self.ws(p)
                if self.s[p:p + 1] == ",":
                    p = self.ws(p + 1)
                    continue
                if self.s[p:p + 1] == "}":
                    return out, p + 1
                raise self.err("expected ',' or '}'")
        return self.atom(p)

    def atom(self, p, key=False):
        p = self.ws(p)
        c = self.s[p:p + 1]
        if c in "\"'":
            end = p + 1
            while True:
                end = self.s.find(c, end)
                if end < 0:
                    raise self.err("unterminated string")
                if c == "'" and self.s[end + 1:end + 2] == "'":
                    end += 2
                    continue
                break
            return _scalar(self.s[p:end + 1], self.name, self.no), end + 1
        stop = ":,]}" if key else ",]}"
        end = p
        while end < len(self.s) and self.s[end] not in stop:
            if not key and self.s[end] == ":" and self.s[end + 1:end + 2] == " ":
                raise self.err("plain value contains ': ' – put it in quotes")
            end += 1
        raw = self.s[p:end].strip()
        if not raw:
            raise self.err("empty value")
        return (raw if key else _scalar(raw, self.name, self.no)), end

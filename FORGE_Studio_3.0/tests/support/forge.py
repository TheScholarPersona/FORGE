"""Test harness: real FORGE server in a temporary copy, HTTP client, loopback stand-ins.

Nothing here changes the application. Each server runs in its own temporary
folder with its own SQLite file, password and tokens.
"""
import base64
import copy
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKIP_DIRS = {"catalog", "tools", "tests", "docs", "AppleRuntime", "Backups", "TLS", "reports", ".git", "__pycache__"}
SKIP_FILES = {"FORGE.sqlite", "FORGE_Passwort.txt", "FORGE_NodeRED_API.token", "FORGE_NodeRED_FLOW.token", ".forge-server.lock"}


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def copy_app(target):
    """Copies the shipped application files (no runtime data) into target."""
    for p in ROOT.iterdir():
        if p.name in SKIP_FILES or p.name in SKIP_DIRS or p.name.startswith("."):
            continue
        if p.is_file():
            shutil.copy2(p, target / p.name)
    return target


class Response:
    def __init__(self, status, body, headers):
        self.status, self.body, self.headers = status, body, headers

    def json(self):
        return json.loads(self.body) if self.body else None


class ForgeServer:
    """Starts FORGE_Hardened.py (default) or another launcher in a temp folder."""

    def __init__(self, script="FORGE_Hardened.py", args=(), env=None, nodered_config=None, folder=None, auth=True, host="127.0.0.1"):
        self.script, self.args, self.extra_env = script, list(args), env or {}
        self.nodered_config, self.auth, self.host = nodered_config, auth, host
        self._tmp = None
        self.dir = Path(folder) if folder else None
        self.proc = None
        self.port = free_port()

    # lifecycle ---------------------------------------------------------
    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.stop()
        if self._tmp:
            self._tmp.cleanup()

    def start(self):
        if self.dir is None:
            self._tmp = tempfile.TemporaryDirectory(prefix="forge-test-")
            self.dir = copy_app(Path(self._tmp.name))
        if self.nodered_config is not None:
            (self.dir / "nodered-config.json").write_text(json.dumps(self.nodered_config))
        env = {k: v for k, v in os.environ.items() if not k.startswith("FORGE_")}
        env.update(self.extra_env)
        cmd = [sys.executable, str(self.dir / self.script), "--port", str(self.port), "--no-browser", *self.args]
        if self.auth and "--auth" not in cmd and self.script != "FORGE_Hardened.py":
            cmd.append("--auth")
        self.proc = subprocess.Popen(cmd, cwd=self.dir, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        for _ in range(150):
            if self.proc.poll() is not None:
                raise RuntimeError("FORGE server exited: " + self.proc.stdout.read().decode(errors="replace"))
            try:
                with socket.create_connection((self.host, self.port), timeout=0.2):
                    break
            except OSError:
                time.sleep(0.05)
        else:
            raise RuntimeError("FORGE server did not open its port")
        return self

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        if self.proc and self.proc.stdout:
            self.proc.stdout.close()

    # credentials -------------------------------------------------------
    @property
    def password(self):
        return (self.dir / "FORGE_Passwort.txt").read_text().strip()

    @property
    def login(self):
        token = base64.b64encode(("forge:" + self.password).encode()).decode()
        return {"Authorization": "Basic " + token}

    @property
    def machine(self):
        return {"Authorization": "Bearer " + (self.dir / "FORGE_NodeRED_API.token").read_text().strip()}

    # HTTP ----------------------------------------------------------------
    def request(self, method, path, body=None, headers=None, auth=True, raw=None, content_type="application/json", write=True):
        h = {}
        if auth is True and (self.dir / "FORGE_Passwort.txt").exists():
            h.update(self.login)
        elif isinstance(auth, dict):
            h.update(auth)
        if method == "POST":
            if write:
                h["X-Forge-Write"] = "1"
            h["Content-Type"] = content_type
        h.update(headers or {})
        data = raw if raw is not None else (None if body is None else json.dumps(body).encode())
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data, method=method, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return Response(r.status, r.read(), dict(r.headers))
        except urllib.error.HTTPError as e:
            return Response(e.code, e.read(), dict(e.headers))

    def get(self, path, **kw):
        return self.request("GET", path, **kw)

    def post(self, path, body=None, **kw):
        return self.request("POST", path, body, **kw)

    # workspace helpers -------------------------------------------------
    def workspace(self):
        r = self.get("/api/workspace")
        return r.json() if r.status == 200 and r.body else None

    def save(self, state):
        """Saves a full workspace with the current base revision; returns the response."""
        current = self.workspace()
        base = None if current is None else current["revision"]
        return self.post("/api/workspace", {"workspace": state, "baseRevision": base})


def workspace(*apps, **extra):
    s = {"format": "forge-studio", "version": 1, "revision": 0, "settings": {}, "apps": list(apps)}
    s.update(extra)
    return s


def app(app_id, name, *tables):
    return {"id": app_id, "name": name, "tables": list(tables)}


def table(table_id, name, fields, records=()):
    return {"id": table_id, "name": name, "fields": fields, "records": list(records)}


def field(field_id, name, type_="text", **extra):
    return {"id": field_id, "name": name, "type": type_, **extra}


def record(record_id, **values):
    return {"id": record_id, "values": values}


def sample_workspace():
    """Small realistic workspace: one app with contacts and orders."""
    contacts = table("t-kontakte", "Kontakte", [field("f-name", "Name", required=True), field("f-mail", "E-Mail", "email")],
                     [record("r-anna", **{"f-name": "Anna Beispiel", "f-mail": "anna@example.invalid"})])
    orders = table("t-auftraege", "Aufträge", [field("f-titel", "Titel", required=True), field("f-betrag", "Betrag", "number"),
                                              field("f-kunde", "Kunde", "relation", target="t-kontakte")],
                   [record("r-a1", **{"f-titel": "Erstauftrag", "f-betrag": 1200, "f-kunde": "r-anna"})])
    return workspace(app("a-crm", "CRM", contacts, orders))


def clone(x):
    return copy.deepcopy(x)


def new_id():
    return str(uuid.uuid4())


class StubService:
    """Loopback HTTP stand-in for an external service (Ollama, Node-RED).

    handler(path, body) -> (status, dict|bytes). Calls are recorded in .calls.
    """

    def __init__(self, handler, delay=0.0):
        self.calls, self.handler, self.delay = [], handler, delay
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                raw = self.rfile.read(int(self.headers.get("Content-Length", "0")))
                body = json.loads(raw) if raw else None
                outer.calls.append((self.path, body, dict(self.headers)))
                if outer.delay:
                    time.sleep(outer.delay)
                status, out = outer.handler(self.path, body)
                data = out if isinstance(out, bytes) else json.dumps(out).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.server = HTTPServer(("127.0.0.1", 0), H)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def ollama_stub(answer="Antwort laut Quelle [S1].", dims=3):
    def handle(path, body):
        if path == "/api/chat":
            return 200, {"message": {"role": "assistant", "content": answer}}
        if path == "/api/embed":
            return 200, {"embeddings": [[1.0] + [0.5] * (dims - 1) for _ in body["input"]]}
        return 404, {}
    return handle

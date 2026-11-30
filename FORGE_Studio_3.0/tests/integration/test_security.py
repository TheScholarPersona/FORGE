"""Zugang zum Server, LAN-Start und Audit über die echte HTTP-API."""
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from tests.support.forge import ForgeServer, copy_app, sample_workspace


def private_ipv4():
    """Private IPv4 of this machine if it has one (no packets are sent)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            ip = s.getsockname()[0]
    except OSError:
        return None
    first, second = (int(x) for x in ip.split(".")[:2])
    return ip if first == 10 or (first == 172 and 16 <= second <= 31) or (first == 192 and second == 168) else None


class LoginTest(unittest.TestCase):
    """sicherheit.anmeldung"""

    @classmethod
    def setUpClass(cls):
        cls.server = ForgeServer().start()
        cls.server.save(sample_workspace())

    @classmethod
    def tearDownClass(cls):
        cls.server.stop()

    def test_login_returns_workspace(self):
        r = self.server.get("/api/workspace")
        self.assertEqual(r.status, 200)
        self.assertEqual(r.json()["apps"][0]["name"], "CRM")

    def test_without_login_rejected_401(self):
        r = self.server.get("/api/workspace", auth=False)
        self.assertEqual(r.status, 401)
        self.assertNotIn(b"CRM", r.body)

    def test_foreign_origin_or_missing_write_header_rejected_403(self):
        state = self.server.workspace()
        body = {"workspace": state, "baseRevision": state["revision"]}
        foreign = self.server.post("/api/workspace", body, headers={"Origin": "https://angreifer.invalid"})
        self.assertEqual(foreign.status, 403)
        no_header = self.server.post("/api/workspace", body, write=False)
        self.assertEqual(no_header.status, 403)
        self.assertEqual(self.server.workspace()["revision"], state["revision"])

    def test_duplicate_host_header_rejected_400(self):
        auth = self.server.login["Authorization"]
        req = (f"GET /api/workspace HTTP/1.1\r\nHost: 127.0.0.1:{self.server.port}\r\nHost: 127.0.0.1:{self.server.port}\r\n"
               f"Authorization: {auth}\r\nConnection: close\r\n\r\n").encode()
        with socket.create_connection(("127.0.0.1", self.server.port), timeout=5) as s:
            s.sendall(req)
            answer = s.recv(200)
        self.assertTrue(answer.startswith(b"HTTP/1.0 400") or answer.startswith(b"HTTP/1.1 400"), answer)


class LanTest(unittest.TestCase):
    """sicherheit.lan-https"""

    def test_public_ip_aborts_start(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = copy_app(Path(tmp))
            r = subprocess.run([sys.executable, "FORGE_Hardened.py", "--lan", "8.8.8.8", "--no-browser"],
                               cwd=folder, capture_output=True, text=True, timeout=30)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("--lan requires private LAN IPv4 address", r.stderr)
            self.assertFalse((folder / "TLS").exists())

    def test_https_with_forge_ca_on_private_ip(self):
        import ssl
        import urllib.request
        ip = private_ipv4()
        if not ip:
            self.skipTest("Keine private IPv4-Adresse an diesem Rechner")
        with ForgeServer(args=["--lan", ip], host=ip) as server:
            ca = server.dir / "TLS" / "FORGE_CA.crt"
            for _ in range(100):  # the port opens before the certificates are written
                if ca.exists() and (server.dir / "FORGE_Passwort.txt").exists():
                    break
                time.sleep(0.1)
            time.sleep(0.3)
            ctx = ssl.create_default_context(cafile=str(ca))
            req = urllib.request.Request(f"https://{ip}:{server.port}/?mode=sqlite", headers=server.login)
            with urllib.request.urlopen(req, context=ctx, timeout=10) as r:
                self.assertEqual(r.status, 200)
                self.assertIn(b"FORGE Studio", r.read())


class AuditTest(unittest.TestCase):
    """sicherheit.serverstatus-audit"""

    @classmethod
    def setUpClass(cls):
        cls.server = ForgeServer().start()

    @classmethod
    def tearDownClass(cls):
        cls.server.stop()

    def test_commit_logged_in_audit(self):
        rev = self.server.save(sample_workspace()).json()["revision"]
        audit = self.server.get("/api/security/status").json()["audit"]
        self.assertIn(("workspace.committed", rev), [(a["kind"], a["revision"]) for a in audit])

    def test_audit_contains_no_field_values(self):
        s = sample_workspace()
        s["apps"][0]["tables"][0]["records"][0]["values"]["f-name"] = "Vertraulicher Name 9431"
        self.server.save(s)
        r = self.server.get("/api/security/status")
        self.assertTrue(r.json()["audit"])
        self.assertNotIn(b"Vertraulicher Name 9431", r.body)
        self.assertNotIn(self.server.password.encode(), r.body)


if __name__ == "__main__":
    unittest.main()

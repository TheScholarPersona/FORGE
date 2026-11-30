"""FORGE Intelligence und FORGE Agents über die echte HTTP-API.

Ollama und Node-RED sind externe Dienste und werden durch Stand-ins auf
127.0.0.1 ersetzt; FORGE selbst läuft unverändert.
"""
import time
import unittest

from tests.support.forge import ForgeServer, StubService, free_port, ollama_stub, sample_workspace

MODEL = "lokal-chat:1"
EMBED = "lokal-embed:1"
SOURCES = [{"label": "S1", "ref": "record:r-a1", "title": "Erstauftrag", "excerpt": "Betrag 1200 Euro, Kunde Anna Beispiel."}]


def ai_env(port, **extra):
    env = {"FORGE_AI_ENABLE": "1", "FORGE_AI_CHAT_MODELS": MODEL + ",remote-cloud:1", "FORGE_AI_EMBED_MODELS": EMBED,
           "FORGE_AI_PORT": str(port)}
    env.update(extra)
    return env


def chat(question="Wie hoch ist der Erstauftrag?", model=MODEL):
    return {"operation": "chat", "model": model, "mode": "chat", "question": question, "sources": SOURCES}


def wait_result(server, ticket, timeout=10):
    end = time.time() + timeout
    while time.time() < end:
        r = server.get("/api/hardening/ai?id=" + ticket).json()
        if r["status"] != "running":
            return r
        time.sleep(0.1)
    raise AssertionError("Hintergrundauftrag nicht beendet")


class GatewayStatusTest(unittest.TestCase):
    """intelligenz.gateway-status"""

    @classmethod
    def setUpClass(cls):
        cls.stub = StubService(ollama_stub())
        cls.server = ForgeServer(env=ai_env(cls.stub.port)).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.stop()
        cls.stub.close()

    def test_status_lists_allowed_models(self):
        s = self.server.get("/api/ai/status").json()
        self.assertTrue(s["enabled"])
        self.assertEqual(s["chatModels"], [MODEL])
        self.assertEqual(s["embeddingModels"], [EMBED])
        self.assertEqual(self.stub.calls, [])

    def test_cloud_model_filtered(self):
        self.assertNotIn("remote-cloud:1", self.server.get("/api/ai/status").json()["chatModels"])

    def test_without_login_reports_disabled(self):
        with ForgeServer(script="FORGE_Server.py", env=ai_env(self.stub.port), auth=False) as open_server:
            s = open_server.get("/api/ai/status", auth=False).json()
        self.assertFalse(s["enabled"])
        self.assertEqual((s["chatModels"], s["embeddingModels"]), ([], []))


class ChatTest(unittest.TestCase):
    """intelligenz.rag-chat und intelligenz.embeddings"""

    @classmethod
    def setUpClass(cls):
        cls.stub = StubService(ollama_stub("Der Erstauftrag beträgt 1200 Euro [S1]. Siehe auch [S7].", dims=4))
        cls.server = ForgeServer(env=ai_env(cls.stub.port)).start()
        cls.server.save(sample_workspace())

    @classmethod
    def tearDownClass(cls):
        cls.server.stop()
        cls.stub.close()

    def test_answer_with_known_citation(self):
        r = self.server.post("/api/ai/run", chat())
        self.assertEqual(r.status, 200)
        out = r.json()
        self.assertIn("1200 Euro", out["answer"])
        self.assertEqual(out["citations"], ["S1"])
        self.assertEqual(out["unknownCitations"], ["S7"])
        sent = self.stub.calls[-1][1]
        self.assertEqual(sent["model"], MODEL)
        self.assertIn("Erstauftrag", sent["messages"][1]["content"])

    def test_unknown_model_rejected_400(self):
        calls = len(self.stub.calls)
        r = self.server.post("/api/ai/run", chat(model="fremd:1"))
        self.assertEqual(r.status, 400)
        self.assertEqual(len(self.stub.calls), calls)

    def test_oversized_request_rejected_413(self):
        r = self.server.post("/api/ai/run", chat(question="x" * 400_001))
        self.assertEqual(r.status, 413)

    def test_two_texts_two_vectors(self):
        r = self.server.post("/api/ai/run", {"operation": "embed", "model": EMBED, "inputs": ["Vertrag", "Rechnung"]})
        self.assertEqual(r.status, 200)
        vectors = r.json()["embeddings"]
        self.assertEqual(len(vectors), 2)
        self.assertEqual({len(v) for v in vectors}, {4})

    def test_thirteen_texts_rejected_400(self):
        r = self.server.post("/api/ai/run", {"operation": "embed", "model": EMBED, "inputs": [f"Text {i}" for i in range(13)]})
        self.assertEqual(r.status, 400)


class ChatFailureTest(unittest.TestCase):
    """intelligenz.rag-chat: Ablehnungen"""

    def test_disabled_gateway_rejected_403(self):
        with ForgeServer() as server:
            r = server.post("/api/ai/run", chat())
            self.assertEqual(r.status, 403)

    def test_unreachable_model_502(self):
        with ForgeServer(env=ai_env(free_port())) as server:
            r = server.post("/api/ai/run", chat())
            self.assertEqual(r.status, 502)


class BackgroundTest(unittest.TestCase):
    """intelligenz.hintergrund"""

    def test_ticket_then_result(self):
        stub = StubService(ollama_stub("Hintergrundantwort [S1]."), delay=0.3)
        try:
            with ForgeServer(env=ai_env(stub.port, FORGE_BACKGROUND_ENABLE="1")) as server:
                r = server.post("/api/hardening/ai", chat())
                self.assertEqual(r.status, 202)
                self.assertEqual(r.json()["status"], "running")
                done = wait_result(server, r.json()["id"])
                self.assertEqual(done["status"], "succeeded")
                self.assertIn("Hintergrundantwort", done["result"]["answer"])
        finally:
            stub.close()

    def test_without_worker_rejected_403(self):
        stub = StubService(ollama_stub())
        try:
            with ForgeServer(env=ai_env(stub.port)) as server:
                self.assertEqual(server.post("/api/hardening/ai", chat()).status, 403)
                self.assertEqual(stub.calls, [])
        finally:
            stub.close()

    def test_second_request_while_busy_rejected_409(self):
        stub = StubService(ollama_stub(), delay=2)
        try:
            with ForgeServer(env=ai_env(stub.port, FORGE_BACKGROUND_ENABLE="1")) as server:
                first = server.post("/api/hardening/ai", chat())
                self.assertEqual(first.status, 202)
                self.assertEqual(server.post("/api/hardening/ai", chat()).status, 409)
                wait_result(server, first.json()["id"])
        finally:
            stub.close()

    def test_unknown_ticket_404(self):
        with ForgeServer(env={"FORGE_BACKGROUND_ENABLE": "1"}) as server:
            r = server.get("/api/hardening/ai?id=00000000-0000-4000-8000-000000000000")
            self.assertEqual(r.status, 404)
            self.assertEqual(list(r.json()), ["error"])


def plan(steps=1, tool="ollama.chat", target=MODEL):
    return {"name": "Briefing Auftrag", "profile": "executive", "question": "Fasse den Auftrag zusammen.", "sources": SOURCES,
            "revision": 0, "steps": [{"tool": tool, "target": target, "mode": "chat", "instruction": f"Schritt {i + 1}",
                                      "previous": False} for i in range(steps)]}


class AgentTest(unittest.TestCase):
    """agenten.*"""

    def setUp(self):
        self.stub = StubService(ollama_stub("Zusammenfassung [S1]."))
        self.server = ForgeServer(env=ai_env(self.stub.port, FORGE_AGENT_ENABLE="1")).start()

    def tearDown(self):
        self.server.stop()
        self.stub.close()

    def create(self, **kw):
        r = self.server.post("/api/agents/create", plan(**kw))
        self.assertEqual(r.status, 200, r.body)
        return r.json()["id"]

    def digest(self, jid):
        return self.server.get("/api/agents/preview?id=" + jid).json()["digest"]

    def approve(self, jid):
        return self.server.post("/api/agents/approve", {"id": jid, "digest": self.digest(jid)})

    def job(self, jid):
        return self.server.get("/api/agents/job?id=" + jid).json()

    # agenten.auftrag-planen
    def test_status_lists_profiles_and_models(self):
        s = self.server.get("/api/agents/status").json()
        self.assertTrue(s["enabled"])
        self.assertEqual(s["chatModels"], [MODEL])
        self.assertIn("executive", s["profiles"])

    def test_confirmed_job_listed_pending(self):
        jid = self.create(steps=2)
        jobs = self.server.get("/api/agents/jobs").json()["jobs"]
        mine = [j for j in jobs if j["id"] == jid]
        self.assertEqual([(j["status"], j["done"], j["total"]) for j in mine], [("pending", 0, 2)])
        self.assertEqual(self.stub.calls, [])

    def test_unapproved_flow_rejected_400(self):
        r = self.server.post("/api/agents/create", plan(tool="nodered.flow", target="nicht-freigegeben"))
        self.assertEqual(r.status, 400)
        self.assertEqual(self.server.get("/api/agents/jobs").json()["jobs"], [])

    # agenten.schritt-genehmigen
    def test_approve_with_preview_digest(self):
        jid = self.create()
        preview = self.server.get("/api/agents/preview?id=" + jid).json()
        self.assertEqual(preview["target"]["host"], "127.0.0.1")
        r = self.server.post("/api/agents/approve", {"id": jid, "digest": preview["digest"]})
        self.assertEqual(r.json()["status"], "approved")
        self.assertEqual(self.job(jid)["job"]["status"], "approved")

    def test_approve_with_wrong_digest_rejected_400(self):
        jid = self.create()
        r = self.server.post("/api/agents/approve", {"id": jid, "digest": "0" * 64})
        self.assertEqual(r.status, 400)
        self.assertEqual(self.job(jid)["job"]["status"], "pending")

    def test_revoke_returns_to_pending_and_blocks_start(self):
        jid = self.create()
        digest = self.digest(jid)
        self.server.post("/api/agents/approve", {"id": jid, "digest": digest})
        self.assertEqual(self.server.post("/api/agents/revoke", {"id": jid}).json()["status"], "pending")
        self.assertEqual(self.server.post("/api/agents/execute", {"id": jid, "digest": digest}).status, 400)
        self.assertEqual(self.stub.calls, [])

    # agenten.schritt-ausfuehren
    def test_executed_chat_step_stores_answer(self):
        jid = self.create(steps=2)
        digest = self.digest(jid)
        self.approve(jid)
        r = self.server.post("/api/agents/execute", {"id": jid, "digest": digest})
        self.assertEqual(r.status, 200)
        job = self.job(jid)["job"]
        self.assertEqual(job["steps"][0]["status"], "succeeded")
        self.assertIn("Zusammenfassung", job["steps"][0]["result"]["answer"])
        self.assertEqual(job["status"], "pending")

    def test_unapproved_step_rejected_400(self):
        jid = self.create()
        r = self.server.post("/api/agents/execute", {"id": jid, "digest": self.digest(jid)})
        self.assertEqual(r.status, 400)
        self.assertEqual(self.stub.calls, [])

    # agenten.auftraege-verwalten
    def test_cancelled_job_logged(self):
        jid = self.create()
        self.assertEqual(self.server.post("/api/agents/cancel", {"id": jid}).json()["status"], "cancelled")
        self.assertIn("job.cancelled", [e["event"] for e in self.job(jid)["log"]])

    def test_deleted_job_removed(self):
        jid = self.create()
        self.server.post("/api/agents/cancel", {"id": jid})
        self.assertEqual(self.server.post("/api/agents/delete", {"id": jid}).status, 200)
        self.assertNotIn(jid, [j["id"] for j in self.server.get("/api/agents/jobs").json()["jobs"]])

    def test_pending_job_delete_rejected_400(self):
        jid = self.create()
        self.assertEqual(self.server.post("/api/agents/delete", {"id": jid}).status, 400)
        self.assertIn(jid, [j["id"] for j in self.server.get("/api/agents/jobs").json()["jobs"]])


class AgentAccessTest(unittest.TestCase):
    """agenten.auftrag-planen: ohne Anmeldung"""

    def test_without_login_rejected_403(self):
        with ForgeServer(script="FORGE_NodeRED.py", env={"FORGE_AGENT_ENABLE": "1"}, auth=False) as server:
            r = server.post("/api/agents/create", plan(), auth=False)
            self.assertEqual(r.status, 403)


class AgentFailureTest(unittest.TestCase):
    """agenten.schritt-ausfuehren: unerreichbares Ziel"""

    def test_unreachable_target_marks_uncertain_without_retry(self):
        stub = StubService(lambda path, body: (500, {"error": "Modell nicht geladen"}))
        try:
            with ForgeServer(env=ai_env(stub.port, FORGE_AGENT_ENABLE="1")) as server:
                jid = server.post("/api/agents/create", plan()).json()["id"]
                digest = server.get("/api/agents/preview?id=" + jid).json()["digest"]
                server.post("/api/agents/approve", {"id": jid, "digest": digest})
                server.post("/api/agents/execute", {"id": jid, "digest": digest})
                job = server.get("/api/agents/job?id=" + jid).json()["job"]
                self.assertEqual(job["status"], "uncertain")
                self.assertEqual(job["steps"][0]["status"], "uncertain")
                self.assertEqual(server.post("/api/agents/execute", {"id": jid, "digest": digest}).status, 400)
                self.assertEqual(len(stub.calls), 1)
        finally:
            stub.close()


class AgentWorkerTest(unittest.TestCase):
    """Hintergrund-Worker: belegt"""

    def setUp(self):
        self.stub = StubService(ollama_stub("Langsam [S1]."), delay=2)
        self.server = ForgeServer(env=ai_env(self.stub.port, FORGE_AGENT_ENABLE="1", FORGE_BACKGROUND_ENABLE="1")).start()

    def tearDown(self):
        time.sleep(2.2)
        self.server.stop()
        self.stub.close()

    def start_step(self):
        jid = self.server.post("/api/agents/create", plan()).json()["id"]
        digest = self.server.get("/api/agents/preview?id=" + jid).json()["digest"]
        self.server.post("/api/agents/approve", {"id": jid, "digest": digest})
        self.assertEqual(self.server.post("/api/agents/execute", {"id": jid, "digest": digest}).status, 200)
        return jid

    def test_second_start_while_worker_busy_rejected_409(self):
        self.start_step()
        jid = self.server.post("/api/agents/create", plan()).json()["id"]
        digest = self.server.get("/api/agents/preview?id=" + jid).json()["digest"]
        self.server.post("/api/agents/approve", {"id": jid, "digest": digest})
        self.assertEqual(self.server.post("/api/agents/execute", {"id": jid, "digest": digest}).status, 409)
        self.assertEqual(len(self.stub.calls), 1)

    def test_cancel_running_worker_step_rejected_409(self):
        jid = self.start_step()
        self.assertEqual(self.server.post("/api/agents/cancel", {"id": jid}).status, 409)
        self.assertEqual(self.server.get("/api/agents/job?id=" + jid).json()["job"]["status"], "running")


if __name__ == "__main__":
    unittest.main()

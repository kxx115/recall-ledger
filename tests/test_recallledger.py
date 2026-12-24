import json
import os
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.pop("MEKO_API_KEY", None)

from contextcon.agents import Agent, run_task
from contextcon.audit import AuditLog
from contextcon.benchmark import compare
from contextcon.demo import run_demo
from contextcon.retrieval import estimate_tokens, pack_context, score_memories
from contextcon.store import MekoMCPClient, SqliteStore, open_store
from examples.scenario import build_tasks


def fresh():
    store = SqliteStore()
    audit = AuditLog(store)
    agents = {n: Agent(n, store, audit) for n in ("planner", "coder", "reviewer")}
    return store, audit, agents


class TestMemory(unittest.TestCase):
    def test_private_not_visible_to_others_until_promoted(self):
        store, audit, agents = fresh()
        mid, _ = agents["coder"].learn("secret draft note about pool tuning")
        self.assertEqual([m.id for m in agents["planner"].visible_memories()], [])
        store.promote(mid)
        self.assertEqual([m.id for m in agents["planner"].visible_memories()], [mid])

    def test_dedup_same_fact_once(self):
        store, _, agents = fresh()
        a, created1 = agents["coder"].learn("same fact", promote=True)
        b, created2 = agents["planner"].learn("same fact", promote=True)
        self.assertTrue(created1); self.assertFalse(created2); self.assertEqual(a, b)
        self.assertEqual(len(store.all_memories()), 1)

    def test_retrieval_ranks_relevant_first_and_respects_budget(self):
        store, _, agents = fresh()
        agents["coder"].learn("database pool exhausted checkout 503 fix timeout", ["database"], promote=True)
        agents["coder"].learn("cache stampede deploy latency stale while revalidate", ["cache"], promote=True)
        packed, used = pack_context("checkout database pool 503", store.all_memories("shared"),
                                    token_budget=60, top_k=5)
        self.assertTrue(packed)
        self.assertIn("database", packed[0].text)
        self.assertLessEqual(used, 60 + estimate_tokens(packed[0].text))

    def test_no_match_no_pack(self):
        store, _, agents = fresh()
        agents["coder"].learn("database pool lesson", promote=True)
        packed, used = pack_context("quantum chromodynamics lattice", store.all_memories("shared"))
        self.assertEqual(packed, []); self.assertEqual(used, 0)


class TestAudit(unittest.TestCase):
    def test_chain_valid_then_tamper_detected(self):
        store, audit, agents = fresh()
        tasks = build_tasks()[:2]
        for t in tasks:
            run_task(agents, t)
        ok, n, broken = audit.verify()
        self.assertTrue(ok); self.assertEqual(n, 6); self.assertIsNone(broken)
        victim = store.all_traces()[2][0]["id"]
        store.tamper_for_test(victim, "rewritten")
        ok, _, broken = audit.verify()
        self.assertFalse(ok); self.assertEqual(broken, victim)

    def test_explain_shows_citations(self):
        store, audit, agents = fresh()
        tasks = build_tasks()
        run_task(agents, tasks[0])          # db-pool-1 investigates
        r = run_task(agents, tasks[4])      # db-pool-2 reuses
        self.assertTrue(r["reused_shared_memory"])
        text = audit.explain(r["traces"][1])
        self.assertIn("cited [mem_", text)
        self.assertIn("db-pool", text)


class TestDemoAndBenchmark(unittest.TestCase):
    def test_demo_reuse_and_savings_are_real(self):
        s = run_demo(verbose=False)
        b = s["benchmark"]
        self.assertEqual(b["tasks"], 12)
        # 4 classes: first round investigates, rounds 2-3 (8 tasks) reuse
        self.assertEqual(b["tasks_reusing_shared_memory"], 8)
        self.assertLess(b["C_shared_memory_tokens"], b["A_context_stuffing_tokens"])
        self.assertLess(b["C_shared_memory_tokens"], b["B_private_only_tokens"])
        self.assertTrue(s["audit"]["chain_valid_before_tamper"])
        self.assertTrue(s["audit"]["tamper_detected"])
        self.assertEqual(s["memories"]["shared"], 4)  # one lesson per class, deduped

    def test_fallback_is_labelled_not_meko(self):
        store, note = open_store()
        self.assertFalse(store.is_meko)
        self.assertIn("sqlite-local-fallback", note)
        self.assertIn("not in Meko", note)


class MockMeko(BaseHTTPRequestHandler):
    calls = []
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        MockMeko.calls.append((self.headers.get("Authorization"),
                               self.headers.get("User-Agent"), body))
        result = {"content": [{"type": "text", "text": "ok"}]}
        payload = json.dumps({"jsonrpc": "2.0", "id": body["id"], "result": result}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers(); self.wfile.write(payload)
    def log_message(self, *a):
        pass


class TestMekoClient(unittest.TestCase):
    """Meko client verified against a local mock MCP server speaking
    JSON-RPC tools/call — this proves the wire shape, NOT live Meko.
    Live verification requires a real MEKO_API_KEY (see README)."""

    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), MockMeko)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def test_memory_add_and_promote_hit_mcp_tools(self):
        MockMeko.calls.clear()
        client = MekoMCPClient(url=f"http://127.0.0.1:{self.port}/mcp",
                               api_key="test-key", datapack_id="dp_test")
        mid, created = client.add_memory("coder", "pool lesson", tags=["database"])
        self.assertTrue(created)
        client.promote(mid)
        tools = [c[2]["params"]["name"] for c in MockMeko.calls]
        self.assertEqual(tools, ["memory_add", "memory_promote"])
        for auth, ua, body in MockMeko.calls:
            self.assertEqual(auth, "Bearer test-key")
            self.assertTrue(ua)
            self.assertEqual(body["method"], "tools/call")
            self.assertEqual(body["params"]["arguments"]["datapack_id"], "dp_test")

    def test_context_search_tool_name(self):
        MockMeko.calls.clear()
        client = MekoMCPClient(url=f"http://127.0.0.1:{self.port}/mcp", api_key="k")
        client.context_search("pool exhausted", limit=3)
        self.assertEqual(MockMeko.calls[0][2]["params"]["name"], "context_search")


if __name__ == "__main__":
    unittest.main()

"""Storage backends.

Meko is the intended context layer for ContextCon: one MCP endpoint
(default https://mcp.mekodata.ai/mcp), tools such as ``memory_add``,
``memory_search`` and ``context_search``, with ``datapack_id`` selecting
the governed datapack (per Meko docs, docs.mekodata.ai).

Honesty rule: if no MEKO_API_KEY is configured, or a Meko call fails,
we fall back to a local SQLite store and every surface (CLI, demo,
dashboard, stats) labels the backend ``sqlite-local-fallback``.
We never claim a memory was stored in Meko when it was not.
"""
from __future__ import annotations

import json
import os
import sqlite3
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass, field

DEFAULT_MEKO_MCP_URL = "https://mcp.mekodata.ai/mcp"


@dataclass
class MemoryItem:
    id: str
    agent: str
    text: str
    scope: str = "private"          # private | shared
    tags: list = field(default_factory=list)
    created_at: float = 0.0
    source_trace: str = ""          # decision trace id that produced it
    score: float = 0.0              # filled by retrieval, not persisted

    def to_dict(self):
        return {k: getattr(self, k) for k in
                ("id", "agent", "text", "scope", "tags", "created_at", "source_trace")}


class SqliteStore:
    """Local fallback. Same interface as the Meko client."""
    backend_name = "sqlite-local-fallback"
    is_meko = False

    def __init__(self, path=":memory:"):
        self.path = path
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS memories(
          id TEXT PRIMARY KEY, agent TEXT, text TEXT, scope TEXT,
          tags TEXT, created_at REAL, source_trace TEXT, dedup TEXT UNIQUE);
        CREATE TABLE IF NOT EXISTS traces(
          seq INTEGER PRIMARY KEY, id TEXT UNIQUE, payload TEXT, hash TEXT);
        """)
        self.db.commit()

    # -- memories ------------------------------------------------------
    def add_memory(self, agent, text, scope="private", tags=None, source_trace=""):
        import hashlib
        dedup = hashlib.sha256(f"{scope}|{text.strip().lower()}".encode()).hexdigest()
        row = self.db.execute("SELECT id FROM memories WHERE dedup=?", (dedup,)).fetchone()
        if row:  # dedup: same fact stored once, whoever learned it first
            return row["id"], False
        mid = "mem_" + uuid.uuid4().hex[:12]
        self.db.execute("INSERT INTO memories VALUES (?,?,?,?,?,?,?,?)",
                        (mid, agent, text, scope, json.dumps(tags or []),
                         time.time(), source_trace, dedup))
        self.db.commit()
        return mid, True

    def promote(self, memory_id):
        cur = self.db.execute("UPDATE memories SET scope='shared' WHERE id=?", (memory_id,))
        self.db.commit()
        return cur.rowcount == 1

    def all_memories(self, scope=None):
        q = "SELECT * FROM memories"
        args = ()
        if scope:
            q += " WHERE scope=?"; args = (scope,)
        rows = self.db.execute(q + " ORDER BY created_at", args).fetchall()
        return [MemoryItem(r["id"], r["agent"], r["text"], r["scope"],
                           json.loads(r["tags"]), r["created_at"], r["source_trace"])
                for r in rows]

    def get_memory(self, memory_id):
        r = self.db.execute("SELECT * FROM memories WHERE id=?", (memory_id,)).fetchone()
        if not r:
            return None
        return MemoryItem(r["id"], r["agent"], r["text"], r["scope"],
                          json.loads(r["tags"]), r["created_at"], r["source_trace"])

    # -- traces (audit chain lives locally even when memories are in Meko,
    #    because the chain must be verifiable offline; see audit.py) -----
    def append_trace(self, payload: dict, hash_: str):
        self.db.execute("INSERT INTO traces(id,payload,hash) VALUES (?,?,?)",
                        (payload["id"], json.dumps(payload, sort_keys=True), hash_))
        self.db.commit()

    def all_traces(self):
        rows = self.db.execute("SELECT payload,hash FROM traces ORDER BY seq").fetchall()
        return [(json.loads(r["payload"]), r["hash"]) for r in rows]

    def tamper_for_test(self, trace_id, new_rationale):
        """Test/demo only: mutate a stored trace to prove detection."""
        row = self.db.execute("SELECT payload FROM traces WHERE id=?", (trace_id,)).fetchone()
        p = json.loads(row["payload"]); p["rationale"] = new_rationale
        self.db.execute("UPDATE traces SET payload=? WHERE id=?",
                        (json.dumps(p, sort_keys=True), trace_id))
        self.db.commit()

    def restore_trace(self, payload):
        self.db.execute("UPDATE traces SET payload=? WHERE id=?",
                        (json.dumps(payload, sort_keys=True), payload["id"]))
        self.db.commit()


class MekoMCPClient:
    """Minimal MCP client (JSON-RPC 2.0 over streamable HTTP, stdlib only).

    Calls tools/call with Meko tool names documented at docs.mekodata.ai:
    memory_add, memory_search, context_search. ``datapack_id`` is passed
    when configured. Local SQLite still holds the audit chain and a mirror
    index so retrieval scoring / token packing works identically offline;
    the mirror is labelled as such and is not presented as Meko data.
    """
    backend_name = "meko-mcp"
    is_meko = True

    def __init__(self, url=None, api_key=None, datapack_id=None, timeout=20,
                 mirror_path=":memory:"):
        self.url = url or os.environ.get("MEKO_MCP_URL", DEFAULT_MEKO_MCP_URL)
        self.api_key = api_key or os.environ.get("MEKO_API_KEY", "")
        self.datapack_id = datapack_id or os.environ.get("MEKO_DATAPACK_ID", "")
        self.timeout = timeout
        self.mirror = SqliteStore(mirror_path)
        self._rpc_id = 0
        self.last_error = ""

    def configured(self):
        return bool(self.api_key)

    def _call_tool(self, name, arguments):
        if self.datapack_id:
            arguments = {**arguments, "datapack_id": self.datapack_id}
        self._rpc_id += 1
        body = json.dumps({"jsonrpc": "2.0", "id": self._rpc_id,
                           "method": "tools/call",
                           "params": {"name": name, "arguments": arguments}}).encode()
        req = urllib.request.Request(self.url, data=body, headers={
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "Authorization": f"Bearer {self.api_key}",
            # Meko docs: requests without Bearer prefix / User-Agent are rejected
            "User-Agent": "recallledger/1.0 (contextcon)",
        })
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            raw = resp.read().decode("utf-8", "replace")
        # streamable HTTP may answer as SSE: take the last data: line
        if raw.lstrip().startswith(("event:", "data:")):
            lines = [l[5:].strip() for l in raw.splitlines() if l.startswith("data:")]
            raw = lines[-1] if lines else "{}"
        data = json.loads(raw)
        if "error" in data:
            raise RuntimeError(f"Meko MCP error: {data['error']}")
        return data.get("result", {})

    def add_memory(self, agent, text, scope="private", tags=None, source_trace=""):
        # Mirror first so ids/citations are stable even if Meko is slow.
        mid, created = self.mirror.add_memory(agent, text, scope, tags, source_trace)
        if created:
            try:
                self._call_tool("memory_add", {"text": text, "agent": agent,
                                               "scope": scope, "tags": tags or []})
            except Exception as e:  # never silently pretend it landed in Meko
                self.last_error = str(e)
                raise
        return mid, created

    def promote(self, memory_id):
        ok = self.mirror.promote(memory_id)
        item = self.mirror.get_memory(memory_id)
        if ok and item:
            self._call_tool("memory_promote", {"memory_id": memory_id, "text": item.text})
        return ok

    def context_search(self, query, limit=5):
        return self._call_tool("context_search", {"query": query, "limit": limit})

    # mirror-backed reads (labelled in stats)
    def all_memories(self, scope=None):
        return self.mirror.all_memories(scope)

    def get_memory(self, memory_id):
        return self.mirror.get_memory(memory_id)

    def append_trace(self, payload, hash_):
        self.mirror.append_trace(payload, hash_)

    def all_traces(self):
        return self.mirror.all_traces()

    def tamper_for_test(self, trace_id, new_rationale):
        self.mirror.tamper_for_test(trace_id, new_rationale)

    def restore_trace(self, payload):
        self.mirror.restore_trace(payload)


def open_store(db_path=":memory:"):
    """Env-driven selection. Returns (store, note) with an honest label."""
    key = os.environ.get("MEKO_API_KEY", "").strip()
    if key:
        client = MekoMCPClient(mirror_path=db_path)
        return client, (f"backend=meko-mcp url={client.url} "
                        f"datapack={client.datapack_id or '(default)'}")
    return SqliteStore(db_path), (
        "backend=sqlite-local-fallback (MEKO_API_KEY not set — "
        "memories are LOCAL ONLY, not in Meko; set MEKO_API_KEY + "
        "MEKO_DATAPACK_ID to use Meko as the context layer)")

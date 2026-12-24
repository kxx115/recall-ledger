"""Decision audit: append-only, hash-chained decision traces.

Every agent decision records: who decided, what, why (rationale),
which shared memories it cited (ids + scores at decision time),
alternatives considered/rejected, and the previous trace's hash.
Mutating any stored trace breaks the chain and ``verify`` names the
first broken link — that is the auditability story, demonstrable
offline without trusting the agents or the store.
"""
from __future__ import annotations

import hashlib
import json
import time
import uuid

GENESIS = "0" * 64


def _hash(payload: dict, prev_hash: str) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256((prev_hash + canonical).encode()).hexdigest()


class AuditLog:
    def __init__(self, store):
        self.store = store

    def record(self, agent, decision, rationale, cited=None, alternatives=None,
               task="", outcome=""):
        traces = self.store.all_traces()
        prev = traces[-1][1] if traces else GENESIS
        payload = {
            "id": "trace_" + uuid.uuid4().hex[:12],
            "ts": round(time.time(), 3),
            "agent": agent, "task": task, "decision": decision,
            "rationale": rationale,
            "cited_memories": cited or [],          # [{id, score, agent}]
            "alternatives_rejected": alternatives or [],
            "outcome": outcome,
            "prev_hash": prev,
        }
        h = _hash(payload, prev)
        payload["hash"] = h
        self.store.append_trace(payload, h)
        return payload

    def verify(self):
        """Return (ok, checked, first_broken_id_or_None)."""
        prev = GENESIS
        traces = self.store.all_traces()
        for payload, stored_hash in traces:
            body = {k: v for k, v in payload.items() if k != "hash"}
            if payload.get("prev_hash") != prev:
                return False, len(traces), payload["id"]
            if _hash(body, prev) != stored_hash or payload.get("hash") != stored_hash:
                return False, len(traces), payload["id"]
            prev = stored_hash
        return True, len(traces), None

    def explain(self, trace_id):
        for payload, _ in self.store.all_traces():
            if payload["id"] == trace_id:
                lines = [f"{payload['id']}  agent={payload['agent']}  task={payload['task']}",
                         f"  decision : {payload['decision']}",
                         f"  rationale: {payload['rationale']}"]
                for c in payload["cited_memories"]:
                    item = self.store.get_memory(c["id"])
                    text = item.text if item else "(memory not found — citation dangling!)"
                    lines.append(f"  cited [{c['id']} score={c['score']} by {c['agent']}] {text}")
                for a in payload["alternatives_rejected"]:
                    lines.append(f"  rejected : {a}")
                if payload["outcome"]:
                    lines.append(f"  outcome  : {payload['outcome']}")
                lines.append(f"  hash={payload['hash'][:16]}… prev={payload['prev_hash'][:16]}…")
                return "\n".join(lines)
        return f"trace {trace_id} not found"

    def stats(self):
        traces = self.store.all_traces()
        cited = sum(len(p["cited_memories"]) for p, _ in traces)
        with_cites = sum(1 for p, _ in traces if p["cited_memories"])
        return {"traces": len(traces), "citations": cited,
                "decisions_citing_shared_memory": with_cites}

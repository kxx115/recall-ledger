"""End-to-end demo: 12 incidents, 3 agents, shared memory, audit, tokens."""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from examples.scenario import build_tasks  # noqa: E402
from .agents import Agent, run_task
from .audit import AuditLog
from .benchmark import compare
from .store import open_store


def run_demo(db_path=":memory:", verbose=True):
    store, note = open_store(db_path)
    audit = AuditLog(store)
    agents = {n: Agent(n, store, audit) for n in ("planner", "coder", "reviewer")}
    tasks = build_tasks()
    results = []
    if verbose:
        print(f"RecallLedger demo — {note}")
        print(f"{'task':<18} {'reused shared?':<15} {'retrieval tok':<14} reasoning tok")
    for task in tasks:
        r = run_task(agents, task)
        results.append(r)
        if verbose:
            print(f"{r['task']:<18} {str(r['reused_shared_memory']):<15} "
                  f"{r['retrieval_tokens']:<14} {r['reasoning_tokens']}")
    bench = compare(tasks, results)
    ok, checked, broken = audit.verify()
    # tamper-evidence check on a copy of the first trace's rationale
    first = store.all_traces()[0][0]
    store.tamper_for_test(first["id"], "rewritten after the fact")
    ok_after, _, broken_after = audit.verify()
    store.restore_trace(first)  # demo must not leave a broken chain behind
    ok_restored, _, _ = audit.verify()
    summary = {
        "backend_note": note,
        "benchmark": bench,
        "audit": {**audit.stats(), "chain_valid_before_tamper": ok,
                  "traces_checked": checked,
                  "tamper_detected": (not ok_after),
                  "tamper_first_broken_trace": broken_after,
                  "chain_valid_after_restore": ok_restored},
        "memories": {"total": len(store.all_memories()),
                     "shared": len(store.all_memories("shared")),
                     "private": len(store.all_memories("private"))},
        "results": results,
    }
    if verbose:
        print("\nToken comparison (same estimator, measured on this corpus):")
        for k, v in bench.items():
            print(f"  {k}: {v}")
        print(f"\nAudit: {summary['audit']}")
        print(f"Memories: {summary['memories']}")
        print("\nExample explanation (a reuse decision):")
        reuse = next(r for r in results if r["reused_shared_memory"])
        # note: chain was tampered above for the demo; explanation still reads payload
        print(audit.explain(reuse["traces"][1]))
    return summary


if __name__ == "__main__":
    out = run_demo(db_path=os.environ.get("RECALLLEDGER_DB", ":memory:"))
    if "--json" in sys.argv:
        print(json.dumps(out, indent=2, default=str))

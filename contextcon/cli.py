"""CLI: python -m contextcon {demo|search|audit|stats|serve}"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from .audit import AuditLog
from .demo import run_demo
from .retrieval import pack_context, render_context
from .store import open_store

DB = os.environ.get("RECALLLEDGER_DB", "recallledger.db")


def main(argv=None):
    p = argparse.ArgumentParser(prog="recallledger")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("demo")
    s = sub.add_parser("search"); s.add_argument("query"); s.add_argument("--budget", type=int, default=400)
    a = sub.add_parser("audit"); a.add_argument("action", choices=["verify", "explain"]); a.add_argument("trace_id", nargs="?")
    sub.add_parser("stats")
    v = sub.add_parser("serve"); v.add_argument("--port", type=int, default=8765)
    args = p.parse_args(argv)

    if args.cmd == "demo":
        run_demo(db_path=DB if DB != ":memory:" else ":memory:")
        return 0
    store, note = open_store(DB)
    print(note)
    if args.cmd == "search":
        packed, used = pack_context(args.query, store.all_memories("shared"), args.budget)
        print(render_context(packed) or "(no shared memory matched)")
        print(f"tokens_used={used} budget={args.budget}")
    elif args.cmd == "audit":
        audit = AuditLog(store)
        if args.action == "verify":
            ok, n, broken = audit.verify()
            print(json.dumps({"valid": ok, "traces_checked": n, "first_broken": broken}))
            return 0 if ok else 1
        print(audit.explain(args.trace_id or ""))
    elif args.cmd == "stats":
        print(json.dumps({"memories": len(store.all_memories()),
                          "shared": len(store.all_memories("shared")),
                          **AuditLog(store).stats()}, indent=2))
    elif args.cmd == "serve":
        from .web import serve
        serve(store, args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

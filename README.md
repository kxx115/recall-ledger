# RecallLedger — shared memory agents can cite, and auditors can verify

**ContextCon: Remember Everything** (Yugabyte × HackerEarth) submission —
auditability + token-efficiency themes.

Three agents (planner / coder / reviewer) work the same queue of recurring
production incidents. The first time a failure class appears, the coder
investigates and **promotes the lesson from private to shared memory**.
Every later occurrence — by any agent — retrieves that lesson instead of
re-deriving it. Every decision is written to a **hash-chained audit log**
that cites the exact memories (id + retrieval score) it relied on, so a
human can replay *why* an agent acted, and any later edit to the record
is detectable.

## Measured results (demo corpus, reproducible)

12 incidents = 4 failure classes × 3 occurrences, run 2026-12-23:

| Strategy | Tokens (est.) |
|---|---:|
| A. Context-stuffing (full history in every agent prompt) | 97,605 |
| B. Private-only memory (no sharing) | 6,810 |
| **C. RecallLedger shared memory (top-k, budget-packed)** | **4,296** |

- **−95.6% vs context-stuffing, −36.9% vs private-only**
- 8 / 12 tasks resolved by reusing shared memory (all 2nd/3rd occurrences)
- 36 decision traces, 34 memory citations, 28 decisions citing shared memory
- 4 shared lessons stored once each (dedup: same fact learned twice = 1 row)
- Audit chain verifies; tampering with one stored rationale is detected
  and the first broken trace is named

Honest boundaries: token counts use a chars/4 estimator, identical on all
three strategies. C is measured from the actual run (retrieval packing +
reasoning text). A and B are arithmetic models over the same corpus
(A: 3 agents × full history each task; B: repeat investigation when the
knowledge isn't shared), not separate LLM runs — the agents here are
deterministic by design, because the claim is about the memory/audit/token
layer, not a particular model. Any LLM or MCP client can sit behind the
same interface.

## Meko integration (the context layer)

Meko is the intended backend: one MCP endpoint, `memory_add` /
`memory_promote` / `context_search` tools, `datapack_id` selecting the
governed datapack.

```bash
cp .env.example .env   # then fill in:
export MEKO_API_KEY=...            # from Meko portal: Settings > API Keys
export MEKO_DATAPACK_ID=...        # your datapack
export MEKO_MCP_URL=https://mcp.mekodata.ai/mcp   # default
python3 -m contextcon demo
```

**Fallback honesty:** with no `MEKO_API_KEY`, the app uses a local SQLite
store and every surface (CLI banner, demo, dashboard) labels it
`sqlite-local-fallback — memories are LOCAL ONLY, not in Meko`. It never
claims Meko storage it didn't do. The Meko client is verified in tests
against a local mock MCP server (JSON-RPC `tools/call`, Bearer + User-Agent
headers, datapack routing) — that proves the wire shape, **not** live Meko.
Live verification requires a real key; get one via the Meko signup linked
from the ContextCon HackerEarth page, then re-run the demo — the banner
switches to `backend=meko-mcp`.

The audit chain always lives locally (SQLite) even when memories are in
Meko, deliberately: chain verification must work offline, without trusting
the store that holds the memories.

## Quickstart (pure stdlib, Python ≥ 3.10, zero dependencies)

```bash
python3 -m contextcon demo                 # 12 incidents, token table, audit check
python3 -m unittest discover -s tests -v   # 10 tests
python3 -m contextcon search "checkout database pool exhausted"
python3 -m contextcon audit verify
python3 -m contextcon audit explain <trace_id>
python3 -m contextcon stats
python3 -m contextcon serve --port 8765    # dashboard: memories + traces + chain status
```

## How it works

```
task ─▶ planner ──recall(shared, budget)──▶ decision trace (cites memory ids+scores)
     ─▶ coder   ──recall──▶ apply cited fix, or investigate ─▶ private memory ─▶ promote ─▶ shared
     ─▶ reviewer──recall──▶ verdict trace (flags uncited reuse)
audit: trace_n.hash = sha256(trace_{n-1}.hash ‖ canonical_json(trace_n))
retrieval: IDF keyword score + tag/entity boost + recency decay, greedy pack under token budget
```

- `contextcon/store.py` — Meko MCP client + SQLite fallback, env-selected, honestly labelled
- `contextcon/retrieval.py` — explainable scoring + token-budget packing
- `contextcon/audit.py` — hash-chained decision traces, `verify` / `explain`
- `contextcon/agents.py` — planner/coder/reviewer, private→shared promotion
- `contextcon/benchmark.py` — A/B/C token comparison on the same corpus
- `examples/scenario.py` — seeded incident corpus

## Why this wins the two open themes

- **Auditability:** not a log file — a tamper-evident chain where each
  decision names its evidence. "Why did the agent restart the exporter
  instead of raising the pool size?" → `audit explain` prints the cited
  lesson, its score, who learned it, and what was rejected.
- **Token efficiency:** measured, not asserted — same corpus, same
  estimator, three strategies, numbers above, reproducible with one command.

License: MIT.

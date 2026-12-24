# Demo video script (<5 min, target 4:30)

Record terminal + dashboard. Before recording: set MEKO_API_KEY /
MEKO_DATAPACK_ID so the banner shows `backend=meko-mcp` (if no key yet,
say the fallback line honestly — do not fake it).

**0:00–0:30 Hook.** "Three agents, same incident queue. The expensive
failure isn't the outage — it's the second agent re-investigating what the
first already solved, and nobody being able to prove why either acted.
RecallLedger fixes both: shared memory in Meko, and a decision audit chain."

**0:30–1:00 Setup.** Show `.env.example`, export MEKO_* vars, point at the
banner line naming the backend. "Meko is the context layer — one MCP
endpoint, one datapack. No key? It falls back to local SQLite and *says
so*. It never lies about where memory lives."

**1:00–2:15 Demo run.** `python3 -m contextcon demo`. Narrate the table:
first round investigates (reasoning ≈448 tokens), rounds 2–3 reuse shared
memory (≈86). "8 of 12 tasks resolved from memory another agent promoted.
The coder learned it privately, promoted it, and the planner and reviewer
— who never saw the original incident — cite it."

**2:15–3:15 Token numbers.** Point at A/B/C table: 97,605 stuffing vs
6,810 private-only vs 4,296 shared. "Minus 95.6% against stuffing, minus
36.9% against private memory. Same corpus, same estimator, methodology in
the README — and you can re-run it."

**3:15–4:10 Audit.** `audit explain <reuse trace>`: decision, rationale,
cited memory id + score + author, rejected alternative. Then tamper demo
from the test/demo output: "Edit one stored rationale and verification
fails, naming the first broken trace. That's the difference between a log
and an audit trail." Show dashboard (`serve`) chain = VALID.

**4:10–4:30 Close.** "One agent learns. Every agent reuses. Every decision
proves why. RecallLedger — pure stdlib, 10 tests, Meko via MCP. Repo link
below."

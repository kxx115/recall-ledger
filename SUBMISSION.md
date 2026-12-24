# HackerEarth submission copy — ContextCon: Remember Everything

Deadline: 17 Jan 2027, 11:59 PM PT. Judging: use of Meko 30% · impact 25% ·
technical execution 20% · innovation 15% · presentation 10%.
Required: demo video <5 min + public GitHub repo. Optional: docs + measured
token/relevance numbers (we include both).

> ⚠️ Before submitting: create a Meko account (signup linked from the
> HackerEarth ContextCon page), create a datapack, generate an API key,
> set MEKO_API_KEY + MEKO_DATAPACK_ID, re-run `python3 -m contextcon demo`,
> confirm the banner reads `backend=meko-mcp`, and record the video against
> the live backend. Until then the honest status is: Meko client implemented
> + mock-tested, live Meko not yet verified (no key at build time).

---

## Project title
RecallLedger — shared memory agents can cite, and auditors can verify

## Tagline
One agent learns the fix. Every agent reuses it. Every decision proves why.

## Problem
Multi-agent systems forget twice: each agent re-derives what another already
learned (burning tokens), and afterwards nobody can reconstruct why an agent
acted. Context-stuffing the full history into every prompt fixes the first
problem by making the second one unaffordable.

## Solution
RecallLedger gives planner/coder/reviewer agents one governed shared memory
(Meko datapack via MCP) with an explicit private→shared promotion step, and
writes every decision to a hash-chained audit log citing the exact memories
(id + retrieval score) it relied on. Retrieval is score-ranked and packed
under a token budget instead of stuffing history.

## How we use Meko
Meko is the context layer: a single MCP endpoint
(https://mcp.mekodata.ai/mcp), `memory_add` for lessons, `memory_promote`
for private→shared, `context_search` for recall, `datapack_id` selecting the
project datapack — configured purely by environment
(MEKO_API_KEY / MEKO_DATAPACK_ID / MEKO_MCP_URL). Without a key the app runs
on a clearly-labelled local SQLite fallback and says so in every banner; it
never pretends local rows are in Meko. The audit chain is kept locally on
purpose so verification works offline without trusting the memory store.

## Measured results (12 incidents, 4 failure classes × 3 occurrences)
- Context-stuffing: 97,605 tokens (est.) · Private-only memory: 6,810 ·
  **RecallLedger shared memory: 4,296 (−95.6% / −36.9%)**
- 8/12 tasks resolved by reusing shared memory; 36 decision traces,
  34 citations; tampering with a stored decision is detected and located.
- Estimator (chars/4) identical across strategies; methodology and caveats
  in README. Reproduce: `python3 -m contextcon demo`.

## Tech stack
Python 3 stdlib only (zero dependencies), Meko MCP (JSON-RPC over HTTP),
SQLite fallback + audit chain, unittest (10 tests incl. mock-MCP wire test),
stdlib dashboard.

## What's next
Live Meko datapack demo, LLM agents (Claude/Cursor/Codex via MCP) behind the
same interface, relevance feedback loop (cited-and-worked memories rank up).

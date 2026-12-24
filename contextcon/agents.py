"""Three deterministic agents sharing one memory.

Deterministic on purpose: the hackathon claim is about the memory /
audit / token layer, not about a particular LLM. Any LLM (Claude,
Cursor, Codex…) can sit behind the same interface; here rule-based
agents make the demo reproducible and the numbers auditable.

Flow per task:
  planner  -> retrieves shared memory, records a plan decision
  coder    -> retrieves again (sees planner's promoted facts), acts,
              writes a private memory, promotes the durable fact
  reviewer -> checks the decision cites memory, records verdict
Private memory is visible only to its owner; promotion is the
explicit private -> shared step (Meko's memory_promote analogue).
"""
from __future__ import annotations

from .retrieval import pack_context, estimate_tokens


class Agent:
    def __init__(self, name, store, audit):
        self.name, self.store, self.audit = name, store, audit

    def visible_memories(self):
        return [m for m in self.store.all_memories()
                if m.scope == "shared" or m.agent == self.name]

    def recall(self, query, token_budget=400, top_k=5):
        return pack_context(query, self.visible_memories(), token_budget, top_k)

    def learn(self, text, tags=None, promote=False, source_trace=""):
        mid, created = self.store.add_memory(self.name, text, "private", tags, source_trace)
        if promote:
            self.store.promote(mid)
        return mid, created

    def decide(self, task, decision, rationale, packed, alternatives=None, outcome=""):
        cited = [{"id": m.id, "score": m.score, "agent": m.agent} for m in packed]
        return self.audit.record(self.name, decision, rationale, cited,
                                 alternatives, task, outcome)


def run_task(agents, task, known_fix=None, tags=None):
    """One incident/task through planner -> coder -> reviewer.

    known_fix=None means nobody has solved this class of problem yet:
    the coder must derive it (expensive, long reasoning = many tokens)
    and then promote the lesson so the next agent reuses it cheaply.
    Returns per-task measurements used by the token comparison.
    """
    planner, coder, reviewer = agents["planner"], agents["coder"], agents["reviewer"]
    query = task["title"] + " " + task["symptom"]

    packed_p, tok_p = planner.recall(query)
    reused = [m for m in packed_p if m.scope == "shared"]
    plan_trace = planner.decide(
        task["id"],
        f"Plan: {'reuse shared fix' if reused else 'investigate from scratch'} for {task['title']}",
        ("Shared memory already covers this failure class." if reused
         else "No shared memory matched; first occurrence."),
        packed_p,
        alternatives=["Escalate to human on-call"] if reused else [])

    packed_c, tok_c = coder.recall(query)
    if reused:
        fix = reused[0].text
        reasoning_tokens = estimate_tokens(fix) + 40   # apply known fix
        outcome = "resolved by reusing shared memory"
    else:
        fix = known_fix or f"Derived fix for {task['title']}: {task['symptom']} -> apply remediation, verify, monitor."
        # deriving from scratch: long investigation transcript
        reasoning_tokens = estimate_tokens(task["investigation"]) if "investigation" in task else 900
        outcome = "resolved by first-time investigation"
    coder_trace = coder.decide(task["id"], f"Apply fix: {fix[:120]}",
                               "Highest-scored cited memory matches symptom." if reused
                               else "Investigation isolated root cause.",
                               packed_c, outcome=outcome)
    # durable lesson: private first, then promoted to shared for everyone
    lesson = task.get("lesson") or fix
    mid, created = coder.learn(lesson, tags=tags or task.get("tags", []),
                               promote=True, source_trace=coder_trace["id"])

    packed_r, tok_r = reviewer.recall(query)
    verdict = "approve" if coder_trace["cited_memories"] or not reused else "flag: uncited reuse"
    reviewer.decide(task["id"], f"Review verdict: {verdict}",
                    "Decision trace cites its evidence." if verdict == "approve"
                    else "Reuse without citation is not auditable.",
                    packed_r, outcome=outcome)

    return {
        "task": task["id"], "reused_shared_memory": bool(reused),
        "retrieval_tokens": tok_p + tok_c + tok_r,
        "reasoning_tokens": reasoning_tokens,
        "lesson_memory_id": mid, "lesson_new": created,
        "traces": [plan_trace["id"], coder_trace["id"]],
    }

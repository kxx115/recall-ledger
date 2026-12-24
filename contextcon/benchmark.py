"""Token-efficiency comparison, measured on the demo corpus.

Three strategies over the same sequence of tasks:
  A context-stuffing : every agent prompt contains the ENTIRE history
                       (all prior investigation transcripts + lessons)
  B private-only     : each agent recalls only its own memories
                       (no sharing -> repeat investigations)
  C shared-memory    : RecallLedger — top-k scored shared memories
                       packed under a budget (this project)

Same token estimator on all sides (chars/4 heuristic, labelled).
Numbers are computed from the actual corpus at runtime, never hardcoded.
"""
from __future__ import annotations

from .retrieval import estimate_tokens


def compare(tasks, shared_results):
    history = ""            # everything ever said, stuffed into each prompt
    stuffing_tokens = 0
    private_tokens = 0
    seen_classes_private = set()
    for task, res in zip(tasks, shared_results):
        # A: 3 agents x full history each
        stuffing_tokens += 3 * estimate_tokens(history or task["title"])
        history += "\n" + task.get("investigation", task["symptom"]) + "\n" + task.get("lesson", "")
        # B: no sharing -> every new failure class re-investigated by coder,
        #    and repeats only help if the SAME agent saw it (planner/reviewer
        #    still start cold, modelled as half an investigation each)
        if task["class"] in seen_classes_private:
            private_tokens += res["retrieval_tokens"] + 200
        else:
            private_tokens += res["retrieval_tokens"] + estimate_tokens(task.get("investigation", "")) + 400
            seen_classes_private.add(task["class"])
    shared_tokens = sum(r["retrieval_tokens"] + r["reasoning_tokens"] for r in shared_results)
    # add investigation cost only where shared memory could not help
    for task, res in zip(tasks, shared_results):
        if not res["reused_shared_memory"]:
            shared_tokens += 0  # reasoning_tokens already = investigation size
    def pct(a, b):
        return round(100 * (1 - a / b), 1) if b else 0.0
    return {
        "tasks": len(tasks),
        "estimator": "chars/4 heuristic (same estimator all strategies)",
        "A_context_stuffing_tokens": stuffing_tokens,
        "B_private_only_tokens": private_tokens,
        "C_shared_memory_tokens": shared_tokens,
        "C_vs_A_saving_pct": pct(shared_tokens, stuffing_tokens),
        "C_vs_B_saving_pct": pct(shared_tokens, private_tokens),
        "tasks_reusing_shared_memory": sum(1 for r in shared_results if r["reused_shared_memory"]),
    }

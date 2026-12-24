"""Relevance retrieval + token-budget packing (stdlib only).

Scoring mirrors the signals Meko documents for memory search
(semantic/keyword/entity) with a transparent local approximation:
keyword overlap (IDF-weighted) + tag/entity boost + recency decay.
Every score is explainable — the audit trail records which memories
were packed and at what score.
"""
from __future__ import annotations

import math
import re
import time
from collections import Counter

STOP = set("the a an and or of to in is it for on with as at by be this that from".split())


def tokenize(text):
    return [w for w in re.findall(r"[a-z0-9_]+", text.lower()) if w not in STOP and len(w) > 2]


def estimate_tokens(text):
    """Heuristic estimate (~4 chars/token for English prose).

    Labelled an estimate everywhere it is reported; relative comparison
    between strategies uses the same estimator on both sides.
    """
    return max(1, math.ceil(len(text) / 4))


def score_memories(query, memories, now=None):
    now = now or time.time()
    q = Counter(tokenize(query))
    if not q or not memories:
        return []
    df = Counter()
    docs = []
    for m in memories:
        toks = Counter(tokenize(m.text + " " + " ".join(m.tags)))
        docs.append(toks)
        for t in toks:
            df[t] += 1
    n = len(memories)
    scored = []
    for m, toks in zip(memories, docs):
        kw = 0.0
        for term, qc in q.items():
            if term in toks:
                idf = math.log(1 + n / (1 + df[term]))
                kw += qc * (1 + math.log1p(toks[term])) * idf
        entity = 0.5 * sum(1 for t in m.tags if t.lower() in query.lower())
        age_h = max(0.0, (now - m.created_at) / 3600) if m.created_at else 0.0
        recency = 0.2 * math.exp(-age_h / 72)
        m.score = round(kw + entity + recency, 4) if kw > 0 else 0.0
        if m.score > 0:
            scored.append(m)
    return sorted(scored, key=lambda m: -m.score)


def pack_context(query, memories, token_budget=400, top_k=5):
    """Greedy pack highest-scored memories under a token budget.

    Returns (packed_items, tokens_used). This is the token-efficiency
    lever: instead of stuffing the whole history into every prompt,
    each agent receives only the memories that scored for its task.
    """
    ranked = score_memories(query, memories)[:top_k]
    packed, used = [], 0
    for m in ranked:
        cost = estimate_tokens(m.text) + 8  # id/agent framing overhead
        if used + cost > token_budget and packed:
            continue
        packed.append(m)
        used += cost
    return packed, used


def render_context(packed):
    return "\n".join(f"[{m.id} by {m.agent} score={m.score}] {m.text}" for m in packed)

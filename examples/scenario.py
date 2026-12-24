"""Seeded scenario: recurring production incidents, 4 failure classes x 3 occurrences.
First occurrence must be investigated; occurrences 2-3 should reuse shared memory.
Investigation transcripts are intentionally verbose — that verbosity is exactly
what context-stuffing would re-send on every later task.
"""

def _inv(title, detail):
    base = (f"Investigation log for {title}. Checked dashboards, correlated deploy markers, "
            f"read service logs line by line, compared p50/p95/p99 latency, inspected connection "
            f"pool metrics, reviewed recent config changes, reproduced in staging, bisected the "
            f"change set, and ruled out DNS, TLS, and downstream saturation before isolating: {detail} "
            f"Verified the fix under load, watched error budget burn rate return to normal, "
            f"and wrote up the timeline for the incident review with timestamps and owners.")
    return base * 3

CLASSES = [
    ("db-pool", "Checkout API 503s, database connection pool exhausted",
     "idle connections leaked by the report exporter holding transactions open",
     "Lesson db-pool: checkout 503 + pool exhausted -> report exporter leaks idle transactions; set idle_in_transaction_session_timeout=60s and restart exporter, do not raise pool size first.",
     ["database", "pool", "checkout"]),
    ("cache-stampede", "Product pages slow, cache stampede after deploy",
     "all cache keys expired simultaneously after deploy, thundering herd on origin",
     "Lesson cache-stampede: slow product pages right after deploy -> cache keys expired together; enable stale-while-revalidate and jitter TTLs, warm top 100 keys before shifting traffic.",
     ["cache", "deploy", "latency"]),
    ("queue-backlog", "Order emails delayed, worker queue backlog growing",
     "one poison message retrying forever blocks the single-threaded email worker",
     "Lesson queue-backlog: delayed order emails + growing backlog -> poison message retry loop; move message to dead-letter queue after 5 attempts and alert on DLQ depth, then drain.",
     ["queue", "email", "worker"]),
    ("tls-expiry", "Partner webhook failing, TLS handshake errors",
     "partner rotated certificate chain, pinned intermediate CA no longer matches",
     "Lesson tls-expiry: partner webhook TLS handshake failure -> partner rotated intermediate CA; refresh trust bundle from partner status page, never disable certificate verification.",
     ["tls", "webhook", "partner"]),
]

def build_tasks():
    tasks = []
    for round_ in range(3):
        for cls, title, detail, lesson, tags in CLASSES:
            tasks.append({
                "id": f"{cls}-{round_+1}", "class": cls,
                "title": title, "symptom": detail, "lesson": lesson,
                "tags": tags, "investigation": _inv(title, detail),
            })
    return tasks

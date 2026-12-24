"""Stdlib dashboard: shared memories, decision traces, chain status."""
from __future__ import annotations

import html
from http.server import BaseHTTPRequestHandler, HTTPServer

from .audit import AuditLog


def render(store, note=""):
    audit = AuditLog(store)
    ok, n, broken = audit.verify()
    mems = "".join(
        f"<tr><td>{html.escape(m.id)}</td><td>{html.escape(m.agent)}</td>"
        f"<td>{m.scope}</td><td>{html.escape(m.text)}</td></tr>"
        for m in store.all_memories())
    traces = "".join(
        f"<tr><td>{html.escape(p['id'])}</td><td>{html.escape(p['agent'])}</td>"
        f"<td>{html.escape(p['decision'])}</td>"
        f"<td>{len(p['cited_memories'])} cited</td>"
        f"<td><code>{p['hash'][:12]}…</code></td></tr>"
        for p, _ in store.all_traces())
    return f"""<!doctype html><title>RecallLedger</title>
<style>body{{font-family:system-ui;margin:2rem;max-width:1000px}}table{{border-collapse:collapse;width:100%}}
td,th{{border:1px solid #ccc;padding:.4rem;text-align:left;vertical-align:top}}</style>
<h1>RecallLedger — shared memory + decision audit</h1>
<p>{html.escape(note)}</p>
<p>Audit chain: <b>{'VALID' if ok else 'BROKEN at ' + str(broken)}</b> ({n} traces)</p>
<h2>Memories</h2><table><tr><th>id</th><th>agent</th><th>scope</th><th>text</th></tr>{mems}</table>
<h2>Decision traces</h2><table><tr><th>id</th><th>agent</th><th>decision</th><th>citations</th><th>hash</th></tr>{traces}</table>"""


def serve(store, port=8765, note=""):
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            body = render(store, note).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        def log_message(self, *a):
            pass
    print(f"dashboard http://127.0.0.1:{port}")
    HTTPServer(("127.0.0.1", port), H).serve_forever()

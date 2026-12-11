"""Catalogue certification - the sandbox web (2026-12-11, owner: "External systems may be sandboxed").

Serves review/catalogue/fixtures/web/<name>/... on 127.0.0.1:8799 (the only host a test account's job may touch, see
kino_state.FIXTURE_HOSTS) and records every form submission / POST into review/catalogue/sink/web.jsonl, marked simulated.
Nothing here reaches the internet.

    python fixture_server.py            # foreground
"""
import json
import os
import sys
import time
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.parse import parse_qs, urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HERE, "fixtures", "web")
SINK = os.path.join(HERE, "sink")
PORT = 8799


def _record(rec):
    os.makedirs(SINK, exist_ok=True)
    with open(os.path.join(SINK, "web.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(dict(rec, t=time.time(), simulated=True, kind="web"), ensure_ascii=False) + "\n")


class H(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=WEB, **k)

    def log_message(self, fmt, *args):
        pass

    def _body(self):
        n = min(int(self.headers.get("Content-Length") or 0), 200000)
        raw = self.rfile.read(n) if n else b""
        txt = raw.decode("utf-8", "replace")
        ct = str(self.headers.get("Content-Type") or "")
        if "json" in ct:
            try:
                return json.loads(txt)
            except Exception:
                return txt
        if "x-www-form-urlencoded" in ct:
            return {k: v[0] if len(v) == 1 else v for k, v in parse_qs(txt).items()}
        return txt

    def do_POST(self):
        p = urlsplit(self.path)
        _record({"method": "POST", "path": p.path, "query": p.query, "data": self._body(),
                 "ua": str(self.headers.get("User-Agent") or "")[:120]})
        page = ("<!DOCTYPE html><html><body><h1>Merci</h1><p>Votre message a bien été reçu. / Your message was received.</p>"
                "</body></html>").encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(page)))
        self.end_headers()
        self.wfile.write(page)

    def do_GET(self):
        p = urlsplit(self.path)
        if p.query and ("submit" in p.query or "send" in p.query):
            _record({"method": "GET", "path": p.path, "query": p.query})
        return super().do_GET()


def main():
    os.makedirs(WEB, exist_ok=True)
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    print("sandbox web on http://127.0.0.1:%d/ serving %s" % (PORT, WEB), flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    sys.exit(main())

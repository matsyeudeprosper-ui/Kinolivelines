"""Loopback-only Lab HTTP boundary, with an explicit dialogue adapter.

Not a deployment launcher. Do not start on the production VPS before account,
filesystem and network isolation have been independently verified.
"""
import hmac
import json
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from kino_lab_dialogue import LabDialogue
from kino_lab_assets import icon, manifest

PORT = 18787
MAX_BODY = 32768
WEB = Path(__file__).resolve().parent / "kinolab_web"
STATIC = {"/kinochat": ("index.html", "text/html; charset=utf-8"),
          "/kinochat?v=1": ("index.html", "text/html; charset=utf-8"),
          "/lab.css": ("lab.css", "text/css; charset=utf-8"),
          "/lab.js": ("lab.js", "text/javascript; charset=utf-8")}


def create_server(token, adapter, port=PORT, *, state_path=None, timezone=None, reader=None):
    if not isinstance(token, str) or not 32 <= len(token) <= 256 or not token.isascii():
        raise ValueError("A separate strong Lab token is required")
    dialogue = LabDialogue(adapter, state_path=state_path, timezone=timezone, reader=reader)
    big_icon = icon(512)
    assets = {"/kinolab.webmanifest": (manifest(), "application/manifest+json"),
              "/kinolab.png": (big_icon, "image/png"),
              "/kinolab_round.png": (big_icon, "image/png"),
              "/kinolab_192.png": (icon(192), "image/png")}

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            self.request.settimeout(10)
            super().setup()

        def log_message(self, fmt, *args):
            # Do not log request content, tokens or private conversation text.
            return

        def respond(self, status, data):
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.respond_bytes(status, body, "application/json; charset=utf-8")

        def respond_bytes(self, status, body, content_type):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; manifest-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
            self.end_headers()
            self.wfile.write(body)

        def authorized(self):
            presented = self.headers.get("Authorization", "")
            if not hmac.compare_digest(presented.encode("utf-8"), ("Bearer " + token).encode("utf-8")):
                self.respond(401, {"error": "unauthorized"})
                return False
            return True

        def do_GET(self):
            # Public shell contains no conversation, keys or account state.
            # Only exact fixed assets are served, never a supplied file path.
            if self.path in assets:
                body, mime = assets[self.path]
                self.respond_bytes(200, body, mime)
                return
            if self.path in STATIC:
                filename, mime = STATIC[self.path]
                try:
                    body = (WEB / filename).read_bytes()
                except OSError:
                    self.respond(503, {"error": "Lab interface unavailable"})
                    return
                self.respond_bytes(200, body, mime)
                return
            if not self.authorized():
                return
            if self.path == "/health":
                self.respond(200, {"ok": True, "mode": "lab_dialogue",
                                   "production_actions": False})
            else:
                self.respond(404, {"error": "not found"})

        def do_POST(self):
            if not self.authorized():
                return
            if self.path not in ("/api/chat", "/api/reset"):
                self.respond(404, {"error": "not found"})
                return
            if self.headers.get_content_type() != "application/json" or self.headers.get("Transfer-Encoding"):
                self.respond(415, {"error": "JSON body required"})
                return
            try:
                raw_length = self.headers.get_all("Content-Length") or []
                if len(raw_length) != 1:
                    raise ValueError()
                length = int(raw_length[0])
                if not 0 < length <= MAX_BODY:
                    raise ValueError()
                raw = self.rfile.read(length)
                if len(raw) != length:
                    raise ValueError()
                payload = json.loads(raw)
                if self.path == "/api/reset":
                    if payload != {}:
                        raise ValueError()
                else:
                    if not isinstance(payload, dict) or set(payload) != {"message"}:
                        raise ValueError()
                    message = payload["message"]
                    if not isinstance(message, str) or not message.strip() or len(message) > 4000:
                        raise ValueError()
            except (ValueError, TypeError, OSError):
                self.respond(400, {"error": "invalid request"})
                return
            try:
                if self.path == "/api/reset":
                    dialogue.reset()
                    result = {"ok": True, "mode": "lab_dialogue"}
                else:
                    result = dialogue.turn(message)
            except Exception:
                self.respond(503, {"error": "Lab model unavailable"})
                return
            self.respond(200, result)

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)

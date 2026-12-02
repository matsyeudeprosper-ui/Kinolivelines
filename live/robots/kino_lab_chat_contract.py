"""Environment-specific implementation of the production chat HTTP contract.

Single private test chat, no production database, account or action access.
Receipts reserve inference before it can happen and survive a process restart.
"""
import hashlib
import json
from pathlib import Path
import re
import threading
from kino_lab_dialogue import _save_history

CHAT_ID = "lab-dialogue"

class LabChatContract:
    def __init__(self, dialogue, ledger=None):
        self.dialogue = dialogue
        self.ledger = Path(ledger) if ledger is not None else None
        self._send_lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._busy = False
        self._view = dialogue.snapshot()
        self._receipts = {}
        if self.ledger is not None:
            if not self.ledger.is_absolute() or not self.ledger.parent.is_dir() or self.ledger.is_symlink():
                raise ValueError("Dedicated Lab receipt path required")
            if self.ledger.exists():
                with self.ledger.open("rb") as f:
                    data = f.read(100001)
                if len(data) > 100000:
                    raise ValueError("Receipt ledger exceeds limit")
                self._receipts = json.loads(data)
                if not isinstance(self._receipts, dict) or len(self._receipts) > 256:
                    raise ValueError("Invalid Lab receipt ledger")
                for key, value in self._receipts.items():
                    if (not re.fullmatch(r"[a-f0-9]{32}", key) or not isinstance(value, dict)
                            or set(value) != {"digest", "status"} or not re.fullmatch(r"[a-f0-9]{64}", value["digest"])
                            or value["status"] not in ("reserved", "done")):
                        raise ValueError("Invalid Lab receipt")

    def _record(self, key, digest, status):
        updated = dict(self._receipts, **{key: {"digest": digest, "status": status}})
        if self.ledger is not None:
            _save_history(self.ledger, updated)
        self._receipts = updated

    def _snapshot(self):
        with self._state_lock:
            return {"id": CHAT_ID, "status": "thinking" if self._busy else "ready",
                    "msgs": [{"role": "user" if m["role"] == "user" else "ai",
                              "text": m["text"], "t": m.get("t", 0)}
                             for m in self._view if m["text"]],
                    "pins": [], "jobs": [], "km": ""}

    def dispatch(self, body):
        if not isinstance(body, dict):
            return 400, {"ok": False, "err": "lab_invalid"}
        op = body.get("op")
        if op == "list" and set(body) == {"op"}:
            return 200, {"chats": [{"id": CHAT_ID, "archived": False}]}
        if op in ("get", "open") and set(body) == {"op", "id"} and body["id"] == CHAT_ID:
            return 200, self._snapshot() if op == "get" else {"ok": True}
        if op != "send" or set(body) != {"op", "id", "text", "request_id"} or body["id"] != CHAT_ID:
            return 403, {"ok": False, "err": "lab_not_available"}
        text, key = body["text"], body["request_id"]
        if not isinstance(text, str) or not text.strip() or len(text) > 4000 or not isinstance(key, str) or not re.fullmatch(r"[a-f0-9]{32}", key):
            return 400, {"ok": False, "err": "lab_invalid"}
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        if not self._send_lock.acquire(blocking=False):
            return 409, {"ok": False, "err": "busy"}
        try:
            old = self._receipts.get(key)
            if old:
                if old["digest"] != digest:
                    return 409, {"ok": False, "err": "lab_conflict"}
                return (200, {"ok": True}) if old["status"] == "done" else (409, {"ok": False, "err": "lab_unconfirmed"})
            if len(self._receipts) >= 256:
                return 409, {"ok": False, "err": "lab_receipt_limit"}
            self._record(key, digest, "reserved")
            with self._state_lock:
                self._busy = True
            try:
                self.dialogue.turn(text)
                with self._state_lock:
                    self._view = self.dialogue.snapshot()
                self._record(key, digest, "done")
                return 200, {"ok": True}
            except Exception:
                # A reservation is never silently retried, even if a model
                # or a disk operation failed after inference began.
                return 503, {"ok": False, "err": "lab_unconfirmed"}
        finally:
            with self._state_lock:
                self._busy = False
            self._send_lock.release()

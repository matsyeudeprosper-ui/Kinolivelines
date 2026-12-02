"""Dedicated Lab test adapters; explicit configuration, no production fallback.

The owner must supply a Lab-only project key and configure a provider spending
limit separately. The optional persistent attempt cap is not a monetary budget.
No calls at import time, no retries, no tools, no subscription session.
"""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import threading
import urllib.request


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise RuntimeError("Unexpected provider redirect")


def dialogue_messages(system, history):
    rows = json.loads(history)
    if not isinstance(rows, list) or not 1 <= len(rows) <= 19:
        raise ValueError("Invalid dialogue history")
    messages = []
    for r in rows:
        if not isinstance(r, dict) or set(r) != {"role", "text"} or r["role"] not in ("user", "assistant"):
            raise ValueError("Invalid dialogue record")
        if not isinstance(r["text"], str) or len(r["text"]) > 12000:
            raise ValueError("Invalid dialogue text")
        messages.append({"role": r["role"], "content": r["text"]})
    if not isinstance(system, str) or len(system) > 50000:
        raise ValueError("Invalid Lab system context")
    return messages


def free_router_payload(system, history, model="auto"):
    """Build only a bounded OpenAI-compatible text request, no tools or URLs."""
    if not isinstance(model, str) or not model.strip() or len(model) > 160:
        raise ValueError("Explicit Lab model required")
    messages = dialogue_messages(system, history)
    raw = json.dumps({"model": model, "max_tokens": 1024, "stream": False,
                      "messages": [{"role":"system","content":system}, *messages]},
                     ensure_ascii=False).encode("utf-8")
    if len(raw) > 250000:
        raise ValueError("Lab input size limit")
    return raw


def free_router_reply(raw):
    """Validate a completed text-only response. Model output never dispatches."""
    if not isinstance(raw, bytes) or len(raw) > 1000000:
        raise ValueError("Invalid router response size")
    response = json.loads(raw)
    choices = response.get("choices") if isinstance(response, dict) else None
    if not isinstance(choices, list) or len(choices) != 1 or not isinstance(choices[0], dict):
        raise RuntimeError("Unexpected router response")
    choice = choices[0]
    message = choice.get("message")
    if (choice.get("finish_reason") != "stop" or not isinstance(message, dict)
            or message.get("role") != "assistant" or message.get("tool_calls")
            or message.get("function_call")):
        raise RuntimeError("Incomplete or non-text router response")
    text = message.get("content")
    if not isinstance(text, str) or not text.strip() or len(text) > 12000:
        raise RuntimeError("Invalid router text")
    return text.strip()


class LabModel:
    def __init__(self, key, model, max_calls=20, attempt_store=None):
        if not isinstance(key, str) or not key.strip() or any(c in key for c in "\r\n"):
            raise ValueError("Dedicated Lab API credential required")
        if not isinstance(model, str) or not model.strip() or len(model) > 160:
            raise ValueError("Explicit Lab model required")
        if type(max_calls) is not int or not 1 <= max_calls <= 100:
            raise ValueError("Invalid Lab attempt limit")
        self._key = key
        self._model = model
        self._limit = max_calls
        self._attempts = 0
        self._attempt_store = Path(attempt_store) if attempt_store is not None else None
        if self._attempt_store is not None:
            if not self._attempt_store.is_absolute() or not self._attempt_store.parent.is_dir() or self._attempt_store.is_symlink():
                raise ValueError("Invalid dedicated attempt store")
            with closing(sqlite3.connect(self._attempt_store, timeout=5)) as db, db:
                db.execute("CREATE TABLE IF NOT EXISTS attempts (id INTEGER PRIMARY KEY CHECK(id=1), count INTEGER NOT NULL CHECK(count>=0))")
                db.execute("INSERT OR IGNORE INTO attempts VALUES (1,0)")
        self._lock = threading.Lock()
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())

    def _reserve(self):
        with self._lock:
            if self._attempt_store is None:
                if self._attempts >= self._limit:
                    raise RuntimeError("Lab attempt limit reached")
                self._attempts += 1
            else:
                # Reserve before network access. A timeout still counts.
                # This persistent limit is not a monetary budget.
                with closing(sqlite3.connect(self._attempt_store, timeout=5)) as db, db:
                    db.execute("BEGIN IMMEDIATE")
                    changed = db.execute("UPDATE attempts SET count=count+1 WHERE id=1 AND count>=0 AND count<?",
                                         (self._limit,)).rowcount
                    if changed != 1:
                        raise RuntimeError("Lab attempt limit reached or invalid ledger")

    def __call__(self, system, history):
        messages = dialogue_messages(system, history)
        data = json.dumps({"model": self._model, "max_tokens": 1024, "system": system,
                           "messages": messages}, ensure_ascii=False).encode("utf-8")
        if len(data) > 250000:
            raise ValueError("Lab input size limit")
        self._reserve()
        req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=data,
                    headers={"x-api-key": self._key, "anthropic-version": "2023-06-01",
                             "Content-Type": "application/json"}, method="POST")
        with self._opener.open(req, timeout=45) as response:
            raw = response.read(1000001)
        if len(raw) > 1000000:
            raise RuntimeError("Provider response exceeds limit")
        reply = json.loads(raw)
        if not isinstance(reply, dict) or reply.get("type") != "message":
            raise RuntimeError("Invalid provider response")
        if reply.get("stop_reason") not in ("end_turn", "stop_sequence"):
            raise RuntimeError("Incomplete provider response")
        blocks = reply.get("content")
        if not isinstance(blocks, list) or any(not isinstance(b, dict) or b.get("type") != "text"
                                              or not isinstance(b.get("text"), str) for b in blocks):
            raise RuntimeError("Unexpected provider content")
        text = "\n".join(b["text"] for b in blocks).strip()
        if not text:
            raise RuntimeError("Empty provider response")
        return text


class FreeRouterBroker(LabModel):
    """Trusted-side adapter for the existing localhost FreeLLMAPI router.

    Never instantiate with a production key inside the restricted Lab process.
    The broker host must independently enforce caller identity, IPC ACLs and
    a verified free-only upstream routing policy before enabling live calls.
    No generic URL, request headers, tools, retry or model selection from callers.
    """
    def __init__(self, key, model, *, attempt_store, max_calls=20):
        if attempt_store is None:
            raise ValueError("Persistent broker attempt ledger required")
        super().__init__(key, model, max_calls=max_calls, attempt_store=attempt_store)

    def verify_named_chain(self):
        """Read-only startup check: verify the exact route is advertised.

        Catalog presence is not proof of free quotas, configured members,
        or failover restrictions. Never fall back to another route here.
        """
        req = urllib.request.Request(
            "http://127.0.0.1:3001/v1/models",
            headers={"Authorization": "Bearer " + self._key},
            method="GET",
        )
        with self._opener.open(req, timeout=10) as response:
            raw = response.read(2000001)
        if len(raw) > 2000000:
            raise RuntimeError("Router catalog too large")
        catalog = json.loads(raw)
        rows = catalog.get("data") if isinstance(catalog, dict) else None
        if not isinstance(rows, list) or not any(
            isinstance(row, dict) and row.get("id") == self._model for row in rows
        ):
            raise RuntimeError("Reviewed named chain unavailable")

    def __call__(self, system, history):
        data = free_router_payload(system, history, self._model)
        self._reserve()
        req = urllib.request.Request(
            "http://127.0.0.1:3001/v1/chat/completions",
            data=data,
            headers={"Authorization": "Bearer " + self._key,
                     "Content-Type": "application/json"},
            method="POST",
        )
        with self._opener.open(req, timeout=45) as response:
            raw = response.read(1000001)
        return free_router_reply(raw)

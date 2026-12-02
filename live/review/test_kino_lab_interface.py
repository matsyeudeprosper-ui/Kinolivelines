"""Synthetic provider and HTTP interface checks; no credentials or real requests."""
import http.client
import json
import pathlib
import sys
import threading
import tempfile
import unittest
from unittest.mock import MagicMock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "robots"))
from kino_lab_model import LabModel, NoRedirect, free_router_payload, free_router_reply, FreeRouterBroker
from kino_lab_server import create_server


class LabInterface(unittest.TestCase):
    def model(self, limit=2):
        m = LabModel("fixture-key", "fixture-model", max_calls=limit)
        r = m._opener = MagicMock()
        r.open.return_value.__enter__.return_value.read.return_value = json.dumps({
            "type": "message", "stop_reason": "end_turn",
            "content": [{"type": "text", "text": "Bonjour"}]}).encode()
        return m

    def test_explicit_provider_and_bounded_attempts(self):
        m = self.model(1)
        history = json.dumps([{"role": "user", "text": "你好"}], ensure_ascii=False)
        self.assertEqual(m("test", history), "Bonjour")
        req = m._opener.open.call_args.args[0]
        self.assertEqual(req.full_url, "https://api.anthropic.com/v1/messages")
        data = json.loads(req.data)
        self.assertEqual(data["messages"][0]["content"], "你好")
        self.assertEqual(data["max_tokens"], 1024)
        self.assertNotIn("tools", data)
        with self.assertRaises(RuntimeError):
            m("test", history)
        m._opener.open.assert_called_once()

    def test_failed_attempt_not_retried(self):
        m = self.model(1)
        m._opener.open.side_effect = OSError("fixture")
        history = '[{"role":"user","text":"test"}]'
        with self.assertRaises(OSError):
            m("test", history)
        with self.assertRaises(RuntimeError):
            m("test", history)
        m._opener.open.assert_called_once()

    def test_tool_content_and_incomplete_reply_rejected(self):
        m = self.model()
        r = m._opener.open.return_value.__enter__.return_value
        for stop, content in [("tool_use", [{"type":"tool_use"}]), ("max_tokens", [{"type":"text","text":"partial"}])]:
            r.read.return_value = json.dumps({"type":"message","stop_reason":stop,"content":content}).encode()
            with self.assertRaises(RuntimeError):
                m("test", '[{"role":"user","text":"test"}]')

    def test_free_router_text_only_payload(self):
        payload = json.loads(free_router_payload("Kino", json.dumps([{"role":"user","text":"مرحبا"}], ensure_ascii=False)))
        self.assertEqual(payload["model"], "auto")
        self.assertEqual(payload["messages"], [{"role":"system","content":"Kino"},{"role":"user","content":"مرحبا"}])
        self.assertEqual(payload["max_tokens"], 1024)
        self.assertFalse(payload["stream"])
        self.assertNotIn("tools", payload)
        with self.assertRaises(ValueError):
            free_router_payload("Kino", '[{"role":"tool","text":"invalid"}]')

    def test_free_router_rejects_nontext_and_incomplete_replies(self):
        msg = {"role":"assistant","content":"こんにちは"}
        def response(message, reason="stop"):
            return json.dumps({"choices":[{"finish_reason":reason,"message":message}]}, ensure_ascii=False).encode()
        self.assertEqual(free_router_reply(response(msg)), "こんにちは")
        for raw in (response(msg,"length"), response(dict(msg,tool_calls=[{}])), response(dict(msg,role="user")), b'{}'):
            with self.assertRaises(RuntimeError):
                free_router_reply(raw)

    def test_broker_fixed_router_and_persistent_cap(self):
        with tempfile.TemporaryDirectory() as temp:
            ledger = pathlib.Path(temp) / "broker.sqlite"
            broker = FreeRouterBroker("fixture-key", "fixture-free-model", attempt_store=ledger, max_calls=1)
            broker._opener = MagicMock()
            reply = {"choices":[{"finish_reason":"stop","message":{"role":"assistant","content":"Bonjour"}}]}
            broker._opener.open.return_value.__enter__.return_value.read.return_value = json.dumps(reply).encode()
            history = '[{"role":"user","text":"fixture"}]'
            self.assertEqual(broker("Kino",history),"Bonjour")
            request = broker._opener.open.call_args.args[0]
            self.assertEqual(request.full_url,"http://127.0.0.1:3001/v1/chat/completions")
            self.assertEqual(json.loads(request.data)["model"],"fixture-free-model")
            restarted = FreeRouterBroker("fixture-key","fixture-free-model",attempt_store=ledger,max_calls=1)
            restarted._opener = MagicMock()
            with self.assertRaises(RuntimeError):
                restarted("Kino",history)
            restarted._opener.open.assert_not_called()
        with self.assertRaises(ValueError):
            FreeRouterBroker("fixture-key","auto",attempt_store=None)

    def test_redirect_is_blocked(self):
        with self.assertRaises(RuntimeError):
            NoRedirect().redirect_request(None,None,302,"",{},"https://example.test/")

    def test_fixed_assets_and_private_api(self):
        m = self.model()
        s = create_server("x"*40,m,port=0)
        t = threading.Thread(target=s.serve_forever,daemon=True)
        t.start()
        self.addCleanup(t.join,5)
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)

        def req(path):
            c = http.client.HTTPConnection(*s.server_address, timeout=5)
            try:
                c.request("GET",path)
                r = c.getresponse()
                return r.status, dict(r.getheaders()), r.read()
            finally:
                c.close()

        status,headers,body = req("/kinochat?v=1")
        self.assertEqual(status,200)
        self.assertIn(b"Kino Lab",body)
        self.assertIn("frame-ancestors 'none'",headers["Content-Security-Policy"])
        self.assertEqual(headers["Cache-Control"],"no-store")
        self.assertNotIn(b"fixture-key",body)
        self.assertEqual(req("/lab.js")[0],200)
        self.assertEqual(req("/lab.css")[0],200)
        status,headers,body = req("/kinolab.webmanifest")
        self.assertEqual(status,200)
        self.assertEqual(json.loads(body)["name"],"Kino Lab")
        status,headers,body = req("/kinolab.png")
        self.assertEqual(status,200)
        self.assertEqual(body[:8],b"\x89PNG\r\n\x1a\n")
        self.assertEqual(req("/../kino_lab_model.py")[0],401)
        self.assertEqual(req("/health")[0],401)
        m._opener.open.assert_not_called()


if __name__ == "__main__":
    unittest.main()

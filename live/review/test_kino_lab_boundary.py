"""Offline Lab entry point tests. Synthetic model, local HTTP only."""
import http.client
import json
import pathlib
import sys
import threading
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "robots"))
import kino_lab_dialogue as dialogue
import kino_lab_server as server


class LabBoundary(unittest.TestCase):
    def setUp(self):
        self.model = Mock(return_value="Test response")
        self.token = "fixture-token-" + "x" * 32

    def test_existing_voice_and_multilingual_input(self):
        lab = dialogue.LabDialogue(self.model)
        with patch.object(dialogue.kino_one, "voice", return_value="Existing Kino voice") as voice:
            result = lab.turn("こんにちは")
        voice.assert_called_once()
        system, history = self.model.call_args.args
        self.assertIn("Existing Kino voice", system)
        self.assertIn("no ability", system)
        self.assertEqual(json.loads(history), [{"role": "user", "text": "こんにちは"}])
        self.assertEqual(result["external_actions"], 0)

    def test_action_syntax_is_inert_and_history_is_private(self):
        self.model.return_value = "#mission synthetic action"
        a = dialogue.LabDialogue(self.model)
        b = dialogue.LabDialogue(self.model)
        self.assertEqual(a.turn("first")["external_actions"], 0)
        a.turn("second")
        self.assertEqual(len(json.loads(self.model.call_args.args[1])), 3)
        b.turn("other")
        self.assertEqual(len(json.loads(self.model.call_args.args[1])), 1)

    def test_failed_turn_not_saved(self):
        lab = dialogue.LabDialogue(self.model)
        self.model.side_effect = RuntimeError("fixture")
        with self.assertRaises(RuntimeError):
            lab.turn("first")
        self.model.side_effect = None
        lab.turn("second")
        self.assertEqual(json.loads(self.model.call_args.args[1]), [{"role": "user", "text": "second"}])

    def test_invalid_input_never_calls_model(self):
        lab = dialogue.LabDialogue(self.model)
        for value in (None, {}, "", "x" * 4001):
            with self.assertRaises(ValueError):
                lab.turn(value)
        self.model.assert_not_called()

    def test_loopback_auth_and_narrow_routes(self):
        s = server.create_server(self.token, self.model, port=0)
        self.assertEqual(s.server_address[0], "127.0.0.1")
        t = threading.Thread(target=s.serve_forever, daemon=True)
        t.start()
        self.addCleanup(t.join, 5)
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)

        def req(method, path, body=None, token=None):
            h = {"Content-Type": "application/json"}
            if token is not None:
                h["Authorization"] = "Bearer " + token
            c = http.client.HTTPConnection(*s.server_address, timeout=5)
            try:
                c.request(method, path, body=body, headers=h)
                r = c.getresponse()
                return r.status, json.loads(r.read())
            finally:
                c.close()

        self.assertEqual(req("GET", "/health")[0], 401)
        self.assertEqual(req("POST", "/api/chat", '{"message":"hi"}', "wrong")[0], 401)
        self.assertEqual(req("POST", "/api/chat", '{"message":"hi","tool":"pay"}', self.token)[0], 400)
        self.assertEqual(req("POST", "/api/pay", "{}", self.token)[0], 404)
        self.model.assert_not_called()
        self.assertFalse(req("GET", "/health", token=self.token)[1]["production_actions"])
        status, result = req("POST", "/api/chat", '{"message":"hi"}', self.token)
        self.assertEqual(status, 200)
        self.assertEqual(result["external_actions"], 0)

    def test_weak_token_rejected(self):
        with self.assertRaises(ValueError):
            server.create_server("short", self.model, port=0)


if __name__ == "__main__":
    unittest.main()

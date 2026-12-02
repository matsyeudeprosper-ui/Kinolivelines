"""Offline social intelligence regressions with synthetic conversations."""
import pathlib
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import patch, Mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "robots"))
import kino_social as social
import kino_intent as intent
import kino_trust as trust
import kino_read as read


class SocialIntelligence(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = pathlib.Path(self.tmp.name)
        for mod, name, value in ((intent, "STORE", str(root / "intent.json")),
                                 (intent, "LOG", str(root / "intent.log")),
                                 (trust, "STORE", str(root / "trust.json"))):
            p = patch.object(mod, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.now = time.time()

    def test_attention_uses_meaning_not_shared_words(self):
        recall = types.SimpleNamespace(scores=lambda *a, **k: {0: 0.1, 1: 0.9})
        with patch.dict(sys.modules, {"kino_recall": recall}):
            self.assertEqual(social.memfocus("train schedule\n電車の時刻", "train schedule",
                                            keep=1, gist=0), "電車の時刻")

    def test_missing_semantic_evidence_does_not_trigger_word_rank(self):
        recall = types.SimpleNamespace(scores=lambda *a, **k: None)
        with patch.dict(sys.modules, {"kino_recall": recall}):
            self.assertEqual(social.memfocus("first evidence\ntrain schedule",
                                            "train schedule", keep=1, gist=0), "first evidence")

    def test_driver_requires_current_message_provenance(self):
        j = {"driver": {"interpretation": "May need clarity", "evidence": "困っています", "basis": "inferred"}}
        self.assertEqual(read._driver_evidence(j, "今困っています")["status"], "tentative")
        self.assertIsNone(read._driver_evidence(j, "別の話"))
        j["driver"]["basis"] = "verified"
        self.assertIsNone(read._driver_evidence(j, "今困っています"))

    def test_unclear_driver_abstains(self):
        self.assertIsNone(read._driver_evidence({"driver": {"basis": "unclear"}}, "hello"))
        self.assertIsNone(read._driver_evidence({}, "hello"))

    def test_short_intentions_and_distinct_contexts_survive(self):
        w = Mock()
        w.ask_json.return_value = {"intents": [
            {"kind": "ask", "text": "明日？", "why": "fixture", "after_h": 1},
            {"kind": "invite", "text": "明日？", "why": "different kind", "after_h": 2}]}
        first = intent.harvest(w, "a", "fixture", now=self.now)
        self.assertEqual(len(first), 2)
        self.assertNotEqual(first[0]["id"], first[1]["id"])
        self.assertEqual(intent.harvest(w, "a", "fixture", now=self.now + 1), [])

    def test_nonfinite_or_expired_delay_is_rejected(self):
        w = Mock()
        w.ask_json.return_value = {"intents": [
            {"kind": "ask", "text": "Question", "after_h": float("nan")},
            {"kind": "invite", "text": "Invitation", "after_h": 96}]}
        self.assertEqual(intent.harvest(w, "a", "fixture", now=self.now), [])

    def test_reply_and_silence_do_not_train_approval(self):
        x = {"id": "i1", "kind": "offer", "text": "Private fixture",
             "t": self.now, "voiced_t": self.now, "state": "voiced"}
        intent._save({"a": {"items": [dict(x)], "learn": {}},
                      "b": {"items": [dict(x)], "learn": {}}})
        learn = Mock()
        with patch.dict(sys.modules, {"kino_implicit": types.SimpleNamespace(learn=learn)}):
            intent.on_member("a", "いいえ", t=self.now + 1)
            intent.settle("a", now=self.now + 10801)
            intent.settle("b", now=self.now + 10801)
        learn.assert_not_called()
        d = intent._load()
        self.assertEqual(d["a"]["items"][0]["reply_observed_t"], self.now + 1)
        self.assertNotIn("reply_observed_t", d["b"]["items"][0])
        self.assertEqual(d["a"]["items"][0]["outcome"], "unassessed")
        self.assertEqual(d["b"]["items"][0]["outcome"], "unassessed")
        self.assertEqual(intent.weight("a", "offer"), 0.75)

    def test_ambiguous_trust_reaction_not_assigned(self):
        trust.did("a", "one")
        trust.did("a", "two")
        self.assertEqual(trust.react("a", "approved"), [])
        self.assertEqual(trust.reading("a", "one"), (0.5, 0.0, 0))
        self.assertEqual(trust.undone("a", ["one", "two"]), [])

    def test_single_trust_reaction_remains_advisory(self):
        trust.did("a", "one")
        self.assertEqual(trust.react("a", "approved"), ["one"])
        self.assertIn("not consent", trust.block("a"))
        self.assertEqual(trust.block("b"), "")

    def test_future_or_invalid_reaction_time_rejected(self):
        trust.did("a", "one")
        for t in (self.now + 3600, float("nan"), "invalid"):
            self.assertEqual(trust.react("a", "approved", said_at=t), [])


if __name__ == "__main__":
    unittest.main()

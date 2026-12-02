"""Synthetic cognitive tests; no private data, external requests or model calls."""
import pathlib
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "robots"))
import kino_meditate as med
import kino_dream as dream
import kino_wisdom as wisdom
import kino_selfmodel as selfmodel


class HigherCognition(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = pathlib.Path(self.tmp.name)
        for mod in (med, dream, wisdom, selfmodel):
            p = patch.object(mod, "STORE", str(root / (mod.__name__ + ".json")))
            p.start()
            self.addCleanup(p.stop)
            if hasattr(mod, "LOG"):
                p = patch.object(mod, "LOG", str(root / (mod.__name__ + ".log")))
                p.start()
                self.addCleanup(p.stop)
        self.now = time.time()
        self.inner = Mock()
        self.three = Mock()
        p = patch.dict(sys.modules, {"kino_inner": self.inner,
                       "kino_witness": types.SimpleNamespace(stakes_text=lambda: ""),
                       "kino_three": self.three})
        p.start()
        self.addCleanup(p.stop)

    def test_failed_reflection_remains_pending(self):
        med.impress("fixture", "A meaningful observation", now=self.now)
        reviewer = Mock()
        reviewer.ask_json.side_effect = RuntimeError("unavailable")
        self.assertIsNone(med.step(reviewer, now=self.now+10))
        self.assertFalse(med._load()["inbox"][0]["done"])

    def test_reflection_commits_candidate_not_verified_insight(self):
        med.impress("fixture", "A meaningful observation", now=self.now)
        reviewer = Mock()
        reviewer.ask_json.return_value = {"did": "Thought about it",
                    "insight": "This is a candidate lesson, not proven knowledge.", "depth": 0}
        r = med.step(reviewer, now=self.now+10)
        self.assertTrue(med._load()["inbox"][0]["done"])
        self.assertEqual(r["insight_status"], "unverified")
        self.three.insight.assert_not_called()

    def test_multilingual_impressions_are_scoped(self):
        a = med.impress("fixture", "明日", person="a", now=self.now)
        b = med.impress("fixture", "明日", person="b", now=self.now)
        self.assertIsNotNone(a)
        self.assertNotEqual(a, b)
        self.assertIsNone(med.impress("fixture", "明日", person="a", now=self.now+1))

    def test_automatic_dream_does_not_read_private_episodes(self):
        reviewer = Mock()
        with patch.object(dream, "_day_moments", side_effect=AssertionError("private read")):
            self.assertIsNone(dream.night(reviewer, now=self.now))
        reviewer.ask_json.assert_not_called()

    def test_reviewed_simulation_never_becomes_lived_memory(self):
        reviewer = Mock()
        reviewer.ask_json.return_value = {"dream": "Hypothetical scenario", "woke_with": "Candidate idea",
                                          "let_go": ["private-id"]}
        result = dream.night(reviewer, now=self.now, reviewed_fragments=["fixture one", "fixture two"])
        self.assertEqual(result["status"], "hypothetical")
        self.assertEqual(result["let_go"], [])
        self.assertIsNone(dream.woke_now(self.now+1))
        self.inner.add_thought.assert_not_called()

    def test_private_wisdom_collection_paused(self):
        reviewer = Mock()
        self.assertIsNone(wisdom.offer(reviewer, "a", "Private fixture"))
        reviewer.ask_json.assert_not_called()
        self.assertEqual(wisdom.block("fixture"), "")

    def test_invalid_growth_direction_is_not_inferred(self):
        reviewer = Mock()
        reviewer.ask_json.return_value = {"change": "fixture", "metric": "own_msgs", "want": "unknown"}
        with patch.object(selfmodel, "_measure", return_value={"_replies": 20, "own_msgs": 1}):
            self.assertIsNone(selfmodel.growth_night(reviewer, "a", "fixture"))
        self.assertNotIn("project", selfmodel._load().get("a", {}))

    def test_observed_metric_change_not_promoted_to_identity(self):
        selfmodel._mut(lambda d: selfmodel._P(d, "a").update(project={
            "t": self.now-8*86400, "change": "fixture", "metric": "own_msgs", "want": "up",
            "base": 1, "series": [["fixture-day", 10, 20]]}))
        with patch.object(selfmodel, "_measure", return_value={}):
            selfmodel.growth_night(Mock(), "a", "fixture")
        p = selfmodel._load()["a"]
        self.assertEqual(p["past"][-1]["verdict"], "observed_target_change")
        self.assertEqual(p.get("kept", []), [])


if __name__ == "__main__":
    unittest.main()

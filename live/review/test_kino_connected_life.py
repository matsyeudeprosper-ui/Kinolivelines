"""Offline connected-life regressions; no device access or live personal data."""
import pathlib
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import patch, Mock
from datetime import datetime, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "robots"))
import kino_places as places
import kino_human3 as human
import kino_life as life
import kino_expect as expect


class ConnectedLife(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = pathlib.Path(self.tmp.name)
        for mod, key, value in ((human, "STORE", str(root / "human.json")),
                                (life, "F", str(root / "life.json")),
                                (expect, "STORE", str(root / "expect.json")),
                                (expect, "LOG", str(root / "expect.log"))):
            p = patch.object(mod, key, value)
            p.start()
            self.addCleanup(p.stop)
        self.now = time.time()

    def test_timezone_context_respects_seasons(self):
        for month, offset in ((1, 3600), (7, 7200)):
            t = datetime(2026, month, 1, 12, tzinfo=timezone.utc).timestamp()
            self.assertEqual(places.local_context("Europe/Paris", t)["offset_seconds"], offset)
        self.assertIsNone(places.local_context("Invalid/Zone", self.now))
        self.assertIsNone(places.local_context(None, self.now))

    def test_fractional_timezone_offset(self):
        self.assertEqual(places.local_context("Asia/Kathmandu", self.now)["offset_seconds"], 20700)

    def test_event_timing_remains_unknown_without_timestamp(self):
        human.from_read("a", {"upcoming": "会議", "upcoming_when": "明日"},
                        {"t": self.now, "text": "明日会議"})
        x = human._load()["a"]["upcoming"][0]
        self.assertIsNone(x["due"])
        self.assertIn("unconfirmed timing", human.followup_line("a", []))
        self.assertEqual(human.followup_line("b", []), "")

    def test_explicit_offset_timestamp_and_naive_time(self):
        self.assertEqual(human._due("2026-07-01T14:00:00+02:00", self.now),
                         datetime(2026, 7, 1, 12, tzinfo=timezone.utc).timestamp())
        self.assertIsNone(human._due("2026-07-01T14:00:00", self.now))
        self.assertIsNone(human._due("tomorrow", self.now))

    def test_event_context_is_read_only(self):
        human.from_read("a", {"upcoming": "fixture appointment", "upcoming_at":
                        datetime.fromtimestamp(self.now - 60, timezone.utc).isoformat()},
                        {"t": self.now, "text": "fixture"})
        before = human._load()
        self.assertIn("not proof", human.followup_line("a", ["fixture appointment"]))
        self.assertEqual(human._load(), before)

    def test_journal_preserves_locale_and_person_scope(self):
        self.assertTrue(life.add_entry("Value 1.25", "fixture", "a"))
        self.assertTrue(life.add_entry("Value 1.25", "fixture", "b"))
        self.assertEqual(life.journal("a")[0]["text"], "Value 1.25")
        self.assertEqual(len(life.journal("b")), 1)
        self.assertEqual(life.journal(), [])

    def test_personal_reply_is_not_assumed_answer(self):
        life.human_asked("a", "h0", "chat")
        self.assertFalse(life.human_answer_maybe("a", "other", "unrelated"))
        self.assertFalse(life.human_answer_maybe("a", "chat", "はい"))
        self.assertFalse(life.human_answer_maybe("a", "chat", "はい"))
        h = life._load()["human"]["a"]
        self.assertEqual(len(h["reply_candidates"]), 1)
        self.assertEqual(h["reply_candidates"][0]["status"], "unassessed")
        self.assertEqual(life.journal("a"), [])

    def test_private_expectations_do_not_enter_shared_calibration(self):
        recall = Mock()
        world = Mock()
        inner = types.SimpleNamespace(feel=lambda *a, **k: None)
        with patch.dict(sys.modules, {"kino_recall": recall, "kino_world": world,
                                      "kino_inner": inner}):
            a = expect.expect("fixture", "明日", kind="person", person="a", now=self.now)
            b = expect.expect("fixture", "明日", kind="person", person="b", now=self.now)
            self.assertNotEqual(a, b)
            it = expect.for_person("a")
            self.assertIsNone(expect._outcome(it, "unknown", "unknown", now=self.now + 30))
            self.assertIsNotNone(expect._outcome(it, "as_expected", "fixture", now=self.now + 30))
            self.assertIsNone(expect._outcome(it, "as_expected", "fixture", now=self.now + 31))
            recall.backend.assert_not_called()
            world.learn.assert_not_called()
        self.assertEqual(expect.material(now=self.now + 31), "")
        self.assertIsNotNone(expect.for_person("b"))

    def test_private_impressions_not_used_for_public_prediction(self):
        with patch.dict(sys.modules, {"kino_recall": types.SimpleNamespace(backend=lambda: None),
                                      "kino_world": types.SimpleNamespace()}):
            expect.expect("fixture", "world prediction", due_h=1, now=self.now)
        reviewer = Mock()
        reviewer.ask_json.return_value = {"results": []}
        med = types.SimpleNamespace(_load=lambda: {"inbox": [
            {"t": self.now + 10, "kind": "fixture", "what": "PRIVATE", "person": "a"},
            {"t": self.now + 10, "kind": "fixture", "what": "PUBLIC"}]})
        with patch.dict(sys.modules, {"kino_meditate": med,
                                      "robot_reality": types.SimpleNamespace(world_now=lambda _: "fixture")}):
            expect.resolve(reviewer, now=self.now + 7201)
        msg = reviewer.ask_json.call_args.args[1]
        self.assertIn("PUBLIC", msg)
        self.assertNotIn("PRIVATE", msg)


if __name__ == "__main__":
    unittest.main()

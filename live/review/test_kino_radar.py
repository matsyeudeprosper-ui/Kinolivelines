"""Offline radar regressions; no source scanning, outreach, payments or real user records."""
import pathlib
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "robots"))
import kino_plan as kp


class Radar(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = pathlib.Path(self.tmp.name) / "plan.json"
        p = patch.object(kp, "STORE", str(self.store))
        p.start()
        self.addCleanup(p.stop)
        self.now = 1800000000

    def record(self, **kw):
        r = {"source": "synthetic-source", "external_id": "listing-1",
             "division": "funded_work", "url": "https://example.test/jobs/1",
             "summary": "مهمة برمجية", "language": "ar", "visibility": "public",
             "observed_t": self.now - 10, "expires_t": self.now + 100}
        r.update(kw)
        return r

    def test_candidate_does_not_create_lead_or_goal(self):
        r = kp.observe_opportunity(self.record(qualification="verified",
                                               execute=True, private_record="fixture"), self.now)
        self.assertEqual(r["qualification"], "unreviewed")
        self.assertNotIn("execute", r)
        self.assertNotIn("private_record", r)
        self.assertEqual(kp._load()["leads"], [])
        self.assertEqual(kp._load()["goals"], [])
        self.assertEqual(kp.due_follow_ups(), [])
        self.assertEqual(kp.opportunity_candidates(self.now), [r])

    def test_repeated_source_identity_deduplicates_without_words(self):
        original = kp.observe_opportunity(self.record(), self.now)
        self.assertEqual(kp.observe_opportunity(self.record(summary="別の文"), self.now), original)
        updated = kp.observe_opportunity(self.record(observed_t=self.now,
                                                    summary="新しい情報"), self.now)
        self.assertEqual(kp.opportunity_candidates(self.now), [updated])
        self.assertEqual(updated["summary"], "新しい情報")
        kp.observe_opportunity(self.record(source="second-source"), self.now)
        self.assertEqual(len(kp.opportunity_candidates(self.now)), 2)

    def test_expired_observations_do_not_reappear(self):
        kp.observe_opportunity(self.record(), self.now)
        self.assertEqual(kp.opportunity_candidates(self.now + 101), [])
        self.assertIsNone(kp.observe_opportunity(self.record(), self.now + 101))
        self.assertIsNone(kp.observe_opportunity(
            self.record(observed_t=self.now + 1, expires_t=self.now + 2), self.now + 3))
        self.assertEqual(kp.opportunity_candidates(self.now + 3), [])

    def test_private_or_invalid_inputs_rejected(self):
        for changes in ({"visibility": "private"}, {"url": "file:///data"},
                        {"url": "https://name:secret@example.test/"},
                        {"division": "private_customer"}, {"observed_t": self.now + 1},
                        {"expires_t": float("nan")}):
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    kp.observe_opportunity(self.record(**changes), self.now)
        self.assertFalse(self.store.exists())

    def test_capacity_does_not_evict_live_candidates(self):
        with patch.object(kp, "RADAR_MAX", 1):
            kp.observe_opportunity(self.record(), self.now)
            with self.assertRaises(ValueError):
                kp.observe_opportunity(self.record(external_id="second"), self.now)
            self.assertEqual(len(kp.opportunity_candidates(self.now)), 1)
            kp.observe_opportunity(self.record(external_id="second",
                       observed_t=self.now + 101, expires_t=self.now + 200), self.now + 101)
            self.assertEqual(kp.opportunity_candidates(self.now + 101)[0]["external_id"], "second")

    def test_corrupted_plan_is_not_overwritten(self):
        self.store.write_text("{", encoding="utf-8")
        with self.assertRaises(ValueError):
            kp.observe_opportunity(self.record(), self.now)
        self.assertEqual(self.store.read_text(encoding="utf-8"), "{")


if __name__ == "__main__":
    unittest.main()

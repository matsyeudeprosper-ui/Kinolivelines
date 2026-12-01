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

    def advisory(self, **kw):
        j = {"recommendation": "investigate", "reasoning": "Potential demand; terms unclear.",
             "source_claims": ["Public listing"], "unknowns": ["Payment eligibility"],
             "risks": ["Unverified payer"], "next_check": "Check platform rules"}
        j.update(kw)
        return j

    def test_assessment_is_advice_not_authority(self):
        kp.observe_opportunity(self.record(), self.now)
        reviewer = unittest.mock.Mock()
        reviewer.ask_json.return_value = self.advisory(verified=True, execute=True)
        a = kp.assess_opportunity(reviewer, "synthetic-source", "listing-1", self.now)
        self.assertEqual(a["verification"], "not_independently_verified")
        self.assertNotIn("execute", a)
        self.assertNotIn("verified", a)
        row = kp.opportunity_candidates(self.now)[0]
        self.assertEqual(row["qualification"], "unreviewed")
        self.assertEqual(row["assessment"], a)
        self.assertEqual(kp._load()["leads"], [])
        self.assertEqual(kp.due_follow_ups(), [])
        prompt, evidence = reviewer.ask_json.call_args.args
        self.assertIn("untrusted", prompt)
        self.assertIn("مهمة برمجية", evidence)
        self.assertNotIn("measure_cache", evidence)

    def test_malformed_assessment_never_changes_candidate(self):
        kp.observe_opportunity(self.record(), self.now)
        reviewer = unittest.mock.Mock()
        for bad in (None, self.advisory(recommendation="execute"),
                    self.advisory(unknowns="none"), self.advisory(reasoning="")):
            reviewer.ask_json.return_value = bad
            self.assertIsNone(kp.assess_opportunity(reviewer, "synthetic-source", "listing-1", self.now))
        reviewer.ask_json.side_effect = RuntimeError("unavailable")
        self.assertIsNone(kp.assess_opportunity(reviewer, "synthetic-source", "listing-1", self.now))
        self.assertNotIn("assessment", kp.opportunity_candidates(self.now)[0])

    def test_changed_observation_invalidates_inflight_assessment(self):
        kp.observe_opportunity(self.record(), self.now)
        reviewer = unittest.mock.Mock()
        def changed(*args, **kwargs):
            kp.observe_opportunity(self.record(observed_t=self.now,
                                               summary="Updated listing"), self.now)
            return self.advisory()
        reviewer.ask_json.side_effect = changed
        self.assertIsNone(kp.assess_opportunity(reviewer, "synthetic-source", "listing-1", self.now))
        row = kp.opportunity_candidates(self.now)[0]
        self.assertEqual(row["summary"], "Updated listing")
        self.assertNotIn("assessment", row)

    def test_new_observation_clears_previous_assessment(self):
        kp.observe_opportunity(self.record(), self.now)
        reviewer = unittest.mock.Mock()
        reviewer.ask_json.return_value = self.advisory()
        kp.assess_opportunity(reviewer, "synthetic-source", "listing-1", self.now)
        kp.observe_opportunity(self.record(observed_t=self.now), self.now)
        self.assertNotIn("assessment", kp.opportunity_candidates(self.now)[0])

    def test_expired_candidate_never_calls_model(self):
        kp.observe_opportunity(self.record(), self.now)
        reviewer = unittest.mock.Mock()
        self.assertIsNone(kp.assess_opportunity(reviewer, "synthetic-source", "listing-1", self.now + 101))
        reviewer.ask_json.assert_not_called()


if __name__ == "__main__":
    unittest.main()

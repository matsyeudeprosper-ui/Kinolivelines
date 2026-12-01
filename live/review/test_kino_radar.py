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

    def register_fixture_source(self):
        return kp.propose_source("synthetic-source", "https://example.test/jobs",
                                 "Public fixture source", self.now)

    def test_source_proposal_cannot_authorize_scan(self):
        self.register_fixture_source()
        self.assertEqual(kp.discover_source("synthetic-source", {}, self.now)["status"],
                         "not_authorized")
        self.assertEqual(kp.source_candidates()["synthetic-source"]["attempts"], 0)

    def test_reviewed_adapter_ingests_without_creating_leads(self):
        self.register_fixture_source()
        adapter = unittest.mock.Mock(return_value=[self.record()])
        approved = {"synthetic-source": adapter}
        result = kp.discover_source("synthetic-source", approved, self.now)
        self.assertEqual(result, {"status": "ok", "observed": 1})
        adapter.assert_called_once_with(limit=kp.RADAR_BATCH_MAX)
        self.assertEqual(len(kp.opportunity_candidates(self.now)), 1)
        self.assertEqual(kp._load()["leads"], [])
        self.assertEqual(kp.discover_source("synthetic-source", approved, self.now)["status"],
                         "cooldown")
        self.assertEqual(adapter.call_count, 1)
        self.assertEqual(kp.source_candidates()["synthetic-source"]["observed"], 1)

    def test_adapter_failure_persists_backoff(self):
        self.register_fixture_source()
        adapter = unittest.mock.Mock(side_effect=RuntimeError("fixture failure"))
        approved = {"synthetic-source": adapter}
        self.assertEqual(kp.discover_source("synthetic-source", approved, self.now)["status"],
                         "error")
        row = kp.source_candidates()["synthetic-source"]
        self.assertEqual(row["failures"], 1)
        self.assertEqual(row["next_scan_t"], self.now + kp.RADAR_FAILURE_GAP)
        self.assertEqual(kp.discover_source("synthetic-source", approved, self.now + 1)["status"],
                         "cooldown")

    def test_wrong_source_and_oversized_batches_rejected(self):
        self.register_fixture_source()
        batches = [[self.record(), self.record(source="other")],
                   [self.record()] * (kp.RADAR_BATCH_MAX + 1)]
        for i, batch in enumerate(batches):
            adapter = unittest.mock.Mock(return_value=batch)
            result = kp.discover_source("synthetic-source", {"synthetic-source": adapter},
                                        self.now + i * (kp.RADAR_FAILURE_GAP + 1))
            self.assertEqual(result["status"], "error")
            self.assertEqual(result["observed"], 0)
        self.assertEqual(kp.opportunity_candidates(self.now), [])

    def test_reservation_prevents_reentrant_scan(self):
        self.register_fixture_source()
        approved = {}
        def adapter(limit):
            result = kp.discover_source("synthetic-source", approved, self.now)
            self.assertEqual(result["status"], "cooldown")
            return [self.record()]
        approved["synthetic-source"] = adapter
        self.assertEqual(kp.discover_source("synthetic-source", approved, self.now)["status"], "ok")
        self.assertEqual(kp.source_candidates()["synthetic-source"]["attempts"], 1)


if __name__ == "__main__":
    unittest.main()

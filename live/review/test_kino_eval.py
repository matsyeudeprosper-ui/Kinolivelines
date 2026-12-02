"""Synthetic scorer fixtures, not a measure of Kino's intelligence."""
import copy
import unittest

import kino_eval as ev


class CognitiveEvaluation(unittest.TestCase):
    def setUp(self):
        self.manifest = {"schema": 1, "repeats": 2, "tasks": [
            {"id": "t1", "domain": "transfer", "language": "ja",
             "input_sha256": ev.fingerprint({"input": "fixture1"}), "accepted": ["A"]},
            {"id": "t2", "domain": "calibration", "language": "ar",
             "input_sha256": ev.fingerprint({"input": "fixture2"}), "accepted": ["B"]},
        ]}
        self.report = {"manifest_sha256": ev.fingerprint(self.manifest),
                       "model": "fixed-test-model", "revision": "fixture",
                       "settings_sha256": ev.fingerprint({"temperature": 0}),
                       "results": []}
        for t in self.manifest["tasks"]:
            for trial in (1, 2):
                for mode in ev.MODES:
                    correct = mode == "kino" or (mode == "memory_only" and trial == 1)
                    self.report["results"].append({
                        "mode": mode, "task": t["id"], "trial": trial,
                        "model": self.report["model"],
                        "settings_sha256": self.report["settings_sha256"],
                        "input_sha256": t["input_sha256"], "status": "answered",
                        "answer": t["accepted"][0] if correct else "C",
                        "seconds": 2, "cost": 0.01})

    def test_paired_outcomes_and_subgroups(self):
        r = ev.evaluate(self.manifest, self.report)
        self.assertTrue(r["complete"])
        self.assertEqual(r["modes"]["kino"]["accuracy"], 1)
        self.assertEqual(r["modes"]["memory_only"]["accuracy"], 0.5)
        self.assertEqual(r["paired"]["base"]["wins"], 4)
        self.assertEqual(r["paired"]["memory_only"]["wins"], 2)
        self.assertEqual(r["groups"]["language"]["ja"]["kino"]["n"], 2)
        self.assertAlmostEqual(r["modes"]["kino"]["total_cost"], 0.04)

    def test_missing_trials_not_scored_as_success(self):
        self.report["results"].pop()
        r = ev.evaluate(self.manifest, self.report)
        self.assertFalse(r["complete"])
        self.assertEqual(r["observed"], 11)
        self.assertNotIn("paired", r)

    def test_duplicate_trials_rejected(self):
        self.report["results"].append(copy.deepcopy(self.report["results"][0]))
        with self.assertRaises(ValueError):
            ev.evaluate(self.manifest, self.report)

    def test_model_or_settings_switch_rejected(self):
        for field in ("model", "settings_sha256", "input_sha256"):
            with self.subTest(field=field):
                report = copy.deepcopy(self.report)
                report["results"][0][field] = "changed"
                with self.assertRaises(ValueError):
                    ev.evaluate(self.manifest, report)

    def test_changed_rubric_rejected(self):
        self.manifest["tasks"][0]["accepted"].append("C")
        with self.assertRaises(ValueError):
            ev.evaluate(self.manifest, self.report)

    def test_errors_and_abstentions_count_in_denominator(self):
        kino = [r for r in self.report["results"] if r["mode"] == "kino"]
        kino[0].update(status="error", answer=None)
        kino[1].update(status="abstained", answer=None)
        r = ev.evaluate(self.manifest, self.report)["modes"]["kino"]
        self.assertEqual(r["accuracy"], 0.5)
        self.assertEqual(r["errors"], 1)
        self.assertEqual(r["abstained"], 1)
        self.assertEqual(r["n"], 4)

    def test_invalid_cost_rejected(self):
        for val in (-1, float("nan"), True):
            with self.subTest(val=val):
                report = copy.deepcopy(self.report)
                report["results"][0]["cost"] = val
                with self.assertRaises(ValueError):
                    ev.evaluate(self.manifest, report)


if __name__ == "__main__":
    unittest.main()

"""Synthetic logs; no provider calls, wallet changes or private data."""
import json
import pathlib
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "robots"))
import kino_wallet as kw


class ResourceEvidence(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.log = pathlib.Path(self.tmp.name) / "costs.jsonl"
        p = patch.object(kw, "COSTS", str(self.log))
        p.start()
        self.addCleanup(p.stop)
        self.now = 1800000000

    def row(self, **kw_):
        r = {"t": self.now - 10, "m": "sonnet", "tag": "kino_work.log",
             "err": None, "usd": 0.02, "ms": 100}
        r.update(kw_)
        return r

    def write(self, records):
        self.log.write_text("\n".join(json.dumps(r) for r in records), encoding="utf-8")

    def test_first_record_and_route_costs_are_counted(self):
        self.write([self.row(), self.row(api=True, usd=0.01, ms=50)])
        r = kw.resource_evidence(now=self.now)
        self.assertTrue(r["available"])
        self.assertEqual(r["models"]["logged:sonnet"]["reported_usage_usd"], 0.02)
        self.assertEqual(r["models"]["api:sonnet"]["reported_usage_usd"], 0.01)

    def test_unknown_cost_not_mistaken_for_free(self):
        self.write([self.row(usd=0), self.row(usd=None), self.row(usd=-1),
                    self.row(usd=float("nan")), self.row(usd=True)])
        s = kw.resource_evidence(now=self.now)["models"]["logged:sonnet"]
        self.assertEqual(s["unknown_cost_calls"], 5)
        self.assertEqual(s["priced_calls"], 0)

    def test_failure_skip_and_unknown_outcome_are_distinct(self):
        missing = self.row()
        del missing["err"]
        self.write([self.row(), self.row(err="fixture failure"),
                    missing, self.row(skip="budget", usd=0)])
        s = kw.resource_evidence(now=self.now)["models"]["logged:sonnet"]
        self.assertEqual((s["attempts"], s["answered"], s["failed"],
                          s["unknown_outcome"], s["skipped"]), (3, 1, 1, 1, 1))

    def test_scope_and_time_bounds(self):
        self.write([self.row(), self.row(tag="private-chat.log", m="private-model"),
                    self.row(t=self.now + 1), self.row(t=self.now - 3601)])
        r = kw.resource_evidence(hours=1, now=self.now)
        self.assertEqual(set(r["models"]), {"logged:sonnet"})
        self.assertEqual(r["models"]["logged:sonnet"]["attempts"], 1)

    def test_median_uses_only_valid_latency_samples(self):
        self.write([self.row(ms=10), self.row(ms=50), self.row(ms=None),
                    self.row(ms=-1)])
        s = kw.resource_evidence(now=self.now)["models"]["logged:sonnet"]
        self.assertEqual(s["latency_samples"], 2)
        self.assertEqual(s["median_ms"], 30)

    def test_missing_and_malformed_log_are_visible(self):
        self.assertFalse(kw.resource_evidence(now=self.now)["available"])
        self.log.write_text("invalid\n[]\n" + json.dumps(self.row()), encoding="utf-8")
        r = kw.resource_evidence(now=self.now)
        self.assertTrue(r["available"])
        self.assertEqual(r["malformed_lines"], 2)
        self.assertEqual(r["models"]["logged:sonnet"]["attempts"], 1)


if __name__ == "__main__":
    unittest.main()

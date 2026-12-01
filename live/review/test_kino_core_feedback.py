"""Offline Unified Self regressions; no live memories, models or network."""
import json
import pathlib
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "robots"))
import kino_core as kc


class CoreFeedback(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.clock = 1800000000.0
        for name, value in (("HERE", str(self.root)),
                            ("STORE", str(self.root / "core.json")),
                            ("_TL_CACHE", {"t": 0.0, "hours": None, "v": ([], [])})):
            p = patch.object(kc, name, value)
            p.start()
            self.addCleanup(p.stop)
        p = patch.object(kc.time, "time", side_effect=lambda: self.clock)
        p.start()
        self.addCleanup(p.stop)

    def test_windows_do_not_share_incompatible_cache(self):
        recent = self.clock - 60
        older = self.clock - 7200
        future = self.clock + 60
        records = [{"t": t, "err": None} for t in (recent, older, future)]
        records += [{"t": self.clock - 10, "err": "failed"},
                    {"t": self.clock - 20}]
        # Nonstandard spacing still parses as the same JSON protocol.
        (self.root / "brain_costs.jsonl").write_text(
            "\n".join(json.dumps(r, separators=(",", " : ")) for r in records),
            encoding="utf-8")
        (self.root / "kino_stream.json").write_text(
            json.dumps([{"t": t} for t in (recent, older, future)]),
            encoding="utf-8")
        self.assertEqual(kc.gap_inputs(24), ([older, recent], [older, recent]))
        self.assertEqual(kc.gap_inputs(1), ([recent], [recent]))
        self.assertEqual(kc.gap_inputs(24), ([older, recent], [older, recent]))

    def test_cache_returns_independent_lists(self):
        t = self.clock - 60
        kc._TL_CACHE.update(t=self.clock, hours=1, v=([t], [t]))
        a, b = kc.gap_inputs(1)
        a.clear()
        b.append(123)
        self.assertEqual(kc.gap_inputs(1), ([t], [t]))

    def test_cached_window_expires_old_evidence(self):
        kc._TL_CACHE.update(t=self.clock, hours=1,
                            v=([self.clock - 3599], [self.clock - 3599]))
        self.clock += 2
        self.assertEqual(kc.gap_inputs(1), ([], []))

    def test_failed_handoff_is_retried_and_only_receipt_is_logged(self):
        observation = {"key": "fixture", "text": "Measured discrepancy.",
                       "evidence": {"n": 12}}
        replies = iter([RuntimeError("unavailable"), None, "m17"])
        calls = []
        def impress(*args, **kwargs):
            calls.append(args)
            reply = next(replies)
            if isinstance(reply, Exception):
                raise reply
            return reply
        with patch.object(kc, "coherence", return_value=[observation]), \
             patch.object(kc, "_m", return_value=types.SimpleNamespace(impress=impress)):
            for _ in range(2):
                self.assertEqual(kc.coherence_tick(every_h=0), [])
                self.assertNotIn("fixture", kc._load().get("coh_seen", {}))
                self.assertEqual(kc._load().get("coh_log", []), [])
            accepted = kc.coherence_tick(every_h=0)
            self.assertEqual(accepted[0]["impression_id"], "m17")
            self.assertEqual(kc._load()["coh_log"][0]["impression_id"], "m17")
            self.assertEqual(kc.coherence_tick(every_h=0), [])
            self.assertEqual(len(calls), 3)


if __name__ == "__main__":
    unittest.main()

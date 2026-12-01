"""Offline regression tests; never use the live commitment ledger."""
import pathlib
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "robots"))
import kino_commit as kc


class CommitmentReliability(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = patch.object(kc, "LEDGER", str(pathlib.Path(self.tmp.name) / "ledger.json"))
        p.start()
        self.addCleanup(p.stop)

    def seed(self, rows):
        kc._save({"items": rows, "n": len(rows)})

    def row(self, i, what, status="open", cid="chat-a", kind="check"):
        return dict(id="c%d" % i, uid="user-a", cid=cid, what=what,
                    status=status, kind=kind, t=1, due=2, tries=0)

    def test_open_survives_history_pruning(self):
        rows = [self.row(1, "unfinished")]
        rows += [self.row(i, "closed", "kept") for i in range(2, 502)]
        self.seed(rows)
        kc._mut(lambda d: None)
        self.assertEqual([x["id"] for x in kc.open_for()], ["c1"])
        self.assertEqual(len(kc._load()["items"]), 401)

    def test_exact_description_beats_fuzzy_match(self):
        self.seed([self.row(1, "check train ticket"),
                   self.row(2, "check train ticket refund")])
        self.assertEqual(kc.resolve("chat-a", "check train ticket", "kept")["id"], "c1")
        self.assertEqual([x["id"] for x in kc.open_for()], ["c2"])

    def test_ambiguous_description_is_not_completed(self):
        self.seed([self.row(1, "check train ticket"),
                   self.row(2, "check train refund")])
        self.assertIsNone(kc.resolve("chat-a", "check train", "kept"))
        self.assertEqual(len(kc.open_for()), 2)

    def test_stale_id_cannot_match_description(self):
        self.seed([self.row(1, "c999")])
        self.assertIsNone(kc.resolve("chat-a", "c999", "kept"))
        self.assertEqual(len(kc.open_for()), 1)

    def test_other_chat_id_cannot_resolve(self):
        self.seed([self.row(1, "check invoice", cid="chat-b")])
        kc.resolve_ids("chat-a", ["c1"])
        self.assertEqual(len(kc.open_for()), 1)

    def test_model_cannot_mark_test_or_build_kept(self):
        self.seed([self.row(1, "test robot", kind="test"),
                   self.row(2, "build robot", kind="build"),
                   self.row(3, "check invoice")])
        kc.resolve_ids("chat-a", ["c1", "c2", "c3", "c99"])
        self.assertEqual([x["id"] for x in kc.open_for()], ["c1", "c2"])

    def test_distinct_ordinary_promises_are_not_deduplicated(self):
        for what in ("check train booking", "check train refund"):
            self.assertEqual(len(kc.add("user-a", "chat-a", [
                {"what": what, "kind": "check", "minutes": 10}
            ])), 1)
        self.assertEqual(len(kc.open_for("user-a", "chat-a")), 2)

    def test_repeated_ordinary_promise_is_deduplicated(self):
        self.assertEqual(len(kc.add("user-a", "chat-a", [
            {"what": "check train refund", "kind": "check"}
        ])), 1)
        self.assertEqual(kc.add("user-a", "chat-a", [
            {"what": "check  train refund", "kind": "check"}
        ]), [])
        self.assertEqual(len(kc.open_for()), 1)

    def test_distinct_ordinary_kinds_are_preserved(self):
        for kind in ("check", "tell"):
            self.assertEqual(len(kc.add("user-a", "chat-a", [
                {"what": "train refund", "kind": kind}
            ])), 1)
        self.assertEqual(len(kc.open_for()), 2)

    def test_legacy_trading_action_deduplication_is_preserved(self):
        self.assertEqual(len(kc.add("user-a", "chat-a", [
            {"what": "test robot strategy", "kind": "test"}
        ])), 1)
        self.assertEqual(kc.add("user-a", "chat-a", [
            {"what": "test robot strategy again", "kind": "test"}
        ]), [])
        self.assertEqual(len(kc.open_for()), 1)

    def test_unrelated_result_does_not_keep_tell_promise(self):
        import time
        row = dict(self.row(1, "report train refund", kind="tell"),
                   t=time.time()-100, due=time.time()+3600)
        self.seed([row])
        kc.tick({"chat": lambda cid: {"msgs": [{"role": "result", "t": time.time()}]}})
        self.assertEqual(len(kc.open_for()), 1)

    def test_corrupted_ledger_preserved(self):
        p = pathlib.Path(kc.LEDGER)
        p.write_text("{", encoding="utf-8")
        with self.assertRaises(ValueError):
            kc.add("user-a", "chat-a", [{"what": "fixture"}])
        self.assertEqual(p.read_text(encoding="utf-8"), "{")


if __name__ == "__main__":
    unittest.main()

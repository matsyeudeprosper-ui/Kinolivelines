"""Offline casebook regressions with synthetic cached embeddings."""
import pathlib
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "robots"))
import kino_cases as kc


class CaseTransfer(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = patch.object(kc, "STORE", str(pathlib.Path(self.tmp.name) / "cases.json"))
        p.start()
        self.addCleanup(p.stop)

    def test_short_multilingual_corrections_are_retained(self):
        for verdict in ("違う", "لا", "No"):
            kc.add_case("a", "fixture", verdict)
        self.assertEqual(len(kc._load()["a"]["cases"]), 3)

    def test_same_verdict_different_contexts_are_retained(self):
        for situation in ("first train", "second train", "first train"):
            kc.add_case("a", "fixture", "Book the next available train", situation)
        self.assertEqual(len(kc._load()["a"]["cases"]), 2)

    def test_semantic_candidate_carries_context_and_provenance(self):
        kc.add_case("a", "予約", "払い戻し", "出発前", source="his word", t=100)
        kc.add_case("a", "fixture", "unrelated", "other", source="practice", t=200)
        kc.add_case("b", "fixture", "PRIVATE OTHER USER")
        seen = []
        def cached(texts, model):
            seen.extend(texts)
            return {0: [1, 0], 1: [1, 0], 2: [0, 1]}
        recall = types.SimpleNamespace(backend=lambda: "fixture", cached=cached,
                   _cos=lambda a, b: sum(x*y for x,y in zip(a,b)),
                   _fill_bg=lambda *a: None)
        with patch.dict(sys.modules, {"kino_recall": recall}):
            result = kc.cases_block("a", topic_text="reembolso")
        self.assertIn("出発前", seen[1])
        self.assertIn("his word; semantic candidate", result)
        self.assertLess(result.index("払い戻し"), result.index("unrelated"))
        self.assertNotIn("PRIVATE OTHER USER", result)

    def test_unavailable_semantic_backend_does_not_claim_relevance(self):
        kc.add_case("a", "fixture", "short correction")
        with patch.dict(sys.modules, {"kino_recall": types.SimpleNamespace(backend=lambda: None)}):
            result = kc.cases_block("a", topic_text="short correction")
        self.assertIn("relevance unverified", result)
        self.assertNotIn("semantic candidate", result)

    def test_structured_chart_match_still_available(self):
        kc.add_case("a", "fixture", "chart observation", sig="R:GG")
        with patch.dict(sys.modules, {"kino_recall": types.SimpleNamespace(backend=lambda: None)}):
            result = kc.cases_block("a", sig="R:GG", topic_text="任意")
        self.assertIn("structured chart match", result)


if __name__ == "__main__":
    unittest.main()

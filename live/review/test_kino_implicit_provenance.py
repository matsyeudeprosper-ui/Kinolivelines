"""Synthetic multilingual vectors only; no models, network or live memory."""
import pathlib
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "robots"))
import kino_implicit as ki


class AssociativeLearning(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = patch.object(ki, "STORE", str(pathlib.Path(self.tmp.name) / "implicit.json"))
        p.start()
        self.addCleanup(p.stop)
        self.model = "space-a"
        self.vector = [1.0, 0.0]
        self.actual = None
        self.fills = []
        self.recall = types.SimpleNamespace(
            backend=lambda: self.model,
            embed=lambda texts, **kwargs: (self.actual or self.model, [self.vector]),
            cached=lambda texts, model: {i: self.vector for i, t in enumerate(texts)},
            _fill_bg=lambda texts, model: self.fills.append((texts, model)))
        p = patch.dict(sys.modules, {"kino_recall": self.recall})
        p.start()
        self.addCleanup(p.stop)
        self.now = 1800000000

    def traces(self):
        return ki._load()["traces"]

    def test_same_space_associations_learn_from_new_experience(self):
        self.assertTrue(ki._learn("陶芸", 0.8, self.now))
        self.assertTrue(ki._learn("cerámica", 0.4, self.now))
        traces = self.traces()
        self.assertEqual(len(traces), 1)
        self.assertEqual(traces[0]["model"], "space-a")
        self.assertEqual(traces[0]["n"], 2)
        self.assertAlmostEqual(traces[0]["v"], 0.6)
        self.assertGreater(ki.pulls(["pottery"], self.now)[0], 0)

    def test_provider_change_cannot_mix_identical_dimension_spaces(self):
        ki._learn("陶芸", 0.9, self.now)
        self.model = "space-b"
        self.assertEqual(ki.pulls(["cerámica"], self.now), {})
        ki._learn("陶芸", -0.8, self.now)
        self.assertEqual(len(self.traces()), 2)
        self.assertLess(ki.pulls(["cerámica"], self.now)[0], 0)
        self.model = "space-a"
        self.assertGreater(ki.pulls(["cerámica"], self.now)[0], 0)

    def test_unknown_legacy_provenance_is_not_guessed(self):
        legacy = {"label": "legacy", "vec": [1.0, 0.0], "v": 0.8,
                  "n": 2, "t": self.now}
        ki._save({"traces": [legacy]})
        self.assertEqual(ki.pulls(["new cue"], self.now), {})
        ki._learn("new cue", -0.7, self.now)
        self.assertEqual(self.traces()[0], legacy)
        self.assertEqual(len(self.traces()), 2)

    def test_incompatible_dimensions_are_not_comparable(self):
        ki._learn("cerámica", 0.8, self.now)
        self.vector = [1.0, 0.0, 0.0]
        self.assertEqual(ki.pulls(["cue"], self.now), {})
        self.assertIsNone(ki._cos([1, 0], [1, 0, 0]))
        ki._learn("new dimension", -0.7, self.now)
        self.assertEqual(len(self.traces()), 2)

    def test_invalid_observations_cannot_change_associations(self):
        for v in ([0, 0], [float("nan"), 1], [float("inf"), 1], ["x", 1], []):
            self.vector = v
            self.assertIsNone(ki._learn("valid cue", 0.8, self.now))
        self.vector = [1, 0]
        self.assertIsNone(ki._learn("valid cue", float("nan"), self.now))
        self.actual = "different-space"
        self.assertIsNone(ki._learn("valid cue", 0.8, self.now))
        self.assertEqual(self.traces(), [])


if __name__ == "__main__":
    unittest.main()

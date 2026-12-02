"""Isolated Lab continuity, context and release verification."""
import json
import pathlib
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "robots"))
from kino_lab_dialogue import LabDialogue
from kino_lab_release import FILES, SHARED_SOURCES, build, verify


class LabContinuity(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.state = self.root / "history.json"
        self.model = Mock(return_value="Reply")

    def test_restart_and_reset(self):
        LabDialogue(self.model, state_path=self.state).turn("こんにちは")
        lab = LabDialogue(self.model, state_path=self.state)
        lab.turn("second")
        self.assertIn("こんにちは", json.loads(self.model.call_args.args[1])[0]["text"])
        lab.reset()
        self.assertEqual(json.loads(self.state.read_text(encoding="utf-8")), [])

    def test_corrupt_state_not_overwritten(self):
        self.state.write_text("{", encoding="utf-8")
        with self.assertRaises(ValueError):
            LabDialogue(self.model, state_path=self.state)
        self.assertEqual(self.state.read_text(), "{")
        self.model.assert_not_called()

    def test_failed_write_does_not_change_live_history(self):
        lab = LabDialogue(self.model, state_path=self.state)
        with patch("kino_lab_dialogue.os.replace", side_effect=OSError("fixture")):
            with self.assertRaises(OSError):
                lab.turn("first")
        lab.turn("second")
        self.assertIn("second", json.loads(self.model.call_args.args[1])[0]["text"])
        self.assertNotIn("first", json.loads(self.model.call_args.args[1])[0]["text"])

    def test_timezone_and_grounded_driver(self):
        reader = Mock(return_value=json.dumps({"driver":{"interpretation":"need clarity","evidence":"困っています","basis":"inferred"}}, ensure_ascii=False))
        lab = LabDialogue(self.model, timezone="UTC", reader=reader)
        lab.turn("今困っています")
        system = json.loads(self.model.call_args.args[1])[0]["text"]
        self.assertIn("supplied_timezone", system)
        self.assertIn("need clarity", system)
        self.assertIn("Tentative reading", system)
        lab.turn("different")
        self.assertNotIn("need clarity", json.loads(self.model.call_args.args[1])[0]["text"])

    def test_history_byte_bound(self):
        self.model.return_value = "界"*12000
        lab = LabDialogue(self.model, state_path=self.state)
        for _ in range(10):
            lab.turn("界"*4000)
        self.assertLessEqual(len(self.model.call_args.args[1].encode("utf-8")), 140000)
        self.assertLess(self.state.stat().st_size, 500000)
        LabDialogue(self.model, state_path=self.state)

    def test_release_tampering_and_unapproved_file_rejected(self):
        src, dst = self.root / "source", self.root / "release"
        src.mkdir()
        for rel in FILES:
            p = src.parent / SHARED_SOURCES[rel] if rel in SHARED_SOURCES else src / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("fixture", encoding="utf-8")
        (src / "private.json").write_text("not included", encoding="utf-8")
        rev = "a"*40
        manifest = build(src, dst, rev)
        self.assertEqual(verify(dst, manifest), rev)
        self.assertFalse((dst / "private.json").exists())
        extra = dst / "unknown.py"
        extra.write_text("fixture")
        with self.assertRaises(ValueError):
            verify(dst, manifest)
        extra.unlink()
        (dst / FILES[0]).write_text("modified")
        with self.assertRaises(ValueError):
            verify(dst, manifest)
        with self.assertRaises(ValueError):
            verify(dst, "b"*64)


if __name__ == "__main__":
    unittest.main()

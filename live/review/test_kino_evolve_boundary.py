"""Trusted edit validator tests: no model, VPS, credentials or integration."""
import os
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "robots"))
import kino_evolve as ke


class EditBoundary(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.target = self.root / "kino_example.py"
        self.target.write_text("x = 1", encoding="utf-8")

    def test_kernel_is_protected(self):
        core = self.root / "kino_core.py"
        core.write_text("privacy = True", encoding="utf-8")
        self.assertFalse(ke.editable(core.name))
        for dry in (True, False):
            self.assertFalse(ke.apply_edits(self.tmp.name, [
                (core.name, "True", "False")
            ], dry=dry)[0])
        self.assertEqual(core.read_text(encoding="utf-8"), "privacy = True")

    def test_plain_file_remains_editable(self):
        self.assertTrue(ke.apply_edits(self.tmp.name, [
            (self.target.name, "1", "2")
        ])[0])
        self.assertEqual(self.target.read_text(encoding="utf-8"), "x = 2")

    def test_path_aliases_and_trailing_newline_are_rejected(self):
        for name in ("../kino_example.py", "sub/kino_example.py",
                     r"sub\kino_example.py", "kino_example.py\n",
                     str(self.target)):
            with self.subTest(name=name):
                self.assertFalse(ke.apply_edits(self.tmp.name, [(name, "1", "2")])[0])
        self.assertEqual(self.target.read_text(encoding="utf-8"), "x = 1")

    def test_mixed_batch_rejected_before_writing(self):
        self.assertFalse(ke.apply_edits(self.tmp.name, [
            (self.target.name, "1", "2"), ("kino_core.py", None, "unsafe")
        ])[0])
        self.assertEqual(self.target.read_text(encoding="utf-8"), "x = 1")

    def test_hardlink_cannot_edit_other_file(self):
        alias = self.root / "kino_alias.py"
        try:
            os.link(self.target, alias)
        except OSError as exc:
            self.skipTest(str(exc))
        self.assertFalse(ke.apply_edits(self.tmp.name, [(alias.name, "1", "2")])[0])
        self.assertEqual(self.target.read_text(encoding="utf-8"), "x = 1")

    def test_symlink_cannot_edit_other_file(self):
        alias = self.root / "kino_alias.py"
        try:
            alias.symlink_to(self.target)
        except OSError as exc:
            self.skipTest(str(exc))
        self.assertFalse(ke.apply_edits(self.tmp.name, [(alias.name, "1", "2")])[0])
        self.assertEqual(self.target.read_text(encoding="utf-8"), "x = 1")

    def test_new_normal_module_is_allowed(self):
        self.assertTrue(ke.apply_edits(self.tmp.name, [("kino_new.py", None, "x = 1")])[0])
        self.assertEqual((self.root / "kino_new.py").read_text(encoding="utf-8"), "x = 1")


if __name__ == "__main__":
    unittest.main()

"""Offline runtime and persistent attempt tests; no production files or API calls."""
import json
import pathlib
import tempfile
import sys
import unittest
from unittest.mock import patch, MagicMock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "robots"))
from kino_lab_launcher import read_config, smoke, run
from kino_lab_model import LabModel


class Runtime(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)

    def test_explicit_config_only(self):
        p = self.root / "config.json"
        c = {"token": "x"*64, "api_key": "fixture", "model": "fixture-model",
             "timezone": "UTC", "max_calls": 1, "reader": False}
        p.write_text(json.dumps(c), encoding="utf-8")
        self.assertEqual(read_config(p), c)
        c["production_fallback"] = True
        p.write_text(json.dumps(c), encoding="utf-8")
        with self.assertRaises(ValueError):
            read_config(p)

    def test_broker_config_has_no_provider_key(self):
        p = self.root / "config.json"
        c = {"token":"x"*64,"provider":"local_free_broker","broker_key":"ab"*32,"timezone":None,"reader":False}
        p.write_text(json.dumps(c),encoding="utf-8")
        self.assertEqual(read_config(p),c)
        c["api_key"]="forbidden"
        p.write_text(json.dumps(c),encoding="utf-8")
        with self.assertRaises(ValueError):
            read_config(p)
        del c["api_key"]
        c["broker_key"]="x"*64
        p.write_text(json.dumps(c),encoding="utf-8")
        with self.assertRaises(ValueError):
            read_config(p)

    def test_runtime_requires_identity_before_reading_secrets(self):
        with patch("kino_lab_launcher.require_windows_lab", side_effect=RuntimeError("not Lab")), patch("kino_lab_launcher.read_config") as read:
            with self.assertRaises(RuntimeError):
                run(self.root / "config.json", self.root)
            read.assert_not_called()

    def test_persistent_attempts_survive_failed_request_and_restart(self):
        path = self.root / "attempts.sqlite"
        a = LabModel("fixture", "fixture", max_calls=1, attempt_store=path)
        a._opener = MagicMock()
        a._opener.open.side_effect = OSError("fixture")
        history = '[{"role":"user","text":"fixture"}]'
        with self.assertRaises(OSError):
            a("system", history)
        b = LabModel("fixture", "fixture", max_calls=1, attempt_store=path)
        b._opener = MagicMock()
        with self.assertRaises(RuntimeError):
            b("system", history)
        b._opener.open.assert_not_called()

    def test_offline_smoke(self):
        smoke()


if __name__ == "__main__":
    unittest.main()

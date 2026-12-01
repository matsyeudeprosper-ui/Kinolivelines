"""No real missions, model calls, chat data, payments or network access."""
import json
import pathlib
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "robots"))
import kino_missions as km


class MissionContinuity(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = pathlib.Path(self.tmp.name) / "missions.json"
        for name, value in (("STORE", str(self.store)), ("_RESTAGED", {})):
            p = patch.object(km, name, value)
            p.start()
            self.addCleanup(p.stop)

    def test_missing_ledger_can_be_initialized(self):
        self.assertEqual(km._load(), {"missions": []})

    def test_corrupt_ledger_cannot_be_overwritten(self):
        self.store.write_text('{"missions": [', encoding="utf-8")
        before = self.store.read_bytes()
        with self.assertRaises(json.JSONDecodeError):
            km._mut(lambda d: d["missions"].clear())
        self.assertEqual(self.store.read_bytes(), before)

    def test_invalid_structure_cannot_be_overwritten(self):
        self.store.write_text('{"missions": null}', encoding="utf-8")
        before = self.store.read_bytes()
        with self.assertRaises(ValueError):
            km._mut(lambda d: None)
        self.assertEqual(self.store.read_bytes(), before)

    def test_active_missions_survive_history_retention_and_reload(self):
        active = [{"id": "active-" + status, "uid": "other", "cid": "other",
                   "status": status, "t": 1, "next_t": 1} for status in km.OPEN]
        closed = [{"id": "old-%d" % i, "uid": "other", "cid": "other",
                   "status": "done", "t": i} for i in range(510)]
        km._save({"missions": active + closed})
        with patch.object(km.threading, "Thread"):
            mid = km.create("new-user", "new-chat", "test fixture", lang="ja")
        persisted = km._load()["missions"]
        self.assertEqual(len(persisted), 500 + len(active) + 1)
        self.assertTrue(all(km.get(m["id"]) for m in active))
        self.assertIsNotNone(km.get(mid))
        self.assertIsNone(km.get("old-0"))

    def test_card_language_uses_supplied_locale_not_french_binary(self):
        for lang, title, stage in (("ja", "電車の予約", "確認中"),
                                   ("ar", "حجز القطار", "قيد التحقق"),
                                   ("es", "Reserva del tren", "En revisión")):
            with self.subTest(lang=lang):
                km._save({"missions": [{"id": lang, "uid": "u", "cid": "c",
                                        "status": "open", "what": title, "log": []}]})
                prompts = []
                def fake_model(system, user, **kwargs):
                    prompts.append(system)
                    return json.dumps({"title": title, "stage": stage}, ensure_ascii=False)
                with patch.dict(sys.modules, {"robot_warm": types.SimpleNamespace(ask_text=fake_model)}):
                    km._name_it(lang, title, lang)
                    km.restage(lang, title, lang)
                self.assertEqual(len(prompts), 2)
                self.assertTrue(all("(" + lang + ")" in p for p in prompts))
                self.assertEqual(km.get(lang)["title"], title)
                self.assertEqual(km.get(lang)["stage"], stage)


if __name__ == "__main__":
    unittest.main()

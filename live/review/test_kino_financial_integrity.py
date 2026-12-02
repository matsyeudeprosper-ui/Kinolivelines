"""Offline financial regressions: temporary ledgers, mocked providers and no notifications."""
import concurrent.futures
import json
import pathlib
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "robots"))
import kino_spend as sp
import kino_wallet as wa
import kino_whop as wh
import kino_pay as pay


class FinancialIntegrity(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        for mod, name, value in (
            (sp, "STORE", str(self.root / "spend.json")),
            (sp, "OFF", str(self.root / "off")),
            (wa, "STORE", str(self.root / "wallet.json")),
            (wa, "CFG", str(self.root / "wallet_cfg.json")),
            (wa, "COSTS", str(self.root / "costs.jsonl")),
            (wh, "HERE", str(self.root)),
            (wh, "LOG", str(self.root / "whop.log")),
            (pay, "STORE", str(self.root / "pay.json")),
            (pay, "ON_PAID", []),
            (sp, "NOTIFY", None),
        ):
            p = patch.object(mod, name, value)
            p.start()
            self.addCleanup(p.stop)
        p = patch.dict(sys.modules, {
            "kino_mail": types.SimpleNamespace(OWNER_EMAIL="fixture", send_now=lambda *a: None),
            "kino_story": types.SimpleNamespace(milestone=lambda *a, **k: None),
            "kino_inner": types.SimpleNamespace(feel=lambda *a, **k: None),
            "kino_urge": types.SimpleNamespace(add=lambda *a: None),
            "kino_work": types.SimpleNamespace(diary=lambda *a: None),
        })
        p.start()
        self.addCleanup(p.stop)

    def test_spend_invalid_amounts_and_short_multilingual_purpose(self):
        for amount in (float("nan"), float("inf"), True, -1, 0, "0.001", "invalid"):
            with self.subTest(amount=amount):
                self.assertFalse(sp.check(amount, "service", "工具")[0])
        self.assertTrue(sp.check("1.01", "service", "工具")[0])

    def test_exact_daily_limit(self):
        sp.record("29.99", "service", "fixture")
        sp.record("20", "service", "fixture")
        self.assertTrue(sp.check("0.01", "service", "fixture")[0])
        self.assertFalse(sp.check("0.02", "service", "fixture")[0])

    def test_corrupt_spending_ledger_blocks_and_is_preserved(self):
        path = pathlib.Path(sp.STORE)
        path.write_text("{", encoding="utf-8")
        self.assertTrue(sp.frozen())
        self.assertFalse(sp.check(1, "service", "fixture")[0])
        with self.assertRaises(ValueError):
            sp.record(1, "service", "fixture")
        self.assertEqual(path.read_text(encoding="utf-8"), "{")

    def test_financial_history_not_truncated(self):
        sp._w({"spends": [{"eur": 0.01, "day": "2020-01-01",
                           "kind": "client_job", "mission": "fixture"}] * 2000, "frozen": False})
        sp.record(1, "service", "fixture")
        self.assertEqual(len(sp._j()["spends"]), 2001)

    def test_wallet_replay_returns_original_allocation(self):
        pathlib.Path(wa.CFG).write_text('{"share":0.5}', encoding="utf-8")
        self.assertEqual(wa.income(10, "fixture", "payment-1"), 5)
        pathlib.Path(wa.CFG).write_text('{"share":0.8}', encoding="utf-8")
        self.assertEqual(wa.income(10, "fixture", "payment-1"), 5)
        with self.assertRaises(ValueError):
            wa.income(11, "fixture", "payment-1")
        self.assertEqual(len(wa._load()["income"]), 1)

    def test_wallet_supports_reversal_and_rejects_nonfinite(self):
        self.assertEqual(wa.income(-4, "refund", "refund-1"), -2)
        with self.assertRaises(ValueError):
            wa.income(float("nan"), "fixture", "bad")
        self.assertEqual(len(wa._load()["income"]), 1)

    def test_first_cost_row_is_not_lost(self):
        day = "2026-11-02"
        import calendar
        t = calendar.timegm(time.strptime(day, "%Y-%m-%d"))
        pathlib.Path(wa.COSTS).write_text(json.dumps(
            {"t": t, "tag": "kino_work.log", "usd": 0.12}), encoding="utf-8")
        self.assertEqual(wa._ai_by_day([day])[day], 0.12)

    def test_corrupt_wallet_blocks_new_entry(self):
        path = pathlib.Path(wa.STORE)
        path.write_text("{", encoding="utf-8")
        with self.assertRaises(ValueError):
            wa.income(10, "fixture", "payment-1")
        self.assertEqual(path.read_text(encoding="utf-8"), "{")

    def test_checkout_rejects_invalid_amount_without_api(self):
        with patch.object(wh, "env", return_value="sandbox"), \
             patch.object(wh, "mission_paid", return_value=None), \
             patch.object(wh, "_api") as api:
            for amount in (float("nan"), float("inf"), True, "0.001", "invalid"):
                self.assertFalse(wh.checkout_ref("fixture", amount)["ok"])
            api.assert_not_called()

    def test_concurrent_checkout_reuses_one_provider_result(self):
        with patch.object(wh, "env", return_value="sandbox"), \
             patch.object(wh, "mission_paid", return_value=None), \
             patch.object(wh, "cfg", return_value={}), \
             patch.object(wh, "_creds", return_value={}), \
             patch.object(wh, "_api", return_value={"id": "test", "purchase_url": "https://example.test/"}) as api:
            barrier = threading.Barrier(2)
            def run():
                barrier.wait(timeout=5)
                return wh.checkout_ref("fixture", 10)
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(lambda _: run(), range(2)))
            self.assertTrue(all(r["ok"] for r in results))
            self.assertEqual(api.call_count, 1)
            self.assertEqual(sum(bool(r.get("reused")) for r in results), 1)

    def test_payment_invalid_amount_or_id_not_credited(self):
        pay._save({"invoices": [{"ref": "abc", "status": "waiting"}]})
        for amount, pid in ((0, "id"), (-1, "id"), (float("nan"), "id"),
                            (float("inf"), "id"), (True, "id"), (10, "")):
            self.assertFalse(pay.paid("kino|earn-abc|1", amount, pid))
        self.assertEqual(pay.status_of("abc"), "waiting")

    def test_payment_conflicting_replay_does_not_duplicate_credit(self):
        pay._save({"invoices": [
            {"ref": "abc", "status": "waiting", "what": "fixture", "payer": ""},
            {"ref": "def", "status": "waiting", "what": "fixture", "payer": ""}]})
        self.assertTrue(pay.paid("kino|earn-abc|1", 10, "receipt"))
        self.assertTrue(pay.paid("kino|earn-abc|1", 10, "receipt"))
        self.assertFalse(pay.paid("kino|earn-abc|1", 11, "receipt"))
        self.assertFalse(pay.paid("kino|earn-def|1", 10, "receipt"))
        self.assertEqual(pay.status_of("def"), "waiting")
        self.assertEqual(len(wa._load()["income"]), 1)


if __name__ == "__main__":
    unittest.main()

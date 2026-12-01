"""No network, browser, client data, mail, payment or production writes."""
import json
import pathlib
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "robots"))
import kino_sales as ks


class DeliveryEvidence(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for name, value in (("STORE", str(pathlib.Path(self.tmp.name) / "sales.json")),
                            ("LOG", str(pathlib.Path(self.tmp.name) / "sales.log"))):
            p = patch.object(ks, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.site = "https://example.test/"
        ks._w(ks.STORE, {"items": [{"id": "p1", "key": "fixture",
             "name": "Fixture", "stage": "won", "history": []}]})
        ks.job("p1", scope="Build fixture", site=self.site)
        html = b'<html lang="ja"><head><title>Fixture</title><meta name="viewport"></head><body></body></html>'
        p = patch("urllib.request.urlopen", return_value=types.SimpleNamespace(read=lambda n: html))
        self.fetch = p.start()
        self.addCleanup(p.stop)
        p = patch("subprocess.run", return_value=types.SimpleNamespace(
            returncode=0, stdout=json.dumps({"issues": [], "notes": []})))
        self.browser = p.start()
        self.addCleanup(p.stop)

    def test_valid_current_site_qa_allows_delivery_status(self):
        self.assertTrue(ks.qa("p1")["ok"])
        self.assertEqual(ks.job("p1", status="delivered")["status"], "delivered")

    def test_scope_and_site_changes_invalidate_qa(self):
        for changes in ({"scope": "New scope"}, {"site": "https://other.test/"}):
            self.assertTrue(ks.qa("p1")["ok"])
            ks.job("p1", **changes)
            self.assertIn("error", ks.job("p1", status="delivered"))

    def test_unrelated_preview_cannot_authorize_delivery(self):
        self.assertTrue(ks.qa("p1", url="https://preview.test/")["ok"])
        self.assertIn("error", ks.job("p1", status="delivered"))

    def test_failed_fetch_invalidates_previous_pass(self):
        self.assertTrue(ks.qa("p1")["ok"])
        self.fetch.side_effect = OSError("fixture")
        self.assertFalse(ks.qa("p1")["ok"])
        self.assertIn("error", ks.job("p1", status="delivered"))

    def test_incomplete_browser_cannot_pass(self):
        for failure in ("could not start the test browser", "the page check did not finish in 90 s"):
            self.browser.return_value.stdout = json.dumps({"issues": [failure], "notes": []})
            self.assertFalse(ks.qa("p1")["ok"])
            self.assertIn("error", ks.job("p1", status="delivered"))
        self.browser.side_effect = TimeoutError("fixture")
        self.assertFalse(ks.qa("p1")["ok"])

    def test_concurrent_scope_change_cannot_accept_stale_qa(self):
        result = self.browser.return_value
        def changed(*args, **kwargs):
            ks.job("p1", scope="Different scope")
            return result
        self.browser.side_effect = changed
        self.assertFalse(ks.qa("p1")["ok"])
        self.assertIn("error", ks.job("p1", status="delivered"))

    def test_old_unbound_or_future_receipt_rejected(self):
        d = ks._j(ks.STORE, {})
        job = d["items"][0]["job"]
        job["qa"] = {"ok": True, "url": self.site, "t": time.time()}
        ks._w(ks.STORE, d)
        self.assertIn("error", ks.job("p1", status="delivered"))
        job["qa"].update(binding=ks._delivery_binding(job), t=time.time() + 60)
        ks._w(ks.STORE, d)
        self.assertIn("error", ks.job("p1", status="delivered"))


if __name__ == "__main__":
    unittest.main()

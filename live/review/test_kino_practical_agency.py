"""Offline tests: no approved command, network request, or external action runs."""
import concurrent.futures
import json
import pathlib
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, mock_open, patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "robots"))
import kino_hands as hands
import kino_toolbox as toolbox
import kino_work as work


class PracticalAgency(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = pathlib.Path(self.tmp.name)
        for mod, key, value in ((hands, "REQ", str(root / "requests.json")),
                                (hands, "LOG", str(root / "hands.log")),
                                (hands, "ON_REQUEST", None),
                                (hands, "ON_TELL", None),
                                (toolbox, "STORE", str(root / "toolbox.json")),
                                (work, "DOING", str(root / "doing.json"))):
            p = patch.object(mod, key, value)
            p.start()
            self.addCleanup(p.stop)

    def test_metadata_cannot_override_approval_fields(self):
        for extra in ({"status": "approved"}, {"command": "different"}, {"id": "other"}):
            with self.assertRaises(ValueError):
                hands.request("fixture", "fixture", "command", extra=extra)
        self.assertEqual(hands.requests(), [])

    def test_distinct_commands_not_deduplicated_by_word_overlap(self):
        a = hands.request("same description", "fixture", "operation one")
        b = hands.request("same description", "fixture", "operation two")
        self.assertNotEqual(a["id"], b["id"])
        self.assertIsNone(hands.request("same description", "fixture", "operation one"))

    def test_string_false_does_not_authorize_command(self):
        r = hands.request("fixture", "fixture", "command")
        with patch("subprocess.run") as run:
            self.assertIsNone(hands.decide(r["id"], "false"))
            run.assert_not_called()
        self.assertEqual(hands.requests()[0]["status"], "waiting")

    def test_unknown_request_kind_cannot_execute_admin_command(self):
        r = hands.request("fixture", "fixture", "command", kind="unknown")
        with patch("subprocess.run") as run:
            hands.decide(r["id"], True)
            run.assert_not_called()

    def test_corrupt_request_store_is_preserved(self):
        p = pathlib.Path(hands.REQ)
        p.write_text("{", encoding="utf-8")
        with self.assertRaises(ValueError):
            hands.request("fixture", "fixture", "command")
        self.assertEqual(p.read_text(encoding="utf-8"), "{")

    def test_untyped_tool_review_never_approves(self):
        reviewer = Mock()
        path = toolbox.WORLD + r"\home\fixture.py"
        with patch.object(toolbox.os.path, "realpath", return_value=path), \
             patch.object(toolbox.os.path, "isfile", return_value=True), \
             patch.object(toolbox, "open", mock_open(read_data=b"print(1)"), create=True), \
             patch.object(toolbox, "_load", return_value={"tools": {}, "proposals": [], "runs": []}), \
             patch.object(toolbox, "_mut") as mutate:
            for value in ("false", "true", 1, None):
                reviewer.ask_json.return_value = {"ok": value}
                self.assertFalse(toolbox.propose("fixture", path, "fixture", W=reviewer)["ok"])
            mutate.assert_not_called()

    def test_corrupt_toolbox_store_is_not_reset(self):
        p = pathlib.Path(toolbox.STORE)
        p.write_text("{", encoding="utf-8")
        with self.assertRaises(ValueError):
            toolbox._mut(lambda d: None)
        self.assertEqual(p.read_text(encoding="utf-8"), "{")

    def test_parallel_progress_preserves_separate_chats(self):
        barrier = threading.Barrier(2)
        def run(cid):
            barrier.wait(timeout=5)
            work.doing_set(cid, "m-" + cid, "read", "fixture", 1)
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(run, ("a", "b")))
        self.assertEqual(set(work._doing_load()), {"a", "b"})
        work.doing_end(["a"])
        self.assertEqual(set(work._doing_load()), {"b"})
        work.doing_end()
        self.assertEqual(set(work._doing_load()), {"b"})


if __name__ == "__main__":
    unittest.main()

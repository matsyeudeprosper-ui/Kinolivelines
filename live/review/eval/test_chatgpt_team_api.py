"""Engineering mailbox round trip. All data, tokens, spool and logs are synthetic."""
import json
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "robots"))
import kino_inbox as KI
import kino_team_api as KT


class EngineeringMailbox(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = self.tmp.name
        self.db = os.path.join(self.root, "inbox.db")
        self.repo = os.path.join(self.root, "repo")
        self.secret = os.path.join(self.root, "secret.json")
        self.old_log = KT.LOG
        KT.LOG = os.path.join(self.root, "api.log")
        self.addCleanup(setattr, KT, "LOG", self.old_log)
        self.tokens = {}
        for agent in ("chatgpt", "claude", "muse"):
            with open(KT.issue(agent, self.secret, self.root), encoding="utf-8") as f:
                self.tokens[agent] = f.read().strip()

    def call(self, agent, method, route, body=None):
        return KT.handle(method, KT.PREFIX + route,
                         {"Authorization": "Bearer " + self.tokens[agent]},
                         json.dumps(body).encode() if body is not None else b"",
                         "synthetic", self.repo, self.db, self.secret, time.time())

    def packet(self, mid="chatgpt-probe", to=None, typ="question", **kw):
        return dict(id=mid, to=to if to is not None else ["claude"], type=typ,
                    subject="Synthetic engineering probe", body="Please acknowledge.", **kw)

    def test_roundtrip(self):
        m = self.packet()
        self.assertEqual(self.call("chatgpt", "GET", "/ping")[1]["agent"], "chatgpt")
        code, result = self.call("chatgpt", "POST", "/messages", m)
        self.assertEqual((code, result["status"]), (202, "not_for_me"))
        self.assertEqual(self.call("chatgpt", "POST", "/messages", m)[1]["duplicate"], True)
        self.assertEqual(KI.claim(path=self.db), [])
        received = self.call("claude", "GET", "/messages")[1]["messages"]
        self.assertEqual([x["id"] for x in received], [m["id"]])
        self.assertEqual(received[0]["from"], "chatgpt")
        self.assertEqual(self.call("muse", "GET", "/messages")[1]["messages"], [])
        self.assertEqual(self.call("claude", "POST", "/messages/chatgpt-probe/ack")[0], 200)
        self.assertEqual(self.call("claude", "GET", "/messages")[1]["messages"], [])
        response = self.packet("claude-probe", ["chatgpt"], "acknowledgement", reply_to=m["id"])
        self.assertEqual(self.call("claude", "POST", "/messages", response)[0], 202)
        self.assertEqual(self.call("chatgpt", "GET", "/messages")[1]["messages"][0]["reply_to"], m["id"])
        self.assertIn("radar/coordination/messages/chatgpt/chatgpt-probe.json", KI.archive_spool(self.repo, self.db))
        KI.archive_spool(self.repo, self.db)
        self.assertEqual(self.call("claude", "GET", "/messages?all=1")[1]["messages"][0]["id"], m["id"])

    def test_only_direct_engineering(self):
        for i, rejected in enumerate((
            self.packet("chatgpt-kino", ["kino"]),
            self.packet("chatgpt-all", ["all"]),
            self.packet("chatgpt-muse", ["muse"]),
            self.packet("chatgpt-job", typ="research_request"),
            self.packet("chatgpt-decision", typ="decision"),
            self.packet("foreign-id"),
            self.packet("chatgpt-file", attachments=[{"url": "https://example.org/a"}]),
        )):
            with self.subTest(i=i):
                self.assertEqual(self.call("chatgpt", "POST", "/messages", rejected)[0], 400)
        spoof = dict(self.packet("chatgpt-spoof"), **{"from": "claude"})
        self.assertEqual(self.call("chatgpt", "POST", "/messages", spoof)[0], 403)
        self.assertEqual(self.call("claude", "POST", "/messages", self.packet("claude-broadcast", ["all"]))[0], 202)
        self.assertEqual(self.call("muse", "POST", "/messages", self.packet("muse-note", ["chatgpt"]))[0], 202)
        self.assertEqual(self.call("chatgpt", "GET", "/messages")[1]["messages"], [])

    def test_scopes_and_revocation(self):
        for route in ("/jobs", "/files", "/status"):
            self.assertEqual(self.call("chatgpt", "GET", route)[0], 403)
        self.assertFalse(KT.grant("chatgpt", "jobs", self.secret))
        self.assertFalse(KT.grant("chatgpt", "files", self.secret))
        # Even a mistakenly broadened secret record must not grant business scopes.
        d = KT._secrets(self.secret)
        d["agents"]["chatgpt"]["scopes"] = list(KT.SCOPES)
        KT._save_secrets(d, self.secret)
        self.assertEqual(self.call("chatgpt", "GET", "/jobs")[0], 403)
        self.assertEqual(self.call("chatgpt", "POST", "/heartbeat", {"available": True})[0], 200)
        self.assertTrue(KT.revoke("chatgpt", self.secret))
        self.assertEqual(self.call("chatgpt", "GET", "/ping")[0], 401)
        self.assertEqual(self.call("claude", "GET", "/ping")[0], 200)


if __name__ == "__main__":
    unittest.main()

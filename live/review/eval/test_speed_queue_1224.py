"""12-24 (Dot/Kino ticket): 'first contact queued' split into named states - synthetic data, no live store touched"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_speed as K, kino_fb as KFb
ok = bad = 0
def check(c, m):
    global ok, bad
    ok, bad = ok + bool(c), bad + (not c); print(("ok   " if c else "FAIL ") + m)
now = time.time()
opps = {"demand:a": {"status": "lead_act", "first": now - 600, "extra": {"channel": "bsky_reply"},
                     "url": "https://syn.example/p/1", "text": "Looking for  a synthetic\nhelper"},
        "demand:b": {"status": "lead_act", "first": now - 300, "extra": {"channel": "ig_dm"}},
        "demand:c": {"status": "lead_act", "first": now - 200, "extra": {"channel": "fb_page"}},
        "demand:old": {"status": "lead_act", "first": now - 10 * 86400},
        "demand:done": {"status": "sent", "first": now - 100}}
KFb.load = lambda *a, **k: {"prov": {"o1": {"agenda": "demand:b", "order": "o1"},
                                     "o2": {"agenda": "demand:c", "order": "o2", "sent": now - 50}}}
d = K.build(now=now, leads={}, match={"profiles": {}}, opps=opps, people={}, fast=None, mail={}, online={})
q = {x["id"]: x for x in d["contact_queue"]}
check(q["demand:a"]["url"] == "https://syn.example/p/1" and q["demand:a"]["post"] == "Looking for a synthetic helper",
      "a queue entry carries the original post and its link")
check(set(q) == {"demand:a", "demand:b", "demand:c"}, "only recent lead_act items are listed")
check(q["demand:a"]["state"] == "actionable" and q["demand:a"]["owner"] == "kino", "no order -> Kino's own next step")
check(q["demand:b"]["state"] == "queued" and q["demand:b"]["owner"] == "muse", "unsent teammate order -> genuinely queued, named")
check(q["demand:c"]["state"] == "sent_awaiting", "sent order -> awaiting their answer")
check(all("since_min" in x and x["next"] for x in q.values()), "each item carries since + next event")
b = d["blocking_now"]
check("first contact queued, not sent yet" not in b, "old catch-all label gone")
check(b.get("actionable: Kino's own first contact not written yet") == 1 and
      b.get("first contact queued for a teammate, not sent yet") == 1, "blocking counts split")
check("not match -> verified delivery" in d["note"], "first_contact_s relabelled")
# 12-24 final remediation: a provider's written yes through a teammate's channel counts as a provider reply (synthetic)
rp = K.replies(now, 86400, {}, {}, sup={"ig/x": {"first": now - 600, "consent": {"state": "yes", "at": now - 3600,
                                                                                "channel": "instagram_dm"}},
                                        "ig/old": {"first": now - 9e5, "consent": {"state": "yes", "at": now - 9e5}}})
check(rp["replies"] == 1 and rp["by_side"] == {"provider": 1} and rp["arrival_to_detect_s"]["median_s"] == 3000.0
      and rp["detect_to_response_s"]["n"] == 0 and rp["not_answered_yet"] == 0,
      "teammate-channel consent counted as a provider reply, detection timed, response not invented")
check(K.replies(now, 86400, {}, {})["replies"] == 0, "own mail/notes given -> the live registry is never read")
print("\n%d ok, %d failed" % (ok, bad))

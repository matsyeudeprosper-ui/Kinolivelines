"""12-24: a public comment a teammate logged as SENT for Kino shows in his lead view (wrote_to_buyer_at), so he never
orders a second one. Synthetic data, temp folder only."""
import json, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_coordination as KC
import kino_fb as KF

ok = fail = 0
def check(name, cond):
    global ok, fail
    ok += bool(cond); fail += not cond
    print(("ok   " if cond else "FAIL ") + name)

tmp = tempfile.mkdtemp()
os.makedirs(os.path.join(tmp, "radar"))
ents = [{"id": "e1", "post_url": "https://www.facebook.com/groups/1/permalink/99/", "sent_at": "2026-12-24T13:23:31+01:00",
         "exact_text_sent": "hello", "state": "SENT"},
        {"id": "e2", "post_url": "https://facebook.com/groups/1/permalink/77/", "sent_at": None, "exact_text_sent": None,
         "state": "HELD"}]
json.dump({"entries": ents}, open(os.path.join(tmp, KF.MUSE_FILE), "w", encoding="utf-8"))
t = KC.team_touches(tmp)
check("sent entry kept", t.get(KC._url_key("https://facebook.com/groups/1/permalink/99")) == ["2026-12-24T13:23:31+01:00"])
check("held entry ignored", KC._url_key("https://facebook.com/groups/1/permalink/77") not in t)
check("url forms match", KC._url_key("https://m.facebook.com/groups/1/permalink/99?x=1") == KC._url_key("http://facebook.com/groups/1/permalink/99/"))

L = {"https://facebook.com/groups/1/permalink/99": {"via": "radar", "radar_url": "https://facebook.com/groups/1/permalink/99"},
     "https://facebook.com/groups/1/permalink/77": {"via": "radar"},
     "https://example.org/x": {"via": "radar", "replied": 1798000000.0}}
fb = {f["lead_id"]: f for f in KC.feedback(L, touches=t)}
check("touched lead shows our write", fb["https://facebook.com/groups/1/permalink/99"]["wrote_to_buyer_at"] == "2026-12-24T13:23:31+01:00")
check("touched lead lists team post", fb["https://facebook.com/groups/1/permalink/99"]["team_posted_for_you"] == ["2026-12-24T13:23:31+01:00"])
check("untouched lead stays empty", fb["https://facebook.com/groups/1/permalink/77"]["wrote_to_buyer_at"] is None)
check("own reply still wins", fb["https://example.org/x"]["wrote_to_buyer_at"] is not None)
check("missing file -> no touches", KC.team_touches(tempfile.mkdtemp()) == {})
print("%d ok, %d fail" % (ok, fail))
sys.exit(1 if fail else 0)

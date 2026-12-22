"""2026-12-22 gate audit fixes (owner): freshness classes, future dates, release age, platform rule over the owner switch,
honest scoreboard, radar wake. Synthetic data, temp files only."""
import json, os, sys, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_demand as KD, kino_contact_find as CF, kino_coordination as KC

ok = bad = 0
def t(name, cond):
    global ok, bad
    ok += bool(cond); bad += not cond
    print(("PASS " if cond else "FAIL ") + name)

now = 2_000_000_000.0
FL = KD._fresh_label
t("30 min = hot", FL({"posted": now - 1800}, now)[0] == "hot")
t("2 h = warm", FL({"posted": now - 7200}, now)[0] == "warm")
t("5 h unanswered = day", FL({"posted": now - 5 * 3600}, now)[0] == "day")
t("1 day in the future = no label (was hot)", FL({"posted": now + 86400}, now)[0] is None)
t("2 min ahead (clock skew) = hot", FL({"posted": now + 120}, now)[0] == "hot")
t("no date = no label", FL({}, now)[0] is None)

V = {"intent": "hire", "can_pay": "yes", "buyer": "person", "asks": True, "service": "site"}
C = {"genuine_buyer": True, "still_open": True, "contact_ok": True}
t("hot -> confirmed_hot", KD.classify(V, C, fresh="hot")[0] == "confirmed_hot")
t("warm -> confirmed_warm", KD.classify(V, C, fresh="warm")[0] == "confirmed_warm")
t("day -> confirmed_open (was warm)", KD.classify(V, C, fresh="day")[0] == "confirmed_open")
t("open board -> confirmed_open", KD.classify(V, C, fresh="open")[0] == "confirmed_open")
t("confirmed_open in CLASSES", "confirmed_open" in KD.CLASSES)

G = {"release": True, "partner_release": True, "off_board_with_email": True}
def lead(posted_ago, **kw):
    r = {"klass": "confirmed_hot", "found": now - 600, "posted": now - posted_ago, "channel": "email",
         "contact": "buyer@example.test", "where": "n8n", "url": "https://example.test/t/1",
         "reach": {"state": "contactable"}}
    r.update(kw); return r
t("fresh post, email printed -> released", (CF.releasable(lead(1800), now, G) or [None])[0] == "email")
t("found today but post 30 h old -> held", CF.releasable(lead(30 * 3600), now, G) is None)
t("post dated tomorrow -> held", CF.releasable(lead(-86400), now, G) is None)
t("no post date -> held", CF.releasable(lead(1800, posted=None), now, G) is None)
off = {"state": "discovered", "channel": "email", "detail": "x@shop.example.test"}
t("owner switch on, platform rules unknown -> allowed", (CF.releasable(lead(1800, channel="", contact="", reach=off), now, G) or [None])[0] == "email")
t("owner switch on, platform forbids -> held",
  CF.releasable(lead(1800, channel="", contact="", reach=dict(off, off_board_ok=False)), now, G) is None)
t("owner switch off -> held", CF.releasable(lead(1800, channel="", contact="", reach=off), now, dict(G, off_board_with_email=False)) is None)

L = {"a": {"src": "s", "klass": "confirmed_hot", "qualified": True}, "b": {"src": "s"}, "c": {"src": "s", "klass": "rejected"}}
S = KC.scoreboard(L, {})["s"]
t("scoreboard kept counts every row", S["kept"] == 3)
t("scoreboard judged only classed rows", S["judged"] == 2)
t("scoreboard on_agenda, no 'offered'", S["on_agenda"] == 1 and "offered" not in S)

d = tempfile.mkdtemp()
os.makedirs(os.path.join(d, "radar"))
def radar(urls):
    json.dump({"leads": [{"url": u, "text": "need a site"} for u in urls]}, open(os.path.join(d, "radar/leads-muse.json"), "w"))
sig, due = os.path.join(d, "sig.json"), os.path.join(d, "due.json")
KC.LOG = os.path.join(d, "c.log")
json.dump({"t": now - 60}, open(due, "w"))
radar(["u1"])
t("first look only remembers", KC.wake_radar(d, now, sig, due) is False)
t("same leads, new heartbeat -> no wake", KC.wake_radar(d, now, sig, due) is False)
radar(["u1", "u2"])
t("new lead -> woken", KC.wake_radar(d, now, sig, due) is True)
nt = json.load(open(due))["t"]
t("next run no sooner than 5 min after the last", abs(nt + KD.EVERY_S - (now - 60 + 300)) < 1)
json.dump({"t": now - 3600}, open(due, "w")); radar(["u3"])
t("already due -> left alone", KC.wake_radar(d, now, sig, due) is False and json.load(open(due))["t"] == now - 3600)
print("%d/%d" % (ok, ok + bad))
sys.exit(1 if bad else 0)

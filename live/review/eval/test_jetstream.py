"""test_jetstream.py - kino_jetstream offline (2026-12-19): synthetic messages, a fake embedding (hand-made vectors), a fake
hunt / handle / budget, temp store + stats + log. No network, no model call, no live store or lock touched, nothing sent."""
import heapq
import os
import random
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "robots"))
import numpy as np                 # noqa: E402
import kino_jetstream as KS        # noqa: E402
import kino_demand as KD           # noqa: E402
import kino_spend_guard as SG      # noqa: E402

T = tempfile.mkdtemp(prefix="jetstreamtest_")
KS.STORE = os.path.join(T, "kino_jetstream.json")
KS.STATS = os.path.join(T, "kino_jetstream_stats.json")
KS.SAMPLE = os.path.join(T, "kino_jetstream_sample.json")     # never the live sample
KS.LOG = os.path.join(T, "kino_jetstream.log")
KS.STOP = os.path.join(T, "jetstream.stop")
KS.OFF = os.path.join(T, "off.flag")
KD.LOG = os.path.join(T, "kino_demand.log")
NOW = time.time()
ok = fail = 0


def check(name, cond):
    global ok, fail
    print(("PASS " if cond else "FAIL ") + name)
    ok, fail = ok + bool(cond), fail + (not cond)


def msg(i, text, reply=False, op="create", coll="app.bsky.feed.post", age=30, created=None, lang="en"):
    r = {"text": text, "createdAt": created or time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(NOW - age)), "langs": [lang]}
    if reply:
        r["reply"] = {"root": {"uri": "at://x"}, "parent": {"uri": "at://x"}}
    return {"did": "did:plc:t%d" % i, "time_us": int((NOW - age + 1) * 1e6), "kind": "commit",
            "commit": {"operation": op, "collection": coll, "rkey": "r%d" % i, "cid": "c%d" % i, "record": r}}


# ---------------------------------------------------------------- 1. the stream -> top-level posts (structure only)
p = KS._post_of(msg(1, "Need someone to fix my shop website, will pay"))
check("a new top-level post is kept, with an at:// url and its language", p and p["url"] == "at://did:plc:t1/app.bsky.feed.post/r1"
      and p["lang"] == "en" and p["channel"] == "bsky_reply" and p["src"] == "demand_stream")
check("a reply is not a new request", KS._post_of(msg(2, "Need someone to fix my shop website, will pay", reply=True)) is None)
check("a delete / a like is skipped", KS._post_of(msg(3, "x" * 40, op="delete")) is None
      and KS._post_of(msg(4, "x" * 40, coll="app.bsky.feed.like")) is None)
check("a very short post is skipped", KS._post_of(msg(5, "hi")) is None)
f = KS._post_of(msg(6, "a post with a createdAt in the future", created="2099-01-01T00:00:00Z"))
check("a future createdAt never makes a post look fresher than it arrived", f and f["posted"] <= NOW + 2)
check("an account event is skipped", KS._post_of({"kind": "identity", "did": "did:plc:x"}) is None)

# ---------------------------------------------------------------- 2. the running threshold
rnd = random.Random(7)
S = [rnd.random() for _ in range(5000)]
th = KS._thr(S, 0.02)
check("threshold lets ~2% through", 0.97 < th < 0.99 and abs(sum(x >= th for x in S) / 5000.0 - 0.02) < 0.005)
check("no scores yet: nothing passes", KS._thr([], 0.02) == float("inf"))
check("few scores: the gate is looser (10%), never closed", KS._thr(S[:100], 0.02) <= sorted(S[:100])[90])

# ---------------------------------------------------------------- 3. the classifier (fake embedding: meaning = direction)
D = 16
E = np.eye(D, dtype=np.float32)


class FakeStatic(object):
    """'customer' texts point to axis 0, 'not customer' to axis 1, ordinary talk to axes 2+"""
    np = np

    def enc(self, texts):
        out = []
        for t in texts:
            h = random.Random(t).random
            v = np.array([h() * 0.2 for _ in range(D)], dtype=np.float32)
            if t.startswith("C:"):
                v += E[0]
            elif t.startswith("N:"):
                v += E[1]
            else:
                v += E[2 + int(h() * (D - 2))]
            out.append(v / np.linalg.norm(v))
        return np.array(out, dtype=np.float32)


KS.SEED_POS[:] = ["C: seed customer %d" % i for i in range(5)]
KS.SEED_NEG[:] = ["N: seed seller %d" % i for i in range(5)]
sc = KS.Scorer(FakeStatic(), None, store=KS.STORE, ask=lambda: None)
a = sc.s1(["C: please someone fix my site, paying", "N: I fix sites, DM me", "my cat is cute today"])
check("closeness scoring: a request above a seller and above ordinary talk", a[0] > a[1] and a[0] > a[2])
sc.add_bg(FakeStatic().enc(["ordinary %d" % i for i in range(1200)]))
sc.train()
b = sc.s1(["C: who can make my flyer, will pay", "N: flyers made cheap", "lunch was nice", "football tonight"])
check("trained classifier: a request scores high, the rest low", b[0] > 0.5 and max(b[1:]) < 0.5)
check("the background keeps vectors only, bounded", len(sc.bg_s) == 1200 and sc.BG_S >= 1200)
sc.learn(pos=["C: learned request"], neg=["N: learned seller"])
check("his judgements become examples (store, both sides)", sc.sizes == (6, 6)
      and len(KS._st().read(KS.STORE, default=dict)["learned"]["pos"]) == 1)
sc.learn(pos=["C: learned request"])
check("the same example is not learned twice", sc.sizes == (6, 6))
calls = []
sc2 = KS.Scorer(FakeStatic(), None, store=os.path.join(T, "s2.json"),
                ask=lambda: calls.append(1) or (["C: m%d" % i for i in range(20)], ["N: m%d" % i for i in range(20)]))
sc2.refresh_anchors(now=NOW)
check("his model's examples are asked once and used", calls == [1] and sc2.sizes == (25, 25))
sc2.refresh_anchors(now=NOW + 3600)
check("not asked again within a day", calls == [1])
sc3 = KS.Scorer(FakeStatic(), None, store=os.path.join(T, "s3.json"), ask=lambda: calls.append(2) or None)
sc3.refresh_anchors(now=NOW)
sc3.refresh_anchors(now=NOW + 600)
check("a failed ask retries in an hour, not every round", calls.count(2) == 1)

# ---------------------------------------------------------------- 4. forwarding to his judgement
KD._j = lambda store=None: {"seen": {"at://did:plc:seen/app.bsky.feed.post/r": NOW}}       # read-only fake of the hunt ledger


def cand(i, score, age, did=None):
    KS._N[0] += 1
    u = "at://%s/app.bsky.feed.post/r" % (did or "did:plc:c%d" % i)
    return (-score, KS._N[0], {"url": u, "did": did or "did:plc:c%d" % i, "posted": NOW - age, "text": "C: cand %d" % i,
                               "lang": "en", "s2": score, "who": "", "src": "demand_stream", "channel": "bsky_reply"})


def reset(items):
    del KS._PEND[:]
    for x in items:
        heapq.heappush(KS._PEND, x)


got = []


def hunt_ok(**kw):
    got.append(kw)
    P = kw["readers"][0][0]()
    return {"new": len(P), "maybe": 1, "qualified": 1, "acted": 1}


reset([cand(1, 0.9, 60), cand(2, 0.8, 60)])
r = KS.forward_once(now=NOW, hunt=hunt_ok, handle=lambda d: ("@h.test", ""), room=lambda n: (0, 1.0, 3.0))
check("no budget room: nothing forwarded, candidates wait", r.get("waiting_budget") == 2 and len(KS._PEND) == 2 and not got)
reset([cand(1, 0.9, 60), cand(2, 0.8, 60), cand(3, 0.99, 4 * 3600), cand(9, 0.95, 60, did="did:plc:seen")])
r = KS.forward_once(now=NOW, hunt=hunt_ok, handle=lambda d: ("@h.test", ""), room=lambda n: (12, None, None))
P = got[-1]["readers"][0][0]() if got else []
check("stale candidate (over 3 h) dropped, already-seen url not sent again", r.get("forwarded") == 2
      and sorted(p["did"] for p in P) == ["did:plc:c1", "did:plc:c2"])
check("sent to the same hunt, tagged stream, with handles", got and got[-1]["tag"] == "stream" and P[0]["who"] == "@h.test")
reset([cand(i, 0.5 + i / 100.0, 60) for i in range(20)])
got[:] = []
r = KS.forward_once(now=NOW, hunt=hunt_ok, handle=lambda d: ("", ""), room=lambda n: (5, None, None))
P = got[-1]["readers"][0][0]()
check("only as many as the budget allows, best first", len(P) == 5 and min(p["s2"] for p in P) >= 0.64 and len(KS._PEND) == 15)
check("no handle found: the did is the address", P[0]["who"].startswith("did:plc:"))
reset([cand(1, 0.9, 60), cand(2, 0.8, 60)])
r = KS.forward_once(now=NOW, hunt=lambda **kw: {"note": "scan refused"}, handle=lambda d: ("", ""), room=lambda n: (12, None, None))
check("scan refused (budget / model down): the posts go back and wait", r.get("forwarded") == 0 and len(KS._PEND) == 2)
reset([cand(1, 0.9, 7200), cand(2, 0.85, 30)])
got[:] = []
KS.forward_once(now=NOW, hunt=hunt_ok, handle=lambda d: ("", ""), room=lambda n: (1, None, None))
check("a fresh post beats a slightly better old one", got[-1]["readers"][0][0]()[0]["did"] == "did:plc:c2")

# ---------------------------------------------------------------- 5. pacing over the day (his demand share)
SG.cfg = lambda: {"ceilings": {"demand_usd_day": 3.0}}
SG._load = lambda: {}
SG._used = lambda L, k: 0.5
noon = time.mktime((2026, 12, 19, 12, 0, 0, 0, 0, 0)) - time.timezone
check("at noon with 0.50 USD used of 3.00: room to forward", KS._room(noon, own=0.5)[0] == KS.FORWARD_MAX)
SG._used = lambda L, k: 1.2
check("at noon, the stream itself spent 1.20: waits (stream keeps to 70% of the share, spread over the day)", KS._room(noon, own=1.2)[0] == 0)
SG._used = lambda L, k: 2.4
check("at noon, others spent the lane to 2.40 but the stream only 0.50: the stream still forwards", KS._room(noon, own=0.5)[0] == KS.FORWARD_MAX)
SG._used = lambda L, k: 3.0
check("the lane ceiling itself still stops it", KS._room(noon, own=0.1)[0] == 0)
SG._used = lambda L, k: 0.5
check("the stream books to the demand lane", SG.lane_of("kino_jetstream:_ask_anchors") == "demand")

# ---------------------------------------------------------------- 6. counters -> hourly stats
KS._bump("toplevel", 100)
KS._LANG["ja"] += 40
KS._LAT["score_s"].extend([1.0, 2.0])
KS._flush_stats()
d = KS._st().read(KS.STATS, default=dict)
h = list(d["hours"].values())[0]
check("hourly bucket: counts, languages, latency, live health", h["c"].get("toplevel") == 100 and h["lang"].get("ja") == 40
      and h["lat"]["score_s"] == [1.0, 2.0] and "live" in d)
KS._bump("toplevel", 5)
KS._flush_stats()
h = list(KS._st().read(KS.STATS, default=dict)["hours"].values())[-1]
check("flushes add up in the same hour", h["c"]["toplevel"] == 105)

# ---------------------------------------------------------------- 7. the hunt knows where a lead came from
import importlib                    # noqa: E402
KD2 = importlib.reload(KD)          # the real ledger reader back (the fake above was for forward_once only)
KD2.LOG = os.path.join(T, "kino_demand.log")
ST = os.path.join(T, "kino_demand.json")


def brain(system, user, model):
    n = user.count("POST ")
    if model == "haiku":
        return [{"i": k, "level": "pay", "seller": False} for k in range(1, n + 1)]
    return [{"i": k, "level": "pay", "buyer": "business", "unresolved": True, "service": "site_fix", "budget_eur": 0,
             "minutes": 60, "owner_needed": "", "why": "synthetic"} for k in range(1, n + 1)]


sp = KS._post_of(msg(11, "Need someone to fix my shop website menu today, will pay", age=120))
sp["who"] = "@shop.example"
R = KD2.hunt(now=NOW, readers=[(lambda: [dict(sp)], {"platform": "jetstream", "lang": "", "q": "jetstream"})], brain=brain,
             store=ST, to_income=lambda p, v, now: ("demand:x", "lead_act", 3.0), tag="stream")
L = KD2._j(ST).get("leads") or {}
check("a stream round is booked as stream, its lead says via stream", R.get("src") == "stream"
      and (L.get(sp["url"]) or {}).get("via") == "stream")
R2 = KD2.hunt(now=NOW + 60, readers=[lambda: [dict(sp)]], brain=brain, store=ST, to_income=lambda p, v, now: ("demand:y", "x", 1.0))
check("the search hunt meeting the same post later: no second lead, no second contact", R2.get("acted", 0) == 0
      and R2.get("new", 0) == 0)

# 12-19 (owner): a cheap help/pay guess that his careful read turned down never teaches the customer side
LD = {"a": {"scan": "pay", "klass": "noncommercial"}, "b": {"scan": "help", "klass": "uncertain"}, "c": {"scan": "pay", "klass": "confirmed_hot"},
      "d": {"scan": "help"}, "e": {"scan": "none"}, "f": {"scan": "pay", "klass": "rejected"}, "g": {"scan": "pay", "klass": "confirmed_warm"}}
PP = [{"url": k, "text": "T" + k} for k in "abcdefg"]
ep, en = KS.examples(PP, LD)
check("only CONFIRMED leads become customer examples; uncertain / unconfirmed teach nothing", ep == ["Tc", "Tg"] and en == ["Ta", "Te", "Tf"])
sc.learn(pos=["C: learned request", "C: confirmed one"])
pg = KS.purge_positives(KS.STORE, {"x": {"klass": "confirmed_warm", "text": "C: confirmed one"}, "y": {"klass": "uncertain", "text": "C: learned request"}})
check("purge keeps only learned customer examples that are confirmed leads",
      pg["kept"] == 1 and [x["text"] for x in KS._st().read(KS.STORE, default=dict)["learned"]["pos"]] == ["C: confirmed one"])

MP = os.path.join(T, "model.npz")
sc.lr_s = (sc.np.zeros(3, dtype=sc.np.float32), 0.5)
KS.save_model(sc, 0.7, MP)
z = sc.np.load(MP)
check("12-19: the live classifier + threshold are saved for validation", float(z["thr"][0]) == 0.7 and float(z["bs"][0]) == 0.5
      and float(z["min_fine"][0]) == KS.MIN_FINE)
print("\n%d passed, %d failed" % (ok, fail))
sys.exit(1 if fail else 0)

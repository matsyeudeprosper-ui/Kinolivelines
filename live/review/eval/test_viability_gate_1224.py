"""12-24 pre-dispatch viability gate (Dot + Kino, after a Freelancer request got 12 provider pairs, a fee letter and a deal
although its buyer can be reached only on the platform). Synthetic leads/profiles, temp stores, fake model, no send."""
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_match as M
import kino_demand as KD
import kino_brokerage as KB
tmp = tempfile.mkdtemp()
M.STORE = os.path.join(tmp, "never_live.json"); M.LOG = os.path.join(tmp, "m.log")
KB.LOG = os.path.join(tmp, "b.log")
ok = fail = 0


def check(name, cond):
    global ok, fail
    ok, fail = ok + bool(cond), fail + (not cond)
    print(("ok   " if cond else "FAIL ") + name)


now = 1_800_000_000.0
CTX = {"genuine_buyer": True, "still_open": True, "contact_ok": True, "open_to_paid": True}
PLATFORM = {"state": "unreachable", "off_board_ok": False, "channel": None,
            "why": "the job board keeps client contact on the platform"}
L = {
    "u:board": {"where": "web", "klass": "confirmed_open", "found": now, "posted": now, "ctx": CTX, "reach": dict(PLATFORM)},
    "u:open": {"where": "web", "klass": "confirmed_open", "found": now, "posted": now, "ctx": CTX,
               "reach": {"state": "unreachable", "why": "his reading was refused (budget)", "retry": True}},
}
KD._j = lambda _p: {"leads": L}


def dem(k, url, src="lead"):
    return {"id": k, "url": url, "side": "demand", "src": src, "state": "open", "privacy": "ok", "fresh": "open",
            "posted": now, "found": now, "fp": "fp" + k,
            "read": {"service": "malware cleanup for four sites", "sector": "web security", "remote": "yes", "country": ""}}


board, still, inbound = dem("b", "u:board"), dem("o", "u:open"), dem("i", "chat:someone", src="chat")

# 1. the original case: platform-only buyer, no permitted route -> parked, with the reason and the reopen condition
w = M.parked(board, None, L)
check("Freelancer-style request is parked", w.startswith("parked:") and "reopens" in w)
e = M.eligible(board, L, now)
check("eligible() says no for it (every caller: offers, asks, send gate)", e[0] is False and e[1].startswith("parked:"))
# 2. not parked: research still open, inbound / authorised buyers, suppliers
check("contact research not finished (off_board_ok unstated) -> not parked", M.parked(still, None, L) == "")
check("an inbound (authorised) buyer is never parked", M.parked(inbound, None, L) == "")
check("a supply profile is never parked", M.parked(dict(board, side="supply"), None, L) == "")
# 3. reopen by itself when a permitted route appears
L["u:board"]["reach"] = {"state": "discovered", "channel": "email", "detail": "buyer@example.test"}
check("a found route reopens it (no manual step)", M.parked(board, None, L) == "")
L["u:board"]["reach"] = dict(PLATFORM)

# 4. match_round: no new pairs; unsent pairs put aside; an offered pair untouched; all given back on reopen
S = os.path.join(tmp, "match.json")
sup = lambda k: {"id": k, "url": "supplier:%s.example" % k, "side": "supply", "src": "registry", "state": "open",
                 "privacy": "ok", "verified": True, "posted": now, "found": now, "fp": "f" + k,
                 "read": {"service": "wordpress security", "sector": "web security", "remote": "yes", "country": ""}}


def seed(dd):
    dd["profiles"].update(b=board, s1=sup("s1"), s2=sup("s2"), s3=sup("s3"))
    dd["matches"]["b~s1"] = {"id": "b~s1", "demand": "b", "supply": "s1", "fit": "good", "queued": True, "found": now}
    dd["matches"]["b~s2"] = {"id": "b~s2", "demand": "b", "supply": "s2", "fit": "strong", "queued": True, "found": now}
    dd["matches"]["b~s3"] = {"id": "b~s3", "demand": "b", "supply": "s3", "fit": "good", "offered": now, "sent": now,
                             "found": now}
M._mut(seed, S)
asked = []
M.match_round(now + 10, ask=lambda *a, **k: asked.append(a) or "", path=S)
d = M.load(S)
check("unsent pairs of the parked request are put aside (WPScaleUp/Shakib)",
      all((d["matches"][k].get("cancelled") or {}).get("parked") for k in ("b~s1", "b~s2")))
check("the already-sent pair is not rewritten", not d["matches"]["b~s3"].get("cancelled"))
check("no matching call for the parked request", not any("malware cleanup" in str(a) for a in asked))
L["u:board"]["reach"] = {"state": "discovered", "channel": "email", "detail": "buyer@example.test"}
M.match_round(now + 20, ask=lambda *a, **k: "", path=S)
d = M.load(S)
check("reopened -> the put-aside pairs are given back untouched",
      not d["matches"]["b~s1"].get("cancelled") and d["matches"]["b~s2"].get("queued"))
L["u:board"]["reach"] = dict(PLATFORM)

# 5. ask_round: no teammate research for a parked request
S2 = os.path.join(tmp, "ask.json")
M.outside_ok = lambda p: True
M._mut(lambda dd: dd["profiles"].update(b=dict(board)), S2)
sent = []
M.ask_round(now, S2, post=lambda *a, **k: sent.append(a) or True, leads=L, accepted=lambda mid: False)
check("ask_round sends no research for the parked request", not sent and not M.load(S2)["asks"])

# 6. deals: supplier 'yes' is not a buyer agreement; a held deal takes no step but void
DP = os.path.join(tmp, "deals.json")
G = os.path.join(tmp, "gates.json"); open(G, "w").write("{}")
r = KB.open_deal("L-b", "matchmaking", "coordination_fee", need="find a provider", supplier="s1.example", buyer="buyer x",
                 now=now, path=DP, gates=G, path_sup=os.path.join(tmp, "sup.json"))
D = KB.load(DP)["deals"]
did = next(iter(D)) if D else None
if did:
    KB.step(did, "provider_confirmed", evidence="their mail", what="free tomorrow", path=DP)
    st = KB.load(DP)["deals"][did]["status"]
    check("supplier confirmed -> status 'provider_confirmed', never plain 'confirmed'", st == "provider_confirmed")
    KB.hold(did, "buyer platform-only, no permitted route", "buyer agrees in writing on a permitted channel", path=DP, now=now)
    x = KB.step(did, "buyer_agreed", evidence="?", what="?", path=DP)
    check("held deal: buyer_agreed refused with the reason and the next condition", "on hold" in x and "next:" in x)
    check("held deal: unhold then the step works", KB.unhold(did, "buyer wrote on the platform", path=DP) == ""
          and KB.step(did, "buyer_agreed", evidence="msg", what="ok", path=DP) == "")
    KB.hold(did, "again", "x", path=DP)
    check("held deal can still be voided", KB.step(did, "void", why="parked: no route", path=DP) == "")
else:
    check("a deal could be opened in the temp book (%s)" % str(r)[:80], False)
print("%d ok, %d fail" % (ok, fail))
sys.exit(1 if fail else 0)

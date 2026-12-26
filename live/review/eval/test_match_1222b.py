"""kino_match owner 9 points (12-22 eve): revalidation before contact, capacity by quality + workload, no permanent skips,
research answers read back, reconcile of queued items, honest stage counts, and the REAL first-comment sending gate
(kino_friends.first) in many languages and currencies. Synthetic data, temp stores, fake models, nothing sent."""
import json, os, sys, tempfile, time, types
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
__import__("kino_source_registry").__dict__.update(STORE=__import__("os").path.join(__import__("tempfile").mkdtemp(), "sr.json"), LOG=__import__("os").path.join(__import__("tempfile").gettempdir(), "kino_sr_test.log"))   # 12-26: never the live source register
# 12-26 b: the real Bluesky record is research only (its own rules call automated replies spam; checked in
# sched_tests/test_source_registry_1226.py). This pipeline test exercises an approved reply lane, so its Bluesky is SYNTHETIC:
_SRm = __import__("kino_source_registry")
_SRm.SEED["bluesky"] = dict(_SRm.SEED["bluesky"], status="live", permissions=_SRm._p(**{k: "yes" for k in _SRm.PERMS}),
                            reason="SYNTHETIC test lane - not the platform's terms")

# a fake robot_warm: the gate's model check answers from a table, never a real call
_W = types.ModuleType("robot_warm")
_VERDICT = {}
def _ask_json(system, user, **kw):
    for k, v in _VERDICT.items():
        if k in user:
            return v
    return {"ok": True}
_W.ask_json = _ask_json
_W.ask_text = lambda *a, **k: ""
sys.modules["robot_warm"] = _W

import kino_match as M
M.STORE = os.path.join(tempfile.mkdtemp(), "never_live.json")   # 12-23: a call that forgets its path must never reach the live store
_oo = M.outside_ok   # 12-23: these tests cover OUTSIDE matching - an undecided request counts as outside here (test_route_1223 covers the route gate)
M.outside_ok = lambda p: _oo(p) or not (p or {}).get("route")
import kino_friends as KF
import kino_online as KO

ok = fail = 0
def check(name, cond):
    global ok, fail
    ok, fail = ok + bool(cond), fail + (not cond)
    print(("ok   " if cond else "FAIL ") + name)

tmp = tempfile.mkdtemp()
S = os.path.join(tmp, "m.json")
M.LOG = os.path.join(tmp, "m.log")
now = 1_800_000_000.0
FULL = {"contact_ok": True, "still_open": True, "genuine_buyer": True}
def lead(text, **kw):
    r = {"where": "bluesky", "who": "@a.test", "text": text, "posted": now - 3600, "found": now - 3500, "fresh": "hot",
         "lang": "en", "asks": True, "intent": "hire", "can_pay": "likely", "buyer": "person", "klass": "rejected",
         "klass_why": "nothing he sells fits"}
    r.update(kw)
    return r
leads = {
 "https://bsky.test/ok": lead("need a logo for my bakery", ctx=FULL),
 "https://bsky.test/old": lead("need a logo", posted=now - 9 * 86400, found=now - 9 * 86400, ctx=FULL),
 "https://bsky.test/solved": lead("need a logo (found one, thanks)", unresolved=False, ctx=FULL),
 "https://bsky.test/refused": lead("need a logo, no bots please", ctx=dict(FULL, contact_ok=False)),
 "https://bsky.test/free": lead("anyone help me fix my CV for free?", intent="free_help", can_pay="unknown", ctx=dict(FULL, open_to_paid=False)),
 "https://bsky.test/cv2": lead("can someone help me with my CV?", intent="free_help", can_pay="unknown", ctx=dict(FULL, open_to_paid=True)),
 "https://bsky.test/cv3": lead("can someone help me with my CV?", intent="free_help", can_pay="unknown", ctx=FULL),
 "https://bsky.test/nocheck": lead("need a bookkeeper in Leeds"),
 "https://bsky.test/seller": {"where": "bluesky", "who": "@s.test", "text": "logo designer, open for work", "posted": now - 7200,
                              "found": now - 7000, "fresh": "hot", "seller": True},
}
def prof(url, side="demand"):
    return {"id": M.pid(url), "url": url, "src": "lead", "side": side, "state": "open", "privacy": "ok", "who": leads[url]["who"],
            "where": "bluesky", "fresh": "hot", "text": leads[url]["text"], "read": {"service": "logo", "country": "GB"}}

# ---------------------------------------------------------------- pt 4: eligibility = the same checks as every lead
E = lambda u, side="demand": M.eligible(prof(u, side), leads, now, {})
check("eligible: open request, context all confirmed -> yes", E("https://bsky.test/ok")[0] is True)
check("eligible: expired -> no (final)", E("https://bsky.test/old") == (False, "expired"))
check("eligible: solved -> no", E("https://bsky.test/solved")[0] is False)
check("eligible: contact refused -> no", E("https://bsky.test/refused")[0] is False)
check("eligible: wants it free (his reading) -> no", E("https://bsky.test/free")[0] is False)
# 12-23 (owner): first contact != transaction - unknown budget, open to paid help -> a first conversation
check("eligible: budget unknown, open to paid help -> first contact yes", E("https://bsky.test/cv2") == (True, "budget unknown - clarify in the conversation"))
check("eligible: budget unknown, older check without the paid question -> his check first (None)", E("https://bsky.test/cv3")[0] is None)
check("eligible: checked by matchmaking, still unclear -> no (no endless rechecks)", M.eligible(dict(prof("https://bsky.test/cv3"), ctx_by="matchmaking"), dict(leads, **{"https://bsky.test/cv3": dict(leads["https://bsky.test/cv3"], ctx_by="matchmaking", ctx=dict(FULL, open_to_paid=None, still_open=None))}), now)[0] is False)
check("eligible: never context-checked -> his check first (None)", E("https://bsky.test/nocheck")[0] is None)
check("eligible: closed by a teammate's answer -> no", M.eligible(dict(prof("https://bsky.test/ok"), closed={"why": "canceled"}), leads, now)[0] is False)
check("eligible: gone from his records -> no", M.eligible(dict(prof("https://bsky.test/ok"), url="https://bsky.test/x"), leads, now)[0] is False)
check("eligible: registry supplier no longer verified -> no",
      M.eligible({"src": "registry", "url": "supplier:z", "side": "supply"}, leads, now, {"z": {"status": "candidate"}})[0] is False)

# ---------------------------------------------------------------- offers: revalidation, his context check, door recheck
def seed(matches, profiles):
    d = M._fix({})
    for p in profiles:
        d["profiles"][p["id"]] = p
    for m in matches:
        d["matches"][m["id"]] = m
    json.dump(d, open(S, "w", encoding="utf-8"))
sup = prof("https://bsky.test/seller", "supply")
cases = ["ok", "old", "free", "nocheck"]
seed([{"id": c, "demand": M.pid("https://bsky.test/" + c), "supply": sup["id"], "fit": "good", "approach": "customer",
       "found": now} for c in cases], [prof("https://bsky.test/" + c) for c in cases] + [sup])
got, ctx_seen = [], []
def to_income(p, v, t):
    got.append(p["url"]); return "demand:" + p["url"][-6:], "lead_act", 1.0
def brain(system, user, model="sonnet"):
    ctx_seen.append(user); return [{"i": 1, "genuine_buyer": True, "still_open": True, "contact_ok": True, "why": "real"}]
lv = json.loads(json.dumps(leads))
M.offer_round(now, S, leads=lv, to_income=to_income, opps={}, ctx_brain=brain, context=lambda r: {"replies": []}, suppliers={})
mt = M.load(S)["matches"]
check("offer: only the eligible request is offered", got == ["https://bsky.test/ok"])
check("offer: expired request skipped for good", mt["old"]["skip_final"] is True and "expired" in mt["old"]["skip"])
check("offer: free-help request skipped (not final - may change)", mt["free"]["skip_final"] is False)
check("offer: never-checked request -> his context check runs", len(ctx_seen) == 1 and lv["https://bsky.test/nocheck"]["ctx"]["still_open"] is True)
got.clear()
M.offer_round(now + M.DOOR_RECHECK_S + 1, S, leads=lv, to_income=to_income, opps={}, suppliers={})
check("offer: after his check confirms, the request comes back and is offered", got == ["https://bsky.test/nocheck"])

# no door today -> eligible again when a door appears (pt 3)
seed([{"id": "nd", "demand": M.pid("https://bsky.test/ok"), "supply": sup["id"], "fit": "good", "approach": "customer", "found": now}],
     [dict(prof("https://bsky.test/ok"), where="web"), dict(sup, where="web")])
nodoor = {u: dict(r, where="web") for u, r in leads.items()}
got.clear()
M.offer_round(now, S, leads=nodoor, to_income=to_income, opps={}, suppliers={})
m = M.load(S)["matches"]["nd"]
# 12-26: an unregistered "web" source now stops at the source register (unknown permission = no door) - still NOT final
check("no permitted door -> skipped, NOT forever", not got and m["skip_final"] is False
      and ("door" in m["skip"] or "source register" in m["skip"]))
M.offer_round(now + 60, S, leads=leads, to_income=to_income, opps={}, suppliers={})
check("rechecked only after the wait (no hammering)", not got)
M._mut(lambda d: d["profiles"][M.pid("https://bsky.test/ok")].update(where="bluesky"), S)
M.offer_round(now + M.DOOR_RECHECK_S + 5, S, leads=leads, to_income=to_income, opps={}, suppliers={})
check("a door appeared -> offered now, skip cleared", got == ["https://bsky.test/ok"] and not M.load(S)["matches"]["nd"].get("skip"))

# ---------------------------------------------------------------- pt 1 + 7: room by quality and workload; cancelled gives back
d = M._fix({})
for i in range(12):
    d["matches"]["m%d" % i] = {"id": "m%d" % i, "offered": now - 100, "agenda": "o%d" % i}
opps = {"o%d" % i: {"status": "lead_skip" if i < 6 else "applied"} for i in range(12)}
check("room: cancelled-before-contact offers give their place back", M.offer_room(d, now, opps) == M.OFFER_BASE - 6)
check("room: a strong match on a hot request gets more room", M.offer_room(d, now, opps, True) == M.OFFER_MAX - 6)
busy = {"w%d" % i: {"status": "lead_act", "extra": {"match": {}}} for i in range(M.WAIT_MAX)}
check("room: none while he has WAIT_MAX untouched match items (workload)", M.offer_room(d, now, busy, True) == 0)

# ---------------------------------------------------------------- pt 4: the sending gate revalidates (asked_url)
def seed_offered(url):
    p = prof(url)
    seed([{"id": "x", "demand": p["id"], "supply": sup["id"], "offered": now, "to": "customer"}], [p, sup])
seed_offered("https://bsky.test/ok")
check("asked_url: eligible customer offered -> may get a first comment", M.asked_url("https://bsky.test/ok", S, leads, now) == ("@a.test", "bluesky"))
seed_offered("https://bsky.test/free")
check("asked_url: free-help customer -> NOT treated as asked", M.asked_url("https://bsky.test/free", S, leads, now) is None)
seed_offered("https://bsky.test/nocheck")
check("asked_url: never context-checked -> NOT treated as asked", M.asked_url("https://bsky.test/nocheck", S, leads, now) is None)
check("is_match_customer still knows them (first-comment rules apply)", M.is_match_customer("https://bsky.test/nocheck", S))
M._mut(lambda d: d["matches"]["x"].update(cancelled={"t": now}), S)
seed_offered("https://bsky.test/ok"); M._mut(lambda d: d["matches"]["x"].update(cancelled={"t": now}), S)
check("asked_url: a cancelled offer is never revived", M.asked_url("https://bsky.test/ok", S, leads, now) is None)

# ---------------------------------------------------------------- pt 7: reconcile queued items
pf, pc = prof("https://bsky.test/free"), prof("https://bsky.test/ok")
seed([{"id": "a", "demand": pf["id"], "supply": sup["id"], "offered": now, "to": "customer", "channel": "bsky_reply", "agenda": "oa"},
      {"id": "b", "demand": pc["id"], "supply": sup["id"], "offered": now, "to": "provider", "channel": "bsky_reply", "agenda": "ob"},
      {"id": "c", "demand": pc["id"], "supply": sup["id"], "offered": now, "to": "customer", "channel": "bsky_reply", "agenda": "oc"},
      {"id": "d", "demand": pc["id"], "supply": sup["id"], "offered": now, "to": "customer", "channel": "bsky_reply", "agenda": "od"}],
     [pf, pc, sup])
cut = []
out = M.reconcile(now, S, opps={"oa": {"status": "lead_act"}, "ob": {"status": "lead_hold_match"}, "oc": {"status": "lead_act"},
                                "od": {"status": "lead_stale"}}, leads=leads, cancel=lambda xs: cut.extend(xs))
# 12-23 eve (owner: replace platform-specific restrictions): a public reply to a provider whose post invites it is allowed now
check("reconcile: ineligible customer cancelled, a provider's public reply kept", sorted(o for o, _ in cut) == ["oa"])
check("reconcile: an eligible queued item stays", "c" not in out)
check("reconcile: item closed before any message -> cancelled, not lost", "d" in out and M.load(S)["matches"]["d"]["cancelled"])
check("reconcile is idempotent", M.reconcile(now + 60, S, opps={"oa": {"status": "lead_skip"}, "ob": {"status": "lead_hold_match"},
      "oc": {"status": "lead_act"}, "od": {"status": "lead_stale"}}, leads=leads, cancel=lambda xs: cut.extend(xs)) == [] and len(cut) == 1)

# a queued item whose request was never context-checked: his check runs in reconcile, verdict next round
pn = prof("https://bsky.test/nocheck")
seed([{"id": "q", "demand": pn["id"], "supply": sup["id"], "offered": now, "to": "customer", "channel": "bsky_reply", "agenda": "oq"}], [pn, sup])
lv2 = json.loads(json.dumps(leads)); ctx_seen.clear()
def brain_no(system, user, model="sonnet"):
    ctx_seen.append(user); return [{"i": 1, "genuine_buyer": True, "still_open": False, "contact_ok": True, "why": "found someone"}]
r0 = M.reconcile(now, S, opps={"oq": {"status": "lead_act"}}, leads=lv2, cancel=lambda xs: cut.extend(xs), ctx_brain=brain_no,
                 context=lambda r: {"replies": []})
r1 = M.reconcile(now + 60, S, opps={"oq": {"status": "lead_act"}}, leads=lv2, cancel=lambda xs: cut.extend(xs))
check("reconcile: unchecked queued request -> checked, then cancelled when no longer open", r0 == [] and len(ctx_seen) == 1
      and r1 == ["q"] and cut[-1][0] == "oq")

# ---------------------------------------------------------------- pt 8: the research loop closes
pb = prof("https://bsky.test/ok")
seed([], [dict(pb, matched_at=now - 10), prof("https://bsky.test/free")])
M._mut(lambda d: d["asks"].update({"k1": {"t": now - 600, "to": "dot", "msg": "kino-1", "profile": pb["id"]},
                                   "k2": {"t": now - 600, "to": "muse", "msg": "kino-2", "profile": M.pid("https://bsky.test/free")}}), S)
found = [({"id": "dot-1", "from": "dot", "reply_to": "kino-1", "subject": "2 logo studios", "body": "Studio A https://studio-a.test/ (logo, UK, from 90 GBP)",
           "evidence": [{"url": "https://studio-a.test/"}]}, "k1"),
         ({"id": "muse-1", "from": "muse", "reply_to": "kino-2", "subject": "HOLD", "body": "the request was deleted", "evidence": []}, "k2")]
def read_answer(system, user):
    if "studio-a" in user:
        return {"request_open": "yes", "counterparts": [{"name": "Studio A", "website": "https://studio-a.test/", "services": "logo"},
                                                        {"name": "Made up", "website": "https://invented.test/"}], "next": "verify, then offer"}
    return {"request_open": "no", "counterparts": [], "next": "drop it"}
added = []
n = M.answers_round(now, S, ask=read_answer, found=found, add_supplier=lambda rec, by: added.append((rec["website"], by)))
dd = M.load(S)
check("answers: both answers read", n == 2 and dd["asks"]["k1"]["answered"] and dd["asks"]["k2"]["answered"])
check("answers: named provider -> his supplier registry (verified there first), from Dot", added == [("https://studio-a.test/", "dot")])
check("answers: a URL not in the answer is never used", all("invented" not in w for w, _ in added))
check("answers: the asking request is matched again", "matched_at" not in dd["profiles"][pb["id"]])
check("answers: 'no longer open' closes the request -> not eligible any more", dd["profiles"][M.pid("https://bsky.test/free")].get("closed")
      and M.eligible(dd["profiles"][M.pid("https://bsky.test/free")], leads, now)[0] is False)
check("answers: not read twice", M._answers.__name__ and M.answers_round(now + 60, S, ask=read_answer, found=[]) == 0)

# ---------------------------------------------------------------- pt 3: research asked again only when things changed
posts = []
def post(to, subj, body, lead_id, t):
    posts.append(to); return "kino-%d" % len(posts)
p1 = dict(prof("https://bsky.test/ok"), fp="f1", last_match={"n": 0}, read={"service": "logo", "country": "GB", "remote": "yes"})
seed([], [p1])
M.ask_round(now, S, post=post, leads=leads)
k = len(posts)
M.ask_round(now + M.ASK_DEDUP_S + 10, S, post=post, leads=leads)
check("research: nothing changed -> not asked again", len(posts) == k == 1)
M._mut(lambda d: d["profiles"][p1["id"]].update(fp="f2"), S)
M._mut(lambda d: d["asks"].clear(), S)
M.ask_round(now + M.ASK_DEDUP_S + 20, S, post=post, leads=leads)
check("research: new words in the request -> asked again", len(posts) == 2)
M._mut(lambda d: (d["profiles"][p1["id"]].update(fp="f3"), d["asks"].clear()), S)
M.ask_round(now + 3 * M.ASK_DEDUP_S, S, post=post, leads=leads)
check("research: at most ASK_TRIES times", len(posts) == M.ASK_TRIES)

# ---------------------------------------------------------------- pt 9: stages counted apart
pc = prof("https://bsky.test/ok")
seed([{"id": "s1", "demand": pc["id"], "supply": sup["id"], "offered": now, "to": "customer", "agenda": "o1", "found": now},
      {"id": "s2", "demand": pc["id"], "supply": sup["id"], "offered": now, "to": "customer", "agenda": "o2", "found": now},
      {"id": "s3", "demand": pc["id"], "supply": sup["id"], "offered": now, "to": "customer", "agenda": "o3", "found": now},
      {"id": "s4", "demand": pc["id"], "supply": sup["id"], "found": now}], [pc, sup])
lr = dict(leads, **{"https://bsky.test/ok": dict(leads["https://bsky.test/ok"], answered=now + 500)})
M.track(now + 600, S, opps={"o1": {"status": "lead_act"}, "o2": {"status": "lead_skip"}, "o3": {"status": "lead_act"}}, deals={},
        met={"https://bsky.test/ok": {"t": now + 100}}, leads=lr)
sb = M.scoreboard(S, now + 600)
check("stages: comment under the post counts as SENT", M.load(S)["matches"]["s1"].get("sent") == now + 100)
check("stages: their answer after it counts as REPLIED", sb["replied"] >= 1)
check("stages: found / sent / deals / revenue all separate keys", all(k in sb for k in ("matches_found", "queued", "cancelled",
      "sent", "replied", "deals_confirmed", "settled", "revenue_received", "research_answered")))
check("stages: nothing confirmed, no revenue invented", sb["deals_confirmed"] == 0 and sb["revenue_received"] == {})

# ---------------------------------------------------------------- pt 6: the REAL sending gate, every language and currency
bad = {
    "Je peux vous aider, 40 € la coupe": "amount",
    "Puedo ayudarte por 30 EUR": "amount",
    "Posso ajudar, R$ 50": "amount",
    "मैं मदद कर सकता हूँ, ₹500 में": "amount",
    "お手伝いできます。¥3000です": "amount",
    "I take only 10% commission": "amount",
    "Ich kann helfen: 25 CHF": "amount",
    "Check kinoverseai.com": "link",
    "see www.example.test": "link",
    "write to me at hello@shop.test": "email",
    "my friend @baker.test does this": "tags",
    "call +44 20 7946 0958": "phone",
}
for t, why in bad.items():
    r = KF.match_comment_bad(t, "@a.test")
    check("gate blocks (%s): %s" % (why, t[:30]), r is not None)
_VERDICT.update({"gratuit": {"ok": False, "why": "free offer"}, "by Friday": {"ok": False, "why": "a date promise"},
                 "Kommission": {"ok": False, "why": "commission"}})
for t in ("Je peux le faire gratuitement", "I'll have it done by Friday guaranteed", "Keine Kommission, versprochen"):
    check("gate: model reads a promise / fee in any language: %s" % t[:28], KF.match_comment_bad(t, "@a.test") is not None)
check("gate: a plain 'I can help, contact me if interested' passes",
      KF.match_comment_bad("I know someone who can help with this - message me if you're interested!", "@a.test") is None)
check("gate: tagging the person himself is fine", KF.match_comment_bad("@a.test I can help with that, DM me if interested", "@a.test") is None)
_W.ask_json = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("quota"))
check("gate: model unavailable -> NOT sent (fail closed)", KF.match_comment_bad("I can help, DM me", "@a.test") is not None)
_W.ask_json = _ask_json

# and through first() itself, with temp stores
KF.STORE = os.path.join(tmp, "friends.json")
KO._load = lambda: {"people": {}}
seed_offered("https://bsky.test/ok")
_orig_mc = M.is_match_customer
M.is_match_customer = lambda url, path=None: _orig_mc(url, S)
_orig_sb = M.send_block
M.send_block = lambda url=None, addr=None, now_=None, path=None, leads_=None, bound=False: _orig_sb(url, addr, now, S, leads, bound=bound)
KF._demand = lambda url: ("@a.test", "bluesky")
r1 = KF.first("@a.test", "bluesky", "https://bsky.test/ok", "Je peux vous aider - 40 € tout compris")
r2 = KF.first("@a.test", "bluesky", "https://bsky.test/ok", "I can help with that - message me if you're interested")
check("first(): match customer + price -> not sent, with the reason", r1 and r1.startswith("not sent") and "amount" in r1)
check("first(): match customer + plain offer of help -> goes", r2 is None)

r3 = KF.first("@a.test", "bluesky", "https://bsky.test/free", "I can help with that - message me if you're interested")
seed_offered("https://bsky.test/free")
r3 = KF.first("@a.test", "bluesky", "https://bsky.test/free", "I can help with that - message me if you're interested")
check("first(): ineligible match customer (free help) -> not sent, says why", r3 and "not eligible" in r3)

M.send_block = _orig_sb
# ---------------------------------------------------------------- night pt 2: the EMAIL gate uses the same check
pe = dict(prof("https://bsky.test/free"))
seed([{"id": "e", "demand": pe["id"], "supply": sup["id"], "offered": now, "to": "customer", "channel": "email",
       "contact": "client@shop.test"}], [pe, sup])
check("send_block(email): ineligible customer's address -> blocked", "not eligible" in M.send_block(addr="client@shop.test", now=now, path=S, leads=leads))
check("send_block(email): an address with no matchmaking offer -> not concerned", M.send_block(addr="other@x.test", now=now, path=S, leads=leads) == "")
pe = dict(prof("https://bsky.test/ok"))
seed([{"id": "e", "demand": pe["id"], "supply": sup["id"], "offered": now, "to": "customer", "channel": "email",
       "contact": "client@shop.test"}], [pe, sup])
check("send_block(email): eligible -> may go", M.send_block(addr="client@shop.test", now=now, path=S, leads=leads) == "")
M._mut(lambda d: d["matches"]["e"].update(cancelled={"t": now, "why": "x"}), S)
check("send_block(email): cancelled offer -> blocked", "cancelled" in M.send_block(addr="client@shop.test", now=now, path=S, leads=leads))
M._mut(lambda d: d["matches"]["e"].update(replied=now), S)
check("send_block: once they answered him it is a conversation -> not concerned", M.send_block(addr="client@shop.test", now=now, path=S, leads=leads) == "")
import kino_mail as KM
_o = M.send_block
M.send_block = lambda url=None, addr=None, **k: "the demand side is not eligible now (expired)" if addr == "client@shop.test" else ""
check("kino_mail.outside_guard (every email path) refuses it", KM.outside_guard("client@shop.test", "hi", "hello").startswith("NOT SENT - matchmaking"))
check("kino_mail.outside_guard lets other mail through", KM.outside_guard("other@x.test", "hi", "hello") == "")
M.send_block = _o

# ---------------------------------------------------------------- night pt 1: weak matches re-judged, not grandfathered
pc, pf = prof("https://bsky.test/ok"), prof("https://bsky.test/free")
seed([{"id": "w1", "demand": pc["id"], "supply": sup["id"], "fit": "strong", "found": now},
      {"id": "w2", "demand": pf["id"], "supply": sup["id"], "fit": "good", "offered": now, "agenda": "ow2", "to": "customer"},
      {"id": "w3", "demand": pf["id"], "supply": sup["id"], "fit": "good", "offered": now, "agenda": "ow3", "to": "customer", "sent": now},
      {"id": "g1", "demand": pc["id"], "supply": sup["id"], "fit": "good", "found": now, "evidence": {"capability": "her portfolio: logos"}}],
     [dict(pc, matched_at=now), dict(pf, matched_at=now), dict(sup, matched_at=now)])
cut2 = []
ids = M.requalify(now, S, opps={"ow2": {"status": "lead_act"}, "ow3": {"status": "applied"}}, cancel=lambda xs: cut2.extend(xs))
dd = M.load(S)
check("requalify: unsent matches without capability evidence retired", sorted(ids) == ["w1", "w2"] and "w1" in dd["retired"])
check("requalify: their queued agenda item cancelled", [o for o, _ in cut2] == ["ow2"])
check("requalify: a match already sent is kept for tracking, an evidenced one stays", "w3" in dd["matches"] and "g1" in dd["matches"])
check("requalify: both sides matched again under today's rules", "matched_at" not in dd["profiles"][pc["id"]] and "matched_at" not in dd["profiles"][sup["id"]])
check("requalify is idempotent", M.requalify(now + 60, S, opps={}, cancel=lambda xs: cut2.extend(xs)) == [])

# ---------------------------------------------------------------- night pt 3: research both ways - customers FOR a provider
ps = dict(sup, last_match={"n": 0})
seed([], [ps])
M._mut(lambda d: d["asks"].update({"k3": {"t": now, "to": "muse", "msg": "kino-3", "profile": ps["id"]}}), S)
fm = [({"id": "muse-3", "from": "muse", "reply_to": "kino-3", "subject": "2 people asking for a logo",
        "body": "https://bsky.test/need-logo-1 'anyone design logos? paying' (12-22) ; https://bsky.test/need-logo-2", "evidence": []}, "k3")]
def read_cust(system, user):
    return {"request_open": "yes", "counterparts": [
        {"name": "@n1.test", "website": "https://bsky.test/need-logo-1", "request": "anyone design logos? paying", "posted": "2026-12-22"},
        {"name": "@n2.test", "website": "https://bsky.test/need-logo-2", "request": ""},
        {"name": "@n3.test", "website": "https://bsky.test/invented", "request": "x"}], "next": "check them"}
M.answers_round(now, S, ask=read_cust, found=fm, add_supplier=lambda rec, by: added.append(("WRONG", by)))
fl = json.load(open(S + ".found.json", encoding="utf-8"))["leads"]
check("research for a provider: customers found -> his lead intake file", [x["source_url"] for x in fl] == ["https://bsky.test/need-logo-1"])
check("research for a provider: customers are NOT put in the supplier registry", not any(w == "WRONG" for w, _ in added))
check("research for a provider: request text + teammate + provider kept", fl[0]["exact_request"] and fl[0]["by"] == "muse" and fl[0]["for_provider"] == ps["url"])
import kino_partner_leads as KPL
pp = KPL.to_post(fl[0]["by"], fl[0], get=lambda *a, **k: None)
check("lead intake reads it like a teammate's radar (then his own reading + context check)", pp and pp["src"] == "radar_muse"
      and pp["url"].endswith("need-logo-1") and "anyone design logos" in pp["text"])
check("answers loop: the provider's ask is marked answered", M.load(S)["asks"]["k3"].get("answered"))

# ---------------------------------------------------------------- 12-22 night: retired matches still meet the send gate
pf2 = prof("https://bsky.test/free")
seed([], [pf2, sup])
M._mut(lambda d: d.setdefault("retired", {}).update({"r1": {"id": "r1", "demand": pf2["id"], "supply": sup["id"], "offered": now,
       "to": "customer", "channel": "email", "contact": "old@shop.test", "retired": {"t": now}}}), S)
check("retired match: its draft email is blocked at the gate", "retired" in M.send_block(addr="old@shop.test", now=now, path=S, leads=leads))
check("retired match: its draft comment is blocked at the gate", "retired" in M.send_block(url="https://bsky.test/free", now=now, path=S, leads=leads))
check("retired match: still counts as a matchmaking customer (first-comment rules)", M.is_match_customer("https://bsky.test/free", S))

# ---------------------------------------------------------------- 12-22 night: woken by arrivals, not by the clock only
runs = []
fake_run = lambda now_, path=None: runs.append(now_) or {}
for f in (S + ".wake.json",):
    if os.path.exists(f): os.remove(f)
w1 = M.wake(now, S, run=fake_run)
check("wake: first look runs a round", w1 and len(runs) == 1)
M._mut(lambda d: [p_.update(state="read") for p_ in d["profiles"].values()], S)
w0a = M.wake(now + 60, S, run=fake_run); w0 = M.wake(now + 120, S, run=fake_run)
check("wake: nothing new, no backlog, before the floor -> stays asleep", w0a == w0 == "" and len(runs) == 1)
M._mut(lambda d: d["profiles"].update({"pz": dict(prof("https://bsky.test/ok"), id="pz", state="unread")}), S)
w2 = M.wake(now + 180, S, run=fake_run)
check("wake: a new profile arrived -> round at once", w2.startswith("new:") and "profiles" in w2 and len(runs) == 2)
w3 = M.wake(now + 240, S, run=fake_run)
check("wake: unread backlog waits the backlog pace (5 min), not the 15-min floor", w3 == "")
w4 = M.wake(now + 180 + M.WAKE_BACKLOG_S, S, run=fake_run)
check("wake: backlog -> round after 5 min", w4.startswith("backlog"))

# ---------------------------------------------------------------- 12-22 night: its own protected allocation
import kino_spend_guard as G
check("spend: matchmaking calls are their own part of the demand lane", G.lane_of("kino_match:_ask") == "demand" and G.demand_part("kino_match:_ask") == "match"
      and G.demand_part("kino_match:_ctx_brain") == "match" and G.demand_part("kino_demand:_ask") == "hunt")
check("spend: the match part has its own ceiling", ("demand_match_usd_day", 12.0) in G._applies("demand", "plan", "match")
      and not any(k == "demand_match_usd_day" for k, _ in G._applies("demand", "plan", "hunt")))
import importlib.util as _iu
_sp = _iu.spec_from_file_location("robot_warm_real", os.path.join(os.path.dirname(M.__file__), "robot_warm.py"))
RW = _iu.module_from_spec(_sp); _sp.loader.exec_module(RW)
_h = list(RW._HIST)
t_ = time.time()
RW._HIST[:] = [(t_, True, False, "work")] * RW.BG_MAX_PER_HOUR
check("hour: other work filling the hour cannot block matchmaking", RW._budget_ok("kino_match_calls.log"))
RW._HIST[:] = [(t_, True, False, "match")] * RW.BG_MATCH_RESERVE
check("hour: matchmaking stops at its own slice", not RW._budget_ok("kino_match_calls.log"))
check("hour: and its calls are not counted against hunt/work", RW._n_work(t_) == 0)
RW._HIST[:] = _h

print("\n%d ok, %d failed" % (ok, fail))
sys.exit(1 if fail else 0)

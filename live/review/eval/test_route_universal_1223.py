"""test_route_universal_1223.py - 2026-12-23 evening (owner: "Communication must be channel-independent ... a universal
contact-routing system based on verified, appropriate channels and actual team capabilities"). The router picks the
fastest open verified channel; closed channels say why; one business = one conversation across channels and duplicate
records; an opt-out on any channel stops all; verification keeps every printed channel and never a guessed one; teammate
answers are read even under the budget pause. Synthetic data, temp stores, no model, no web, never the live books."""
import os, sys, tempfile, inspect
ROB = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "robots")
sys.path.insert(0, ROB)
import kino_source_check as SC
import kino_suppliers as KS
import kino_route as KR
import kino_match as M
import kino_dispatch as DP
import kino_agenda as KA

tmp = tempfile.mkdtemp()
M.STORE = os.path.join(tmp, "never_live_match.json")
M.LOG = os.path.join(tmp, "m.log")
KS.STORE = os.path.join(tmp, "never_live_sup.json")
KS.LOG = os.path.join(tmp, "s.log")

ok = fail = 0
def check(name, cond):
    global ok, fail
    ok, fail = ok + bool(cond), fail + (not cond)
    print(("ok   " if cond else "FAIL ") + name)

now = 1_800_000_000.0
INV = {"ok": True, "quote": "send us your request"}

# 1. the router: fastest open channel, closed ones say why
KR.TEAM_OPEN = {}
p = {"id": "s1", "src": "registry", "url": "supplier:salon.test", "approach": INV,
     "contact": {"channel": "form", "detail": "", "url": "https://salon.test/contact"},
     "contacts": [{"channel": "email", "detail": "hello@salon.test", "url": "https://salon.test/contact", "invites": INV},
                  {"channel": "phone", "detail": "+33 1 00 00 00 01", "url": "https://salon.test/", "invites": INV}]}
b = KR.best(p)
check("best: email is chosen over a form nobody can send", b and b[0] == "email" and b[1] == "hello@salon.test")
miss = dict(KR.missing(p))
check("missing: phone is closed (no send path)", "phone" in miss)
q = dict(p, contacts=[])
# 12-23 night (owner: "Approved ... contact-form sending"): a form is now his own channel (kino_form)
bq = KR.best(q)
check("only a form -> Kino sends it himself now (form channel, the form url)", bq and bq[0] == "form" and "salon.test/contact" in bq[1])
check("a form that failed before is skipped (owner pt 2: the next channel)",
      KR.best(dict(q, route_failed={"form": {"why": "captcha", "contact": bq[1]}})) is None)
KR.TEAM_OPEN = {}
r = dict(p, contact={"channel": "facebook_page", "url": "https://www.facebook.com/salontest", "detail": ""}, contacts=[])
check("fb page closed while no teammate declares it", KR.best(r) is None)
KR.TEAM_OPEN = {"facebook_page_message": ["mate"]}
b = KR.best(r)
check("fb page open once a teammate's document declares it", b and b[0] == "fb_page")
KR.TEAM_OPEN = {}
check("can= overrides who sends (door() passes fb_page_open)", KR.best(r, can=lambda ch: "team") is not None)

# 2. invitation per channel, opt-out on ANY channel stops all
s = dict(p, approach={"ok": False}, contacts=[{"channel": "email", "detail": "hello@salon.test", "invites": {"ok": False}}])
check("no invitation anywhere -> no door", KR.best(s) is None)
s2 = dict(p, approach={"ok": False}, contacts=[{"channel": "email", "detail": "hello@salon.test", "invites": INV}])
check("an invitation on that channel itself is enough", KR.best(s2) and KR.best(s2)[0] == "email")
opted = lambda a: a == "33100000001"[-9:] or a == "100000001"
check("opt-out on their phone blocks the email too (one business)", KR.best(p, opted=lambda a: a == "100000001") is None)
check("opt-out recorded on the address blocks it", KR.best(p, opted=lambda a: a == "hello@salon.test") is None)

# 3. one business = one conversation (duplicate records, other channels)
dup = {"id": "s2", "src": "registry", "url": "supplier:salon-bis.test", "approach": INV,
       "contact": {"channel": "email", "detail": "HELLO@salon.test"}}
check("two records sharing an address are the same business", KR.same_business(p, dup))
other = {"id": "s3", "src": "registry", "url": "supplier:else.test", "contact": {"channel": "email", "detail": "a@else.test"}}
check("different business is not the same", not KR.same_business(p, other))
P = {"s1": p, "s2": dup, "s3": other}
ms = {"m1": {"id": "m1", "demand": "d1", "supply": "s1", "to": "provider", "offered": now, "channel": "email"}}
check("history finds the offer made through the duplicate record", [h["match"] for h in KR.history(ms, P, dup, "d1")] == ["m1"])
check("history for another request is separate", KR.history(ms, P, dup, "d2") == [])
check("history of an unrelated business is empty", KR.history(ms, P, other) == [])
ms["m1"]["cancelled"] = {"t": now}
check("a cancelled offer is marked so", KR.history(ms, P, dup, "d1")[0]["cancelled"])
check("found line says how he found them (registry)", "public pages" in KR.found_line(p, {}, "facebook"))

# 4. verification: every printed channel, each checked; a phone not on the page is dropped
page = ("Salon Test - send us your request. Tel 01 00 00 00 01. WhatsApp 06 11 22 33 44. hello@salon.test")
def fetch(u):
    return {"status": "ok", "text": page, "final": u, "facts": {"contacts": SC.page_contacts("<a href='mailto:hello@salon.test'>m</a>", "")}}
def ask(sys_, user):
    return {"exists": True, "name": "Salon Test", "services": ["coiffure"], "coverage": ["Paris"],
            "contact": {"channel": "email", "detail": "hello@salon.test", "url": "https://salon.test/"},
            "contacts": [{"channel": "phone", "detail": "01 00 00 00 01", "url": "https://salon.test/", "invites": INV},
                         {"channel": "whatsapp", "detail": "06 11 22 33 44", "invites": {"ok": True, "quote": "words not on page"}},
                         {"channel": "phone", "detail": "01 99 99 99 99", "invites": INV},
                         {"channel": "email", "detail": "guess@salon.test", "invites": INV},
                         {"channel": "telepathy", "detail": "x"}],
            "approach": {"ok": True, "quote": "send us your request", "why": "invites customers"}}
res = KS.verify_one({"website": "https://salon.test/", "claims": {}}, ask, fetch=fetch)
cs = res.get("contacts") or []
chs = [(c["channel"], c["detail"]) for c in cs]
check("verify: printed phone kept", ("phone", "01 00 00 00 01") in chs)
check("verify: phone not on the page dropped", not any(d == "01 99 99 99 99" for _, d in chs))
check("verify: a guessed email dropped", not any(d == "guess@salon.test" for _, d in chs))
check("verify: unknown channel dropped", not any(c == "telepathy" for c, _ in chs))
wa = [c for c in cs if c["channel"] == "whatsapp"]
check("verify: an invitation whose words are not on a page is not trusted", wa and wa[0]["invites"]["ok"] is False)
check("verify: the main contact is not repeated in the list", ("email", "hello@salon.test") not in chs)
check("verify prompt asks for every channel", "every OTHER way of contact" in KS.VERIFY_SYS)
check("verify prompt: a booking/quote page invites a customer's request", "a booking or quote page counts" in KS.VERIFY_SYS)

# 5. door() goes through the router; the platform lists are gone
M._opted = lambda a: False
M.FB_PAGE_OPEN = False
check("door: registry email via the router", (M.door(p) or [None])[0] == "email")
M.FB_PAGE_OPEN = True
check("door: fb page via the router when the route is open", (M.door(r) or [None])[0] == "fb_page")
M.FB_PAGE_OPEN = False
check("door: fb page closed when the route is closed", M.door(r) is None)
src = inspect.getsource(M)
check("no 'public pitch to a stranger provider' block left", "public pitch to a stranger provider (not allowed)" not in src)
check("dispatcher reach: any open door, not email only", 'dr[0] == "email") or provider_key' not in inspect.getsource(DP))
check("intake carries every verified channel", '"contacts": s.get("contacts") or []' in src)

# 6. budget pause still reads teammates' answers (12-23: six answers waited 9 h)
rb = inspect.getsource(M._round_bg)
pause = rb.split("BACKGROUND MODEL PAUSE")[1] if "BACKGROUND MODEL PAUSE" in rb else rb
check("paused branch reads answers", "answers_round(now, path, ask)" in pause.split("else:")[0])

# 7. a public reply to a provider: nothing about the customer in public
a = {"channel": "bsky_reply", "url": "https://bsky.test/p", "match": {"role": "provider", "other": "a customer", "why": "fit",
     "earn": "fee"}}
t = KA._apply_next(a)
check("agenda: public reply to a provider carries no customer detail", "NOTHING about the customer" in t and "skeet" in t)
a["match"]["role"] = "customer"
check("agenda: the customer side keeps its own wording", "NOTHING about the customer" not in KA._apply_next(a))

# 8. a teammate's contact check: every channel the answer names for THAT business becomes one claim (12-23 live: 0 read)
S = os.path.join(tmp, "m.json")
def seedask(d):
    d["asks"]["door|salon.test"] = {"t": now, "to": "mate", "msg": "kino-1", "profile": "", "door": "salon.test",
                                   "website": "https://salon.test/"}
M._mut(seedask, S)
msg = {"from": "mate", "reply_to": "kino-1", "type": "research_result", "subject": "Salon Test contacts",
       "body": "Their contact page https://salon.test/contact prints hello@salon.test and phone 01 00 00 00 01."}
def read_ans(sys_, user):
    return {"request_open": "unknown", "counterparts": [], "next": "x",
            "channels": [{"channel": "email", "detail": "hello@salon.test", "url": "https://salon.test/contact"},
                         {"channel": "phone", "detail": "01 00 00 00 01", "url": "https://salon.test/contact"},
                         {"channel": "email", "detail": "invented@salon.test", "url": ""}]}
added = []
M.answers_round(now, S, ask=read_ans, found=[(msg, "door|salon.test")], add_supplier=lambda rec, by: added.append(rec))
check("door answer: one claim with the channels the answer carries", len(added) == 1 and
      [c["detail"] for c in added[0]["contacts"]] == ["hello@salon.test", "01 00 00 00 01"])
check("door answer: a channel not in the answer is never used", not any("invented" in c["detail"] for c in added[0]["contacts"]))
check("answer prompt asks for the business's channels", '"channels"' in M.ANSWER_SYS)
d = {"suppliers": {}}
KS.STORE = os.path.join(tmp, "sup.json")
KS.add({"name": "Salon Test", "website": "https://salon.test/", "contact": added[0]["contact"],
        "contacts": added[0]["contacts"]}, by="mate", now=now)
sx = list(KS.load()["suppliers"].values())[0]
check("claim keeps the channel list", len(sx["claims"]["mate"].get("contacts") or []) == 2)
KS.add({"name": "Salon Test", "website": "https://salon.test/", "contact": added[0]["contact"],
        "contacts": added[0]["contacts"][:1]}, by="mate", now=now + 5)
check("a changed channel list asks for a new look at source", bool(list(KS.load()["suppliers"].values())[0].get("recheck")))
seen = []
KS.verify_one(sx, lambda a, b: None, fetch=lambda u: seen.append(u) or {"status": "down"})
check("verification fetches the pages the claimed channels name", "https://salon.test/contact" in seen)

rs = inspect.getsource(KS.round_)
check("hot provider checks on the live registry always use the protected lane, whoever passes ask",
      "if ask_live is None and path is None:" in rs and "ask_live = _sup_ask_live" in rs)

print("%d ok, %d failed" % (ok, fail))
sys.exit(1 if fail else 0)

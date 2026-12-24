"""test_form_1223.py - 2026-12-23 night (owner: "Approved. Implement autonomous contact-form sending for Kino immediately,
through appropriate public business enquiry forms" + 7 points). Synthetic pages (kino_form.RUN, no browser), a fake model,
temp stores, never the live books, never the web.
Covers: the form hand's stops (CAPTCHA, login, no form, a field he has no true value for, his message missing, a foreign
email), a submitted form = applied once (never twice, one per business host), a refused form -> route_failed -> the match
goes back and the next channel is chosen; customer form doors; marketplace identities; the urgent spend lane; the
embedding admission gate (one slot, urgent first, a late answer still cached)."""
import os, sys, tempfile, json, threading, time
ROB = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "robots")
sys.path.insert(0, ROB)
tmp = tempfile.mkdtemp()
import kino_form as F
F.LOG = os.path.join(tmp, "f.log")
F.EVID = os.path.join(tmp, "ev")
F.HOST_MEMO = os.path.join(tmp, "hosts.json")
KEEP_MEMO = False
import kino_route as KR
import kino_match as M
M.STORE = os.path.join(tmp, "never_live_match.json")
M.LOG = os.path.join(tmp, "m.log")
import kino_work as KW
import kino_spend_guard as SG
import kino_agenda as KA

ok = fail = 0
def check(name, cond):
    global ok, fail
    ok, fail = ok + bool(cond), fail + (not cond)
    print(("ok   " if cond else "FAIL ") + name)

MSG = "Hello, I am Kino, an AI assistant at Kinoverse. A customer near you needs a haircut this week - can you take it?"
FORM = {"title": "Contact", "url": "https://salon.test/contact", "challenge": False,
        "forms": [{"i": 0, "password": False, "fields": [
            {"f": 1, "label": "Name", "type": "text", "required": True},
            {"f": 2, "label": "Email", "type": "email", "required": True},
            {"f": 3, "label": "Message", "type": "textarea", "required": True},
            {"f": 4, "label": "I agree to the privacy policy", "type": "checkbox", "required": True}]}]}
calls = []
def run(page, after="Thank you, we will get back to you"):
    def r(phase, payload):
        calls.append(phase)
        if phase == "scan":
            return page
        return {"url_before": payload["url"], "url_after": payload["url"] + "?sent=1", "form_still": False,
                "after_text": after, "shot": ""}
    return r
def plan(fill=None, cannot=""):
    def a(system, user):
        if system is F.CHECK_SYS:
            u = json.loads(user)
            return {"sent": "Thank you" in str(u.get("page_text_now")), "why": "a thank-you page"}
        return {"form": 0, "cannot": cannot, "fill": fill if fill is not None else [
            {"f": 1, "value": "Kino"}, {"f": 2, "value": "kino@kinoverseai.com"}, {"f": 3, "value": MSG}, {"f": 4, "check": True}]}
    return a
F._public = lambda u: True
_memo0 = F._host_memo
def _memo(host=None, val=None):
    if val is None and not KEEP_MEMO:
        return {}
    return _memo0(host, val)
F._host_memo = _memo

# 1. the form hand
F.RUN = run(FORM)
r = F.send("https://salon.test/contact", MSG, ask=plan())
check("a plain enquiry form: filled, submitted, confirmed", r["ok"] and r.get("submitted") and calls == ["scan", "fill"])
calls[:] = []
F.RUN = run(dict(FORM, challenge=True))
r = F.send("https://salon.test/contact", MSG, ask=plan())
check("a CAPTCHA -> stop, never filled", not r["ok"] and r.get("stop") == "captcha" and calls == ["scan"] and not r.get("submitted"))
calls[:] = []
F.RUN = run(dict(FORM, forms=[dict(FORM["forms"][0], password=True)]))
r = F.send("https://salon.test/contact", MSG, ask=plan())
check("only a login form -> stop", r.get("stop") == "no_form" and calls == ["scan"])
F.RUN = run(dict(FORM, forms=[]))
check("no form -> stop", F.send("https://salon.test/contact", MSG, ask=plan()).get("stop") == "no_form")
F.RUN = run(FORM)
calls[:] = []
r = F.send("https://salon.test/contact", MSG, ask=plan(cannot="a required phone number"))
check("a required field he has no true value for -> stop, nothing filled", r.get("stop") == "cannot" and calls == ["scan"])
calls[:] = []
r = F.send("https://salon.test/contact", MSG, ask=plan(fill=[{"f": 1, "value": "Kino"}, {"f": 3, "value": "Hi"}]))
check("his message not in the plan -> not sent", r.get("stop") == "plan" and calls == ["scan"])
r = F.send("https://salon.test/contact", MSG, ask=plan(fill=[{"f": 2, "value": "someone@else.test"}, {"f": 3, "value": MSG}]))
check("an email field with someone else's address -> not sent", r.get("stop") == "plan")
F.RUN = run(FORM, after="Please fill in all required fields")
r = F.send("https://salon.test/contact", MSG, ask=plan())
check("submitted but no confirmation -> unsure, still counted as submitted (never sent twice)", not r["ok"] and r.get("submitted"))
check("a too short message -> not sent", F.send("https://salon.test/contact", "hi", ask=plan()).get("ok") is False)
check("the plan rules name the marketplace / platform form case", "marketplace" in F.PLAN_SYS and "platform itself" in F.PLAN_SYS)
check("log lines never carry his words", MSG[:30] not in open(F.LOG, encoding="utf-8").read())

# 2. the action: applied once, one per business, refused -> next channel
def opp(oid="demand:x1", st="lead_act", contact="https://salon.test/contact", mid="m1"):
    return {"id": oid, "status": st, "extra": {"channel": "form", "contact": contact, "match": {"match": mid}}}
O = {"demand:x1": opp()}
KW.__dict__.setdefault("_", None)
import kino_sales
kino_sales.opted_out = lambda a: "optout.test" in str(a)
sent = []
def sender(ok_=True, submitted=True, stop=None, retry=False):
    def s(url, text, subject=""):
        sent.append(url)
        return {"ok": ok_, "submitted": submitted, "why": "thanks page" if ok_ else "captcha", "stop": stop, "retry": retry,
                "evidence": ""}
    return s
fails = []
out = KW.contactform_action({"id": "demand:x1", "text": MSG}, opps=O, sender=sender(), failed=lambda *a: fails.append(a), now=1000.0)
check("sent -> item applied with the form record", O["demand:x1"]["status"] == "applied"
      and O["demand:x1"]["extra"]["form_sent"]["host"] == "salon.test" and "sent through their form" in out)
out = KW.contactform_action({"id": "demand:x1", "text": MSG}, opps=O, sender=sender(), now=1001.0)
check("a second try on the same item -> refused, nothing sent", len(sent) == 1 and "already wrote" in out)
O["demand:x2"] = opp("demand:x2", contact="https://www.salon.test/devis")
out = KW.contactform_action({"id": "demand:x2", "text": MSG}, opps=O, sender=sender(), now=2000.0)
check("another item, the same business form host -> refused (one first enquiry per business)", len(sent) == 1 and "already wrote" in out)
O["demand:x3"] = opp("demand:x3", contact="https://other.test/contact", mid="m3")
out = KW.contactform_action({"id": "demand:x3", "text": MSG}, opps=O, sender=sender(ok_=False, submitted=False, stop="captcha"),
                            failed=lambda *a: fails.append(a), now=3000.0)
check("a refused form -> route_failed called with the match, item closed", fails and fails[-1][0] == "m3"
      and fails[-1][1] == "form" and O["demand:x3"]["status"] == "lead_skip")
O["demand:x4"] = opp("demand:x4", contact="https://retry.test/contact", mid="m4")
n = len(fails)
out = KW.contactform_action({"id": "demand:x4", "text": MSG}, opps=O, sender=sender(ok_=False, submitted=False, retry=True),
                            failed=lambda *a: fails.append(a), now=3000.0)
check("a passing error (page down) -> stays open, no failure recorded", O["demand:x4"]["status"] == "lead_act" and len(fails) == n)
# 12-24 final remediation (PG Concept): a review hold is not a failed door - no route_failed, the item stays open
O["demand:x6"] = opp("demand:x6", contact="https://held.test/contact", mid="m6")
n = len(fails)
out = KW.contactform_action({"id": "demand:x6", "text": MSG}, opps=O,
                            sender=lambda u, t, subject="": {"ok": False, "why": "NOT SENT YET - REVIEW: already wrote 49 h ago", "held": True},
                            failed=lambda *a: fails.append(a), now=3000.0)
check("a review hold -> no route_failed, item stays lead_act, the review words come back",
      len(fails) == n and O["demand:x6"]["status"] == "lead_act" and "REVIEW" in out)
O["demand:x5"] = opp("demand:x5", contact="https://optout.test/contact")
out = KW.contactform_action({"id": "demand:x5", "text": MSG}, opps=O, sender=sender(), now=3000.0)
check("an opted-out business -> nothing sent", "asked not to be written" in out and O["demand:x5"]["status"] == "lead_act")
O["demand:e"] = {"id": "demand:e", "status": "lead_act", "extra": {"channel": "email", "contact": "a@b.test"}}
check("contactform on an email item -> refused", "only for an item" in KW.contactform_action({"id": "demand:e", "text": MSG}, opps=O,
                                                                                          sender=sender()))
check("contactform is a third-party action (authority + voice gates)", KW.ON_BEHALF.get("contactform") == "contact"
      and "contactform" in KW.VOICED and "contactform" not in KW.TEST_SAFE)

# 3. route_failed -> the match goes back, the next channel is picked, never after a message went out
INV = {"ok": True, "quote": "send us your request"}
prof = {"id": "s1", "src": "registry", "url": "supplier:salon.test", "side": "supply", "approach": INV,
        "contact": {"channel": "form", "detail": "", "url": "https://salon.test/contact"},
        "contacts": [{"channel": "form", "detail": "", "url": "https://salon.test/contact", "invites": INV},
                     {"channel": "email", "detail": "hello@salon.test", "url": "https://salon.test/", "invites": INV}]}
M._mut(lambda d: (d["profiles"].update({"s1": prof, "d1": {"id": "d1", "side": "demand", "src": "lead", "url": "u"}}),
                  d["matches"].update({"m1": {"id": "m1", "demand": "d1", "supply": "s1", "offered": 10, "to": "provider",
                                              "channel": "form", "agenda": "demand:x"},
                                       "m2": {"id": "m2", "demand": "d1", "supply": "s1", "offered": 10, "to": "provider",
                                              "channel": "form", "sent": 11}})))
b0 = KR.best(prof, can=lambda ch: "kino")
check("form-only order: the form first while it works (email also open here)", b0 is not None)
check("route_failed re-opens a match nothing reached", M.route_failed("m1", "form", "https://salon.test/contact", "captcha", 100.0, M.STORE))
d = M.load(M.STORE)
check("... it is waiting for the offer round again, the failure kept on the business",
      not d["matches"]["m1"]["offered"] and d["profiles"]["s1"]["route_failed"]["form"]["why"] == "captcha")
b1 = KR.best(d["profiles"]["s1"], can=lambda ch: "kino")
check("... and the next permitted channel is email", b1 and b1[0] == "email")
check("a match that already reached them is never re-routed (one conversation)",
      not M.route_failed("m2", "form", "x", "captcha", 100.0, M.STORE))

# 4. customer form doors
import kino_contact_find as CF
CF.immediate = lambda r: None
lead = {"url": "https://buyer.test/post", "where": "web", "reach": {"state": "discovered", "channel": "form",
        "detail": "https://buyer.test/contact", "off_board_ok": True}}
p = {"id": "d9", "src": "lead", "url": lead["url"]}
dr = M.door(p, {lead["url"]: lead})
check("a customer's own enquiry form found by his research is a door", dr and dr[0] == "form" and dr[1] == "https://buyer.test/contact")
check("... not when the site's rules were not read as allowing it", M.door(p, {lead["url"]: dict(lead, reach=dict(
    lead["reach"], off_board_ok=None))}) is None)
check("... not once it failed", M.door(dict(p, route_failed={"form": {"why": "captcha"}}), {lead["url"]: lead}) is None)
check("an apply link is never a door (a job application is not an enquiry)", M.door(p, {lead["url"]: dict(lead, reach=dict(
    lead["reach"], channel="apply_link"))}) is None)

# 5. agenda words: form channel -> contactform instruction, provider side without customer details
a = {"id": "demand:x1", "channel": "form", "contact": "https://salon.test/contact", "service": "intermediary",
     "match": {"role": "provider", "other": "a haircut (Paris)", "why": "fits", "earn": "fee"}}
t = KA._apply_next(a)
check("agenda: a provider form item says contactform with id, no customer detail", t.startswith("apply now: contactform")
      and "demand:x1" in t and "NOTHING that identifies the customer" in t and "reply stop" in t)
t2 = KA._apply_next({"id": "demand:y", "channel": "form", "contact": "https://b.test/c", "url": "https://b.test/post"})
check("agenda: a customer form item says contactform", t2.startswith("apply now: contactform") and "https://b.test/post" in t2)

# 6. marketplace identities (owner pt 3)
a1 = {"url": "supplier:planity.com/salon-a-paris", "contacts": [{"channel": "email", "detail": "help@planity.com"},
      {"channel": "form", "url": "https://www.planity.com/contact"}]}
a2 = {"url": "supplier:planity.com/salon-b-lyon", "contacts": [{"channel": "email", "detail": "help@planity.com"}]}
i1, i2 = KR.identities(a1), KR.identities(a2)
check("two salons on one marketplace are two businesses", not (i1 & i2) and "site:planity.com/salon-a-paris" in i1)
check("the marketplace's own address / form identifies nobody", not any("planity.com" in x and not x.startswith("site:")
                                                                       for x in i1 | i2))
own = {"url": "supplier:salon.test", "contacts": [{"channel": "email", "detail": "hello@salon.test"}]}
check("a business's own site: its host and its own address still identify it",
      {"site:salon.test", "email:hello@salon.test"} <= KR.identities(own))
import kino_suppliers as KS
KS.STORE = os.path.join(tmp, "never_live_sup.json")
KS.LOG = os.path.join(tmp, "s.log")
KS.add({"name": "Zen Market", "website": "https://zen.test/"}, by="muse", now=1.0, path=KS.STORE)
KS.add({"name": "Salon Rose", "website": "https://zen.test/salon-rose", "contact": {"channel": "form"}}, by="muse", now=2.0, path=KS.STORE)
KS.add({"name": "Barber Bleu", "website": "https://zen.test/barber-bleu", "contact": {"channel": "email"}}, by="muse", now=3.0, path=KS.STORE)
sup = json.load(open(KS.STORE, encoding="utf-8"))["suppliers"]
check("salon pages on a marketplace whose home is known become their own records (no recheck flapping)",
      len(sup) == 3 and not any(v.get("recheck") for v in sup.values()))

# the bo.zenaba.fr case: one page, a partner file with two entries on it (two contacts) - re-read once, then never again
for k in range(6):
    KS.add({"name": "Salon Rose", "website": "https://zen.test/salon-rose",
            "contact": {"channel": "form" if k % 2 else "email"}}, by="muse", now=10.0 + k, path=KS.STORE)
r_ = json.load(open(KS.STORE, encoding="utf-8"))["suppliers"]["zen.test/salon-rose"]
check("alternating claims on one page: one re-read for the new contact, not one per ingest", r_.get("recheck") == 10.0)

# 12-23 night: a bot-check wall (HTTP 403) is said plainly, and the site is not opened again for every item
F.RUN = run(dict(FORM, forms=[], status=403)); calls.clear(); KEEP_MEMO = True
if os.path.exists(F.HOST_MEMO): os.remove(F.HOST_MEMO)
_w1 = F.send("https://walled.example/contact", MSG, ask=plan())
_w2 = F.send("https://walled.example/other", MSG, ask=plan())
check("a bot-check wall -> stop, named as a wall", _w1.get("stop") == "captcha" and "bot-check" in _w1["why"])
check("the same site again is not opened (one look per site)", calls.count("scan") == 1 and _w2.get("stop") == "captcha")
KEEP_MEMO = False

# 7. urgent spend lane (owner pt 5)
check("teammate decision -> leads share", SG.lane_of("kino_coordination:_ask_urgent") == "leads")
check("background coordination stays on its small share", SG.lane_of("kino_coordination:_ask") == "demand")
check("the form hand -> leads share", SG.lane_of("kino_form:_ask") == "leads")
import kino_coordination as KC
check("the full round decides with the urgent ask", "_ask_urgent if ask is _ask else ask" in open(KC.__file__, encoding="utf-8").read())

# 8. embedding admission gate (owner pt 4)
import kino_recall as R
R.SLOT_DIR = os.path.join(tmp, "slots")
R.DB = os.path.join(tmp, "never_live_embed.sqlite")       # never the live cache
R._calm = lambda: None
served = []
import urllib.request
class Resp:
    def __init__(s, body): s.b = body
    def read(s): return s.b
def slow_urlopen(rq, timeout=0):
    n = len(json.loads(rq.data)["input"])
    time.sleep(0.8)
    served.append(n)
    return Resp(json.dumps({"embeddings": [[0.1, 0.2]] * n}).encode())
urllib.request.urlopen = slow_urlopen
E = R._ollama(["a"], 5)
check("one text answered through the gate", E == [[0.1, 0.2]] and not os.listdir(R.SLOT_DIR))
res = {}
def bg():
    try:
        res["bg"] = R._ollama(["b"], 0.3)
    except Exception as e:
        res["bg"] = str(e)
hold = R._take_slot(time.time() + 1, True)
th = threading.Thread(target=bg); th.start(); th.join()
check("a background caller that cannot get the slot in its budget sends NOTHING", "not sent" in str(res["bg"]) and served == [1])
os.remove(hold)
open(os.path.join(R.SLOT_DIR, "u_1_1"), "w").close()
t0 = time.time()
s_ = R._take_slot(time.time() + 0.6, False)
check("background steps back while an urgent caller waits", s_ is None and time.time() - t0 >= 0.5)
os.remove(os.path.join(R.SLOT_DIR, "u_1_1"))
R.URGENT.on = True
s_ = R._take_slot(time.time() + 0.6, R._urgent())
R.URGENT.on = False
check("an urgent caller gets the slot", s_ is not None)
os.remove(s_)
try:
    R._ollama(["late"], 0.3, keys=["k_late"])
    late = "answered"
except Exception as e:
    late = str(e)
time.sleep(1.0)
check("a caller that leaves does not abandon the computation (kept for the cache), slot freed after",
      "kept for the cache" in late and served[-1] == 1 and not [n for n in os.listdir(R.SLOT_DIR) if n.startswith("slot")])

import sqlite3
row = sqlite3.connect(R.DB).execute("SELECT k FROM v WHERE k='k_late'").fetchone()
check("... and its vectors are in the cache for the next caller", row is not None)

print("%d ok, %d failed" % (ok, fail))

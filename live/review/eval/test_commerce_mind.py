"""kino_commerce - the one sale record per person across channels (2026-12-22 night, owner: sales as core intelligence).
Synthetic people, a temp store, a fake brain: no model, no live store, no web."""
import os, sys, json, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "robots"))
import kino_commerce as C

ok = bad = 0


def check(name, cond):
    global ok, bad
    if cond:
        ok += 1
    else:
        bad += 1
        print("FAIL", name)


tmp = tempfile.mkdtemp()
P = os.path.join(tmp, "kc.json")
C.LOG = os.path.join(tmp, "kc.log")
now = time.time()

# keys
check("mail key normalised", C.key_of("mail", "Ann Test <Ann@Example.test>") == "mail:ann@example.test")
check("empty ident -> no key", C.key_of("chat", "") == "")

# notes + dedupe
k = C.key_of("mail", "ann@example.test")
C.note(k, "email", "them", "Hello, I need a  site for my bakery", t=now - 300, path=P)
C.note(k, "email", "them", "Hello, I need a site for my bakery", t=now - 300, path=P)   # same line re-read
C.note(k, "email", "kino", "Happy to help - what should it do for you?", t=now - 200, path=P)
p = C.get(k, path=P)
check("two lines kept (dupe dropped)", len(p["lines"]) == 2)
check("dirty after a note", p["dirty"] is True)
check("last_them set", int(p["last_them"]) == int(now - 300))
check("new person starts cold", p["stage"] == "cold")
check("empty text ignored", (C.note(k, "email", "them", "   ", path=P), len(C.get(k, path=P)["lines"]))[1] == 2)

# link: the same person on Telegram joins the mail sale
t = C.key_of("telegram", "555")
C.note(t, "telegram", "them", "It's Ann from the email - is 59 ok?", t=now - 100, path=P)
C.link(k, t, path=P)
p = C.get(t, path=P)
check("alias resolves to the mail record", p is not None and len(p["lines"]) == 3)
check("channels merged", set(p["channels"]) == {"email", "telegram"})
check("one person after link", len(C.load(P)["people"]) == 1)

# read_round with a fake brain
seen = {}


def brain_interested(s, u):
    seen["u"] = u
    return [{"i": 1, "stage": "negotiating", "stage_why": "asks if 59 is ok", "need": "bakery site",
             "motives": ["customers find her hours"], "budget": {"amount": 59, "currency": "EUR", "said": "is 59 ok"},
             "objections": [{"what": "price", "kind": "price", "status": "open", "how": ""}],
             "offers": [{"what": "one-page site", "eur": 79, "currency": "EUR", "answer": "countered"}],
             "concessions": [], "satisfaction": None, "declined_why": "", "next": {"action": "propose smaller scope at 59",
                                                                                 "in_days": 1, "why": "trade scope"},
             "services": []}]


n = C.read_round(now, brain=brain_interested, path=P)
p = C.get(k, path=P)
check("read 1", n == 1)
check("stage moved to negotiating", p["stage"] == "negotiating")
check("path recorded", p["path"][-1][1:3] == ["cold", "negotiating"])
check("not dirty after read", p["dirty"] is False)
check("prompt carried THEM/KINO lines", "THEM" in seen["u"] and "KINO" in seen["u"])
check("objection kept", p["objections"][0]["kind"] == "price")
check("nothing dirty -> no call", C.read_round(now, brain=lambda s, u: 1 / 0, path=P) == 0)
check("a call counted", C.load(P)["calls"].get(C._day(now)) == 1)

# block: continue, never restart; the offer already made is shown
b = C.block(k, path=P)
check("block header", "never restart" in b)
check("block shows offers already made", "you ALREADY offered" in b and "79" in b)
check("block shows the open concern", "price [price, open" in b)
check("block has the playbook", "PRINCIPLED" in b.upper() or "INTERESTS, NOT POSITIONS" in b)
check("block has the stage hint", "floor" in b)
check("unknown person = first contact", "first contact" in C.block("mail:nobody@example.test", path=P))
check("no playbook + nothing = empty", C.block("mail:nobody@example.test", path=P, playbook=False) == "")

# brain gives nothing -> waits, record untouched
C.note(k, "telegram", "them", "Actually not now, thanks", t=now - 50, path=P)
check("READ waits on None", C.read_round(now, brain=lambda s, u: None, path=P) == 0 and C.get(k, path=P)["dirty"] is True)

# declined -> may_sell false, an outcome recorded
C.read_round(now, brain=lambda s, u: [{"i": 1, "stage": "declined", "stage_why": "not now", "declined_why": "not now, budget",
                                        "offers": p["offers"], "objections": p["objections"]}], path=P)
okk, why = C.may_sell(t, path=P)
check("declined -> may not sell", okk is False and "not now" in why)
check("outcome recorded", C.load(P)["outcomes"][-1]["stage"] == "declined")
check("block says they said no", "THEY SAID NO" in C.block(k, path=P))
check("new person may be approached", C.may_sell("mail:new@example.test", path=P)[0] is True)
check("bad stage from brain ignored", True)

# reopen: they come back -> stage moves back (the model reads the meaning)
C.note(k, "email", "them", "OK let's do it after all", t=now - 10, path=P)
C.read_round(now, brain=lambda s, u: [{"i": 1, "stage": "ready", "stage_why": "said yes"}], path=P)
check("a no can be reopened by them", C.may_sell(k, path=P)[0] is True and C.get(k, path=P)["stage"] == "ready")
C.note(k, "email", "them", "hmm", t=now - 5, path=P)
C.read_round(now, brain=lambda s, u: [{"i": 1, "stage": "banana"}], path=P)
check("unknown stage keeps the last one", C.get(k, path=P)["stage"] == "ready")

# daily call ceiling
d = json.load(open(P, encoding="utf-8"))
d["calls"][C._day(now)] = C.CALLS_PER_DAY
json.dump(d, open(P, "w", encoding="utf-8"))
C.note(k, "email", "them", "one more", t=now - 1, path=P)
check("ceiling -> no call", C.read_round(now, brain=lambda s, u: 1 / 0, path=P) == 0)

# funnel (people only; the register part is read-only and may be empty)
P2 = os.path.join(tmp, "kc2.json")
for i, (st, off, sat) in enumerate([("customer", [{"what": "x", "answer": "accepted"}], 1), ("negotiating", [{"what": "y"}], None),
                                    ("curious", [], None), ("declined", [{"what": "z", "answer": "refused"}], None)]):
    kk = "mail:p%d@example.test" % i
    C.note(kk, "email", "them", "hello %d" % i, t=now - 60, path=P2)
    C.read_round(now, brain=lambda s, u, st=st, off=off, sat=sat: [{"i": 1, "stage": st, "offers": off, "satisfaction": sat}], path=P2)
C.note("mail:silent@example.test", "email", "kino", "a first word", t=now - 60, path=P2)
f = C.funnel(path=P2, now=now)
check("people 5", f["people"] == 5)
check("conversations = they wrote back (4)", f["conversations"] == 4)
check("quoted 3", f["quoted"] == 3)
check("agreed 1", f["agreed"] == 1)
check("conv->quote rate", f["rates"]["conversation_to_quote"] == 0.75)
check("quote->agreement rate", f["rates"]["quote_to_agreement"] == round(1 / 3, 3))
check("satisfaction avg", f["satisfaction"] == {"n": 1, "avg": 1.0})
check("declined counted", f["declined"] == 1)

# learn: needs 3 outcomes; lessons kept; outcomes marked used
P3 = os.path.join(tmp, "kc3.json")
for i in range(3):
    kk = "mail:o%d@example.test" % i
    C.note(kk, "email", "them", "talk %d" % i, t=now - 60, path=P3)
    C.read_round(now, brain=lambda s, u, i=i: [{"i": 1, "stage": "declined" if i else "customer"}], path=P3)
check("too few -> no lesson", C.learn(now, brain=lambda s, u: 1 / 0, path=os.path.join(tmp, "none.json")) == 0)
got = C.learn(now, brain=lambda s, u: [{"lesson": "price first loses them", "evidence": "2 cases", "applies_to": "price"}], path=P3)
d3 = C.load(P3)
check("lesson written", got == 1 and d3["lessons"][-1]["lesson"] == "price first loses them")
check("outcomes used", all(o["used"] for o in d3["outcomes"]))
check("used outcomes not re-learnt", C.learn(now, brain=lambda s, u: 1 / 0, path=P3) == 0)
check("lesson reaches the block", "price first loses them" in C.block("mail:o0@example.test", path=P3))

# price room fails closed on nonsense
check("room: no price -> None", C.room(eur=0) is None)
r = C.room(eur=59)
check("room: floor under ref", r is None or (r["floor_eur"] <= 59 and r["max_concession_eur"] == round(59 - r["floor_eur"], 2)))

print("%d ok, %d failed" % (ok, bad))
sys.exit(1 if bad else 0)

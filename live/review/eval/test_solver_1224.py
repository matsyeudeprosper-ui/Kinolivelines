"""12-24 watch (ChatGPT: "hot early step retries 4 times with no progress"): three loop bugs in kino_match.
Synthetic data, temp stores, no model."""
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_match as M
M.STORE = os.path.join(tempfile.mkdtemp(), "never_live.json")
tmp = tempfile.mkdtemp()
M.LOG = os.path.join(tmp, "m.log"); M.CALLS_LOG = os.path.join(tmp, "calls.log"); M.FAST = os.path.join(tmp, "fast.json")
ok = fail = 0
def check(name, cond):
    global ok, fail
    ok, fail = ok + bool(cond), fail + (not cond)
    print(("ok   " if cond else "FAIL ") + name)

S = os.path.join(tmp, "m.json")
now = 1_800_000_000.0
U = "https://bsky.test/need-editor"
def lead(ctx):
    return {"where": "bluesky", "who": "@a.test", "text": "Need a video editor for my channel, paid", "posted": now - 1200,
            "found": now - 1100, "fresh": "hot", "lang": "en", "klass": "rejected", "asks": True, "intent": "hire",
            "can_pay": "likely", "buyer": "business", "ctx": ctx, "ctx_by": "matchmaking"}
L = {U: lead({"genuine_buyer": True, "still_open": True, "contact_ok": None, "open_to_paid": None})}
M.intake(now, leads=L, suppliers={}, path=S)
k = M.pid(U)
M._mut(lambda d: d["profiles"][k].update(state="open", privacy="ok", route={"route": "external"}), S)
p = M.load(S)["profiles"][k]

# --- C: contact_ok not stated on a genuine open request is not a silent no
r = M.eligible(p, L, now)
check("C: genuine + open + contact_ok unstated -> first contact allowed", r[0] is True and "contact not stated" in r[1])
L2 = {U: lead({"genuine_buyer": True, "still_open": True, "contact_ok": False, "open_to_paid": None})}
check("C: an explicit 'contact not welcome' stays a no", M.eligible(p, L2, now)[0] is False)
L3 = {U: lead({"genuine_buyer": None, "still_open": True, "contact_ok": None, "open_to_paid": None})}
check("C: buyer unclear too -> still not contacted", M.eligible(p, L3, now)[0] is False)
L4 = {U: lead({"genuine_buyer": True, "still_open": True, "contact_ok": None, "open_to_paid": False})}
check("C: wants it free -> no", M.eligible(p, L4, now)[0] is False)

# --- A: an idle wake does not push the due time further
step = M.next_action(M.load(S)["profiles"][k], M.load(S), now).get("contact")
M._mut(lambda d: d["profiles"][k].update(next={"contact": {"step": step, "since": now - 600, "tries": 2,
                                                            "due": now + 100}}), S)
M.note_next(S, now + 30, set(), "contact")
x = (M.load(S)["profiles"][k].get("next") or {}).get("contact") or {}
if step:
    check("A: not worked this pass -> due time stands (was pushed +240 s every wake)", x.get("due") == now + 100
          and x.get("tries") == 2)
    M.note_next(S, now + 200, {k}, "contact")
    x = (M.load(S)["profiles"][k].get("next") or {}).get("contact") or {}
    check("A: worked this pass -> one more try, new due later", x.get("tries") == 3 and x.get("due") > now + 200)
else:
    check("A: fixture reaches the early step (got %r)" % step, False)

# --- B: a parked match (non-final skip) does not count as 'a provider in play'
src = open(M.__file__, encoding="utf-8").read()
check("B: early round ignores matches parked with a non-final skip", 'and not m.get("skip") and m.get("demand") == p["id"]' in src)

print("\n%d ok, %d failed" % (ok, fail))
sys.exit(1 if fail else 0)

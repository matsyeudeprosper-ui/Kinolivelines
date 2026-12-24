"""12-24: Kino's closing verdict on a lead is kept as a field (not a rolling note), survives later notes, stops teammate
re-asks, and reopens on new evidence or his own reopen. Synthetic data only."""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_coordination as KC

ok = fail = 0
def check(name, cond):
    global ok, fail
    ok += bool(cond); fail += not cond
    print(("ok   " if cond else "FAIL ") + name)

now = time.time()
check("final parsed", KC._final_of({"note": "x", "final": "no permitted route"}) == "no permitted route")
check("null string ignored", KC._final_of({"note": "x", "final": "null"}) == "")
check("reopen parsed", KC._final_of({"reopen": True}) == "reopen")
check("no final", KC._final_of({"note": "x"}) == "")

rec = KC._note_rec(("u", "Held", "no fit, public comment only"), now - 100)
check("record carries final", rec.get("final") == "no fit, public comment only" and rec["t"] == now - 100)
other = [{"from": "dot", "text": "n%d" % i} for i in range(6)]
lead = {"via": "radar", "klass": "uncertain", "found": now - 3600,
        "source_check": {"status": "blocked", "at": now - 3600}, "partner_notes": [rec] + other}
cl = KC.closed_by_him(lead)
check("closed survives 6 later notes", cl and cl["why"].startswith("no fit"))
L = {"https://example.org/p/1": lead}
check("no re-ask while closed", not [x for x in KC._needs_help(L, now) if x["lead_id"] == "https://example.org/p/1"])
open_lead = dict(lead, partner_notes=other)
check("unclosed lead still asks", [x for x in KC._needs_help({"https://example.org/p/1": open_lead}, now)])
fb = KC.feedback(L, touches={})[0]
check("feedback says closed", fb["reason"].startswith("CLOSED BY YOU"))
newer = dict(lead, source_check={"status": "ok", "verified_at": now})
check("fresh good reading reopens", KC.closed_by_him(newer) is None)
ans = dict(lead, answered=now)
check("answer reopens", KC.closed_by_him(ans) is None)
ro = dict(lead, partner_notes=lead["partner_notes"] + [KC._note_rec(("u", "", "reopen"), now)])
check("his reopen reopens", KC.closed_by_him(ro) is None)
# 12-24 (Dot, Massy move): his closing verdict parks the request on every matchmaking path
import kino_match as KM
U = "https://example.org/ad/42"
prof = {"id": "d1", "src": "lead", "side": "demand", "url": U}
Lc = {U: {"via": "radar", "partner_notes": [KC._note_rec(("u", "Dropped", "the ad refuses commercial contact"), now)]}}
check("closed lead parked", KM.parked(prof, None, Lc).startswith("parked: you closed"))
check("closed lead not eligible", KM.eligible(prof, Lc, now)[0] is False)
check("open lead not parked by this", KM.parked(prof, None, {U: {"via": "radar"}}) == "")
check("member request never parked", KM.parked(dict(prof, src="member"), None, Lc) == "")
Lr = {U: dict(Lc[U], partner_notes=Lc[U]["partner_notes"] + [KC._note_rec(("u", "", "reopen"), now + 1)])}
check("reopened lead not parked", KM.parked(prof, None, Lr) == "")
print("%d ok, %d fail" % (ok, fail))
sys.exit(1 if fail else 0)

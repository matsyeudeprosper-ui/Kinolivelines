"""12-24: verbatim send is bound to the approved recipient+subject+body digest and only with an owner ask. No mail sent."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_mail as KM
ok = fail = 0
def check(n, c):
    global ok, fail
    ok += bool(c); fail += not c; print(("ok   " if c else "FAIL ") + n)
seen = {}
def fake(to, subject, body, **k):
    seen.update(k); return {"ok": True, "sent": True}
KM._send_one = fake
to, sj, bd = "owner@example.invalid", "S", "B"
KM.OWNER_EMAIL = "owner@example.invalid"           # the first branch of send(): no coordination stores touched
dg = KM.approved_digest(to, sj, bd)
KM.send(to, sj, bd, owner_asked_t=1.0, verbatim=dg); check("digest match -> verbatim", seen.get("verbatim") is True)
KM.send(to, sj, bd + "x", owner_asked_t=1.0, verbatim=dg); check("body changed -> not verbatim", seen.get("verbatim") is False)
KM.send(to, sj, bd, owner_asked_t=0.0, verbatim=dg); check("no owner ask -> not verbatim", seen.get("verbatim") is False)
KM.send(to, sj, bd, owner_asked_t=1.0, verbatim=True); check("bare True -> not verbatim", seen.get("verbatim") is False)
check("digest binds recipient", KM.approved_digest("x@example.invalid", sj, bd) != dg)
print("%d ok, %d fail" % (ok, fail)); sys.exit(1 if fail else 0)

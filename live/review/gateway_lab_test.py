"""gateway_lab_test.py (2026-12-06): kino_gateway end-to-end in the lab - a temp store, the lab provider only, fake money.
python live/review/gateway_lab_test.py  -> prints PASS/FAIL per check, exit 1 on any failure."""
import os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "robots"))
import kino_gateway as G

tmp = tempfile.mkdtemp(prefix="gwlab_")
G.STORE, G.AUDIT = os.path.join(tmp, "gw.json"), os.path.join(tmp, "audit.jsonl")
FAIL = []


def ck(name, cond, info=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  <- %s" % info))
    if not cond:
        FAIL.append(name)


U = "kctest991"
# pricing: the owner's example 10 + 2 + 5 = 17 before payment cost / tax
p = G.price(10, 0, P=dict(G.DEFAULTS["pricing"], risk_pct=0, margin_pct=0, margin_min_eur=5, pay_pct=0, pay_fixed_eur=0))
ck("price example 10+2+5=17", p["total"] == 17.0, p)

# 1 happy path
r = G.create(U, "c1", "Check that the bakery at 3 rue X, Lyon is open and photograph the opening hours", city="Lyon",
             country="France", musts="-")      # 2026-12-08: requirements established ("-" = nothing special)
mid = r["id"]
ck("create", r["new"] and G.get(mid)["lab"])
ck("idempotent create", G.create(U, "c1", "Check that the bakery at 3 rue X, Lyon is open and photograph the opening hours")["id"] == mid)
ck("understood", G.understood(mid, True, "France", "Lyon", "photo of the door with hours") == "ok")
q = G.quote(mid, helper_hint_eur=8)
ck("quote lab only", q["best"] and q["best"]["provider"] == "lab" and all(x["provider"] == "lab" for x in q["quotes"]), q)
ck("dispatch refused before funding", "err" in G.dispatch(mid))
ck("authorise", G.authorise(mid) == "ok")
ck("partial funding not enough", G.fund(mid, 5, "pay1").startswith("ok (partly"))
ck("dispatch refused when partly funded", "err" in G.dispatch(mid))
tot = G.get(mid)["price"]["total"]
ck("funded", G.fund(mid, tot, "pay2") == "ok")
ck("same payment ref counted once", G.fund(mid, tot, "pay2") == "already counted")
d1 = G.dispatch(mid)
ck("dispatch", d1.get("ok"), d1)
ck("dispatch again = same job (idempotent)", G.dispatch(mid, attempt=0).get("again") is True and len(G.get(mid)["jobs"]) == 1)
G.poll(mid)
m = G.get(mid)
ck("in progress", m["status"] == "in_progress", m["status"])
ck("helper message stored untrusted", m["messages"] and m["messages"][0]["trusted"] is False)
ck("injected text did not move money", m["spent"] == d1["job"]["cost"] and len(m["jobs"]) == 1)
G.poll(mid)
ck("evidence received", G.get(mid)["status"] == "evidence" and G.get(mid)["evidence"][0]["trusted"] is False)
ck("verify needs evidence ok", G.verify(mid, True, "door + hours visible") == "ok")
ck("completed", G.complete(mid) == "ok" and G.get(mid)["status"] == "completed")
ck("no illegal jump", "cannot" in G.move(mid, "dispatched"))

# 2 provider fails mid-job -> back to funded, (only lab exists -> no alt), then cancel + refund
r2 = G.create(U, "c1", "Pick up a parcel FAILJOB at the post office in Kinshasa", city="Kinshasa", country="Congo", musts="-")
m2 = r2["id"]
G.understood(m2, True)
G.quote(m2, 10)
G.authorise(m2)
G.fund(m2, G.get(m2)["price"]["total"], "p3")
G.dispatch(m2)
G.poll(m2)
ck("failed job returns to funded", G.get(m2)["status"] == "funded", G.get(m2)["status"])
ck("cancel", G.cancel(m2, "no provider left") == "ok")
ck("refund", G.refund(m2, G.get(m2)["funds"]["eur"], "rf1") == "ok" and G.get(m2)["status"] == "refunded")

# 3 nobody available
r3 = G.create(U, "c1", "Something IMPOSSIBLE in Antarctica", musts="-")
G.understood(r3["id"], True)
q3 = G.quote(r3["id"], 5)
ck("no provider -> honest none", q3["best"] is None)

# 4 a real (non-test) member never reaches the lab provider, and external providers are off by default
r4 = G.create("realuser", "c9", "Call the town hall of Dakar to ask opening hours", country="Senegal", musts="-")
G.understood(r4["id"], False)
q4 = G.quote(r4["id"], 5)
ck("real member: no lab quote", all(x["provider"] != "lab" for x in q4["quotes"]))
ck("external providers off by default", not any(x["provider"] in ("rentahuman", "huint") for x in q4["quotes"]))
ck("only owner enables", G.set_enabled("rentahuman", True, by="kino") != "ok")

# 5 budget: ops budget 0 -> refused
r5 = G.create(U, "c1", "Take a photo of the Eiffel tower at noon today please", musts="-")
G.understood(r5["id"], True)
G.quote(r5["id"], 5)
ck("ops budget 0 refuses", "does not cover" in G.fund_from_budget(r5["id"]))

# 6 evidence refused -> back in progress
r6 = G.create(U, "c1", "Photograph the menu board of the cafe on place Bellecour Lyon", musts="-")
x = r6["id"]
G.understood(x, True, "France", "Lyon", "photo of the menu board, readable")
G.quote(x, 6)
G.authorise(x)
G.fund(x, G.get(x)["price"]["total"], "p6")
G.dispatch(x)
G.poll(x)
G.poll(x)
ck("refuse evidence -> in_progress", G.verify(x, False, "menu not readable") == "ok" and G.get(x)["status"] == "in_progress")
ck("dispute possible", G.dispute(x, "helper unresponsive") == "ok")

ck("block for One Mind", "MISSIONS" in G.block(U, "en"))
ck("capabilities never list untested providers as on", "RentAHuman" not in G.capabilities_line("en").split("Not available")[0])
ck("audit written", os.path.getsize(G.AUDIT) > 500)
print("\n%d failed" % len(FAIL) if FAIL else "\nALL PASS")
sys.exit(1 if FAIL else 0)

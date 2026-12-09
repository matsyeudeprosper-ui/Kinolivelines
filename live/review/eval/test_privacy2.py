"""2026-12-09 (audit, privacy round 2): what the night mind woke with carries whose it is; a member's matter reaches only that
member (or the owner); the helper gateway, the growth engine and his own income keep people apart. Offline: temp stores,
own locks, synthetic members, no model, no network."""
import os, sys, tempfile, json, time, types
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
T = tempfile.mkdtemp(prefix="kpriv2_")
import kino_own as _KOadm                  # 12-09: admin-pass files and log go to temp, never the live ones
_KOadm.ADMIN, _KOadm.ADMIN_LOG, _KOadm.CONFIG = os.path.join(T, "adm.json"), os.path.join(T, "adm.log"), os.path.join(T, "cfg.json")
_X = __import__("kino_state").xlock
sys.modules.setdefault("robot_warm", types.SimpleNamespace(warm=lambda *a, **k: None, get=lambda *a, **k: None))
sys.modules["kino_recall"] = types.SimpleNamespace(ALIKE=0.9, close=lambda text, others, th=0, timeout=0: [o == text for o in others],
                                                  similar=lambda *a, **k: [], scores=lambda *a, **k: [])   # no embedding call
N, F = [0], [0]


def ok(c, what):
    N[0] += 1
    print(("  ok    " if c else "  FAIL  ") + what)
    if not c:
        F[0] += 1


M = {"kctest991": ["Zorvelle", "Quimbaya-sur-Lac", "0611223344"], "kctest992": ["Thandrik", "Port-Velmont", "0799887766"],
     "kctest993": ["Oswinna", "Bryndale", "0455667788"]}
A, B, C = sorted(M)


def clean(text, reader, what):
    for u, CC in M.items():
        if u != reader:
            ok(not any(c in str(text) for c in CC), "%s: nothing of %s in what %s gets" % (what, u, reader))


import kino_own as KO
KO.SOURCES = lambda: dict({u: {"text": "I am %s, I live in %s, my number is %s" % tuple(CC), "names": [CC[0] + " Person"], "ai": ""}
                           for u, CC in M.items()}, kino={"text": "", "names": ["Owner"], "ai": ""})
KO.LOG = os.path.join(T, "own.log")
KO.build(True)
P = {u: KO.person(u) for u in M}

# ---- 1. the dream's morning thought: whose is it
import kino_dream as KD
KD.STORE, KD._LK = os.path.join(T, "dream.json"), _X("kctest_priv2_dream")
who = {A + "/e1": P[A], B + "/e2": P[B], "n1": P[C]}
ok(KD.woke_tag("a quiet thought about patience", [], list(who), who) == "", "named no source, no marks: nobody's")
ok(KD.woke_tag("a quiet thought about patience", [A + "/e1"], list(who), who) == P[A], "one member's moment: theirs")
ok(KD.woke_tag("a quiet thought", [A + "/e1", "n1"], list(who), who) == "?", "two members' matters: several people's")
ok(KD.woke_tag("a quiet thought", None, list(who), who) == "?", "the dream did not say where from: every person of the day")
ok(KD.woke_tag("what %s said in %s" % (M[B][0], M[B][1]), [], list(who), who) == P[B], "the sentence itself carries a member's mark")
ok(KD.woke_tag("what %s said" % M[B][0], [A + "/e1"], list(who), who) == "?", "source one member, mark another: several")

now = time.time()
for tag, rd, want in (("", None, True), ("", A, True), (P[A], A, True), (P[A], B, False), (P[A], None, False), (P[A], "kino", True),
                      ("?", A, False), ("?", "kino", True), ("?", None, False)):
    ok(KD.visible({"woke_of": tag}, rd) == want, "visible(tag=%r, reader=%r) = %s" % (tag and tag[:6], rd, want))
ok(not KD.visible({"src": P[A]}, B) and KD.visible({"src": P[A]}, A), "an old record falls back to the dream's src")
ok(KD.nobodys({"src": "", "woke_of": ""}) and not KD.nobodys({"src": "", "woke_of": P[A]}) and not KD.nobodys({"src": A}),
   "only a dream that is nobody's may feed his shared story")
json.dump({"dreams": [{"t": now - 60, "dream": "d", "woke_with": "what %s told me about %s" % tuple(M[A][:2]), "woke_of": P[A], "src": ""}]},
          open(KD.STORE, "w", encoding="utf-8"))
ok(KD.woke_now(reader=A) is not None, "the member whose matter it is still sees what he woke with")
ok(KD.woke_now(reader=B) is None and KD.woke_now() is None, "another member, or no reader, does not")
ok(KD.woke_now(reader="kino") is not None, "the owner does")

# ---- 2. global thoughts tagged with whose matter they are
import kino_inner as KI
KI.STATE, KI._LOCK = os.path.join(T, "inner.json"), _X("kctest_priv2_inner")
KI.add_thought("nobody's thought about slow mornings", "dream", strength=0.8, src="dream")
KI.add_thought("%s and the move to %s" % tuple(M[A][:2]), "dream", strength=0.8, src="dream", extra={"of": P[A]})
KI.add_thought("%s and %s together" % (M[A][0], M[B][0]), "dream", strength=0.8, src="dream", extra={"of": "?"})
for u in M:
    th = KI.thoughts(u, n=10, min_s=0.0)
    txt = json.dumps(th, ensure_ascii=False)
    ok("slow mornings" in txt, "the nobody's thought reaches %s" % u)
    if u == A:
        ok(M[A][1] in txt and M[B][0] not in txt, "A sees her own matter, never the several-people one")
    else:
        clean(txt, u, "thoughts")
ok("together" in json.dumps(KI.thoughts("kino", n=10, min_s=0.0)), "the owner sees the several-people thought")
ok(all(not t.get("of") for t in KI.thoughts(None, n=10, min_s=0.0)), "no reader: only untagged thoughts")
KI.add_thought("%s and the move to %s" % tuple(M[A][:2]), "dream", strength=0.8, src="dream", extra={"of": P[B]})
ok(len([t for t in KI._load()["thoughts"] if "move to" in t["text"]]) == 2, "the same words with another owner are never merged")

# ---- 3. the helper gateway: a member sees only their missions; a helper's brief carries no customer
import kino_gateway as KG
KG.STORE, KG.AUDIT, KG._LK = os.path.join(T, "gw.json"), os.path.join(T, "gw_audit.jsonl"), _X("kctest_priv2_gw")
mid = {}
for u, CC in M.items():
    r = KG.create(u, "c_" + u, "pick up a parcel for %s at the shop in %s, phone %s" % tuple(CC), place="shop " + CC[1], lab=True)
    mid[u] = r["id"]
for u in M:
    ok([m["id"] for m in KG.for_uid(u)] == [mid[u]], "for_uid(%s) holds only their mission" % u)
    clean(KG.block(u, "en"), u, "gateway block")
    b = json.dumps(KG._brief(KG.get(mid[u])), ensure_ascii=False)
    ok(u not in b and "c_" + u not in b, "the helper brief never carries the member's id or chat (%s)" % u)
ok(KG.block("kctest999", "en") == "", "a stranger gets no mission block")

# ---- 4. the growth engine: a business is seen only in its owner's chat
import kino_growth as KGr
KGr.STORE, KGr.LOG = os.path.join(T, "growth.json"), os.path.join(T, "growth.log")
for u, CC in M.items():
    ok(KGr.upsert_business("b_" + u, u, name=CC[0] + " Studio", city=CC[1], notes=CC[2]) == "ok", "business of %s stored" % u)
ok(KGr.upsert_business("b_" + A, B, name="taken") == "not your business", "another member cannot take a business over")
for u in M:
    ok(list(KGr.businesses_of(u)) == ["b_" + u], "businesses_of(%s) only theirs" % u)
    clean(KGr.block(u, "en"), u, "growth block")
ok(KGr.block("kctest999") == "", "a stranger gets no business block")

# ---- 5. his own income: the owner's block carries no member's private matter
import kino_income as KIn
KIn.STORE, KIn.LOG = os.path.join(T, "income.json"), os.path.join(T, "income.log")
for u, CC in M.items():
    KIn.book("revenue", 10, "USD", src="job", ref="r_" + u, real=False, status="confirmed", note="%s in %s, %s" % tuple(CC))
blk = KIn.block()
ok(blk.startswith("YOUR OWN INCOME") and not any(c in blk for CC in M.values() for c in CC + [""] if c),
   "the income block carries money, never a member's note")
try:
    src1 = open(os.path.join(os.path.dirname(KIn.__file__), "kino_one.py"), encoding="utf-8").read()
    i = src1.find("import kino_income as _KIn")
    ok(i > 0 and "in OWNER_UIDS" in src1[max(0, i - 300):i], "the income block is put only in the owner's chat")
except Exception as e:
    ok(False, "kino_one readable: %s" % e)

# ---- live stores untouched
LIVE = os.path.join(os.path.dirname(KIn.__file__))
ok(all(not os.path.samefile(p, os.path.join(LIVE, n)) for p, n in ((KD.STORE, "kino_dream.json"), (KG.STORE, "kino_gateway.json"),
                                                                   (KGr.STORE, "kino_growth.json"), (KIn.STORE, "kino_income.json"))
       if os.path.exists(os.path.join(LIVE, n))), "every store in this test is a temp one")

print("RESULT %s (%d ok, %d fail)" % ("OK" if not F[0] else "FAIL", N[0] - F[0], F[0]))
sys.exit(1 if F[0] else 0)

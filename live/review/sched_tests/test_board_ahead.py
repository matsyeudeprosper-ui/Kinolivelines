"""12-15: Kino starts free work AHEAD of a client from an agreed plan (kino_board.start_ahead). Isolated: temp board,
stub mission create, synthetic ids; never touches the live stores."""
import os, sys, tempfile, time
sys.path.insert(0, r'C:\Projects\KinoliveLines\live\robots')
import kino_board as B
import kino_missions as KM
F = []


def chk(name, ok):
    print(("PASS " if ok else "FAIL ") + name)
    if not ok:
        F.append(name)


d = tempfile.mkdtemp()
B.BOARD = os.path.join(d, "board.json")
now = time.time()
UID = "kctest_ahead1"


def seed(status="accepted", step_status="todo", uses="search", offer=None, mission=None, scale=None, keep_t=True):
    st = {"n": 1, "sid": "s1", "step": "find three venues near them", "by": "kino", "uses": uses, "after": [], "status": step_status}
    if offer:
        st["offer"] = offer
    if mission:
        st["mission"] = mission
    old = (((B.kino_state.read(B.BOARD, default=dict) or {}).get(UID) or {}).get("ahead_t") or []) if keep_t else []
    it = {"id": "b1", "need": "a birthday party", "status": status, "plan": [st]}
    if scale:
        it["scale"] = scale
    B.kino_state.write(B.BOARD, {UID: {"ahead_t": old, "items": [it]}})


MADE = []


def fake_create(uid, cid, what, lang="fr"):
    MADE.append(what)
    return "mT%d" % len(MADE)


KM_get, KM_mut = KM.get, KM._mut
KM.get = lambda mid: None
KM._mut = lambda fn: None
J = {"start": {"about": "b1", "step": 1, "what": "shortlist three venues with prices"}}
try:
    seed()
    mid = B.start_ahead(UID, "c1", J, now=now, create=fake_create)
    chk("an agreed, free, ready step starts a job", mid == "mT1" and "yes" in MADE[-1])
    it = B.items(UID)[0]
    chk("the step is linked and doing", it["plan"][0].get("mission") == "mT1" and it["plan"][0]["status"] == "doing")
    seed(status="noticed", keep_t=False)
    chk("reversible research on a need he only noticed starts (no yes needed)", B.start_ahead(UID, "c1", J, now=now, create=fake_create) != "")
    seed(status="noticed", uses="website", keep_t=False)
    chk("their own site is only prepared inside an agreed plan", B.start_ahead(UID, "c1", J, now=now, create=fake_create) == "")
    seed(status="accepted", uses="website", keep_t=False)
    chk("...and is inside an agreed one", B.start_ahead(UID, "c1", J, now=now, create=fake_create) != "")
    seed(step_status="needs_yes", keep_t=False)
    chk("a step waiting for their yes (not money) is not started", B.start_ahead(UID, "c1", J, now=now, create=fake_create) == "")
    seed(uses="email", keep_t=False)
    chk("sending in their name is never ahead work", B.start_ahead(UID, "c1", J, now=now, create=fake_create) == "")
    seed(status="noticed", step_status="needs_yes", offer="site_one_page", uses="create", keep_t=False)
    chk("priced work becomes a PREVIEW only", B.start_ahead(UID, "c1", J, now=now, create=fake_create) != "" and "PREVIEW ONLY" in MADE[-1])
    seed(mission="mOld", keep_t=False)
    chk("a step already a job is not started twice", B.start_ahead(UID, "c1", J, now=now, create=fake_create) == "")
    seed(scale="topic", keep_t=False)
    chk("a topic they just enjoy talking about: nothing built", B.start_ahead(UID, "c1", J, now=now, create=fake_create) == "")
    seed(keep_t=False)
    for _ in range(3):
        B.start_ahead(UID, "c1", J, now=now, create=fake_create)
        seed()
    chk("at most three a day per person", B.start_ahead(UID, "c1", J, now=now, create=fake_create) == "")
    chk("no chat -> nothing", B.start_ahead(UID, "", J, now=now + 2 * 86400, create=fake_create) == "")
    seed(keep_t=False)
    B.start_ahead(UID, "c1", J, now=now, create=fake_create)
    chk("his initiatives are listed for the planner", "venues" in B.initiatives_view(UID, now))
    B.kino_state.write(B.BOARD, {UID: {"think_t": now - 400, "items": [{"id": "b1", "need": "x", "status": "noticed", "tu": now - 60}]}})
    chk("a need noticed in the talk is thought about within minutes", B.think_due(UID, now) is True)
    B.kino_state.write(B.BOARD, {UID: {"think_t": now - 100, "items": [{"id": "b1", "need": "x", "status": "noticed", "tu": now - 60}]}})
    chk("...but not twice in five minutes", B.think_due(UID, now) is False)
finally:
    KM.get, KM._mut = KM_get, KM_mut
print("ALL OK" if not F else "FAILED: %s" % F)
sys.exit(1 if F else 0)

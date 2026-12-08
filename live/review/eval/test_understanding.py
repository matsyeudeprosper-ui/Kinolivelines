"""test_understanding.py (2026-12-08, ARCHITECTURE OF DEEP UNDERSTANDING AND PROBLEM REPRESENTATION) - offline: temp mission
store, stub judges and embeddings, no chat, no AI, no real person. Checks the data path:
  - the per-message read (same model call as before, no new latency) asks what he SAID vs what Kino GUESSES, what is missing,
    and the next move (act / look up / assume / ask / check / just be there);
  - the reply sees it as felt knowledge, the guess labelled as a guess, at most ONE question, none for talk that wants presence;
  - the reply reads it live (not from the 6-h ready copy);
  - a job keeps a living representation (confirmed apart from assumed; a guess confirmed by a fact leaves the assumptions);
  - more than what was agreed on a QUOTED job needs their yes before it joins; a detail does not; a free job is not blocked;
  - the intake call seeds facts / assumptions / missing from the request."""
import os, sys, tempfile, time, io
HERE = os.path.dirname(os.path.abspath(__file__))
LIVE = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(LIVE, "robots"))
tmp = tempfile.mkdtemp()
os.environ["KINO_SKILLS_DIR"] = tmp
os.environ["KINO_WISDOM_DIR"] = tmp
import kino_missions as M
import kino_read as KR
import kino_person as KP
import kino_recall as KRC
M.STORE = os.path.join(tmp, "missions.json")
M.OUTBOX = os.path.join(tmp, "outbox.json")
M._name_it = lambda *a, **k: None
FB = []
M.feedback = lambda uid, text: FB.append(text)
ok = fail = 0


def check(name, cond):
    global ok, fail
    ok, fail = (ok + 1, fail) if cond else (ok, fail + 1)
    print(("  ok    " if cond else "  FAIL  ") + name)


check("the read asks said vs guessed, missing, next move, one question, stakes",
      all('"%s"' % k in KR.SYSTEM for k in ("nature", "intent_said", "intent_guessed", "missing", "next_move", "ask_one", "stakes")))
s = KP.understood_line({"intent_said": "a website", "intent_guessed": "more bookings for the salon", "move": "assume",
                        "assume": "French and Portuguese pages"})
check("said and guessed shown apart, the guess never replaces the request", "DIT vouloir : a website" in s
      and "DEVINES" in s and "jamais à la place" in s and "French and Portuguese" in s)
s = KP.understood_line({"move": "ask", "ask_one": "Quel budget ?", "stakes": "high", "missing": "budget"})
check("ask = ONE question, memory first, not a questionnaire", "une seule question" in s and "Quel budget ?" in s
      and "pas un questionnaire" in s and "mémoire" in s)
s = KP.understood_line({"move": "just_be_there", "ask_one": "Pourquoi ?", "missing": "x"})
check("talk that wants presence: no question, no task", "présence" in s and "Pourquoi" not in s and "manquerait" not in s)
check("nothing read -> nothing added", KP.understood_line({}) == "")
src = io.open(os.path.join(LIVE, "owl_app_server.py"), encoding="utf-8").read()
i_p3, i_ready, i_br = src.find("    def _p3():"), src.find("L += _fresh3_ready((uid, c.get(\"id\"), bool(slim)), _p3)"), src.find("_KPr.block_one(")
check("the reply reads the gut read live, after the ready copy, not inside it", 0 < i_p3 < i_ready < i_br)

# --- the job's representation
mid = M.create("u1", "c1", "make a website for my cleaning business", lang="en")
M.update(mid, understanding={"facts": "she cleans homes in one city", "assumptions": ["she wants bookings online", "budget is small"],
                             "missing": ["her budget"], "bogus": ["ignored"]})
u = M.get(mid)["understanding"]
check("representation kept: text -> list, unknown keys ignored", u["facts"] == ["she cleans homes in one city"]
      and len(u["assumptions"]) == 2 and "bogus" not in u)
KRC.similar = lambda a, B, timeout=8.0: [0.9 if "small" in a and "200" in b else 0.1 for b in B]
M.update(mid, understanding={"facts": ["she cleans homes in one city", "her budget is 200 EUR"]})
u = M.get(mid)["understanding"]
check("a guess confirmed by a fact leaves the assumptions", u["assumptions"] == ["she wants bookings online"]
      and len(u["facts"]) == 2)
b = M.understanding_block(M.get(mid))
check("brief: CONFIRMED apart from MY ASSUMPTIONS; missing -> one plain question", "CONFIRMED:" in b
      and "MY ASSUMPTIONS" in b and "ONE plain question" in b)

# --- renewed approval when a QUOTED job grows
q = M.create("u2", "c2", "logo for my bakery", lang="en")
M._mut(lambda d: [x.update(eur=60) for x in d["missions"] if x["id"] == q])
FB.clear()
r = M.admit("u2", "c2", "also make the shop sign and the menu", judge=lambda u, c, t: {"id": q, "widens": "shop sign + menu", "kind": "scope"})
m = M.get(q)
check("a quoted job that grows: refused until their yes, change kept as waiting", not r["ok"] and r["why"] == "scope change needs their yes"
      and m["changes"][-1]["approved"] is False and FB and "their yes" in FB[-1])
r = M.admit("u2", "c2", "also make the shop sign and the menu", judge=lambda u, c, t: {"id": q, "widens": "shop sign + menu", "kind": "scope"})
check("asked again in the same breath: still waiting, no duplicate change", not r["ok"] and len(M.get(q)["changes"]) == 1)
check("brief shows CHANGES WAITING FOR THEIR YES", "CHANGES WAITING FOR THEIR YES" in M.understanding_block(M.get(q)))
M._mut(lambda d: [c.update(t=time.time() - 300) for x in d["missions"] if x["id"] == q for c in x["changes"]])
r = M.admit("u2", "c2", "ok go for sign and menu, 40 more is fine", judge=lambda u, c, t: {"id": q, "widens": "shop sign + menu", "kind": "scope"})
m = M.get(q)
check("brought back after telling them: agreed, joins the job", r["ok"] and r["why"] == "change agreed"
      and m["changes"][-1]["approved"] is True and "CHANGES WAITING" not in M.understanding_block(m))
r = M.admit("u2", "c2", "make the croissant a bit bigger in the logo", judge=lambda u, c, t: {"id": q, "widens": "", "kind": "scope"})
check("a detail inside the agreed work joins without asking", r["ok"] and r["why"] == "same project")
f = M.create("u3", "c3", "list of plumbers", lang="en")
r = M.admit("u3", "c3", "and electricians too", judge=lambda u, c, t: {"id": f, "widens": "electricians", "kind": "scope"})
check("a free job that grows is not blocked (nothing to charge)", r["ok"])

# --- intake seeds the representation from the request (same cheap call as depth)
d = M.depth_of("x", ask=lambda s, u: {"complexity": 0.7, "importance": 0.5, "why": "w", "facts": ["Lyon"], "assumptions": [],
                                      "missing": ["deadline"]})
check("depth call also reads facts / missing from the request", d.get("seed") == {"facts": ["Lyon"], "missing": ["deadline"]})
n = M.create("u4", "c4", "plan my move to Lyon", lang="en")
_dep, M.depth_of = M.depth_of, lambda what, ask=None: dict(d, seed=dict(d["seed"]))
import kino_skills as KS
KS.competence = lambda what: {"level": "new"}
M._know_it(n, "u4", "plan my move to Lyon")
M.depth_of = _dep
mm = M.get(n)
check("intake: depth stored without the seed, understanding seeded", "seed" not in mm["depth"]
      and mm["understanding"]["missing"] == ["deadline"])
wsrc = io.open(os.path.join(LIVE, "robots", "kino_work.py"), encoding="utf-8").read()
check("the work session's mission action carries understanding + change", "understanding=j.get(\"understanding\")" in wsrc
      and "change=j.get(\"change\")" in wsrc)
print("RESULT %s (%d ok, %d fail)" % ("OK" if not fail else "FAIL", ok, fail))
sys.exit(1 if fail else 0)

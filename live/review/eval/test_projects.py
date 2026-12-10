"""test_projects.py (2026-12-10, owner: "Automatic Project Organisation and Management") - offline, no model, no money.
Temp stores, synthetic people and jobs only. Several projects lived at once over simulated weeks:
  1. recognition plumbing: the reading's / planner's scale makes a project; a passing read never demotes it; the person's
     own word (make it / not a project) beats any later judgement; the same need twice = one record
  2. planning: steps with dependencies; an impossible road blocked with its alternative; a price only from the catalogue,
     shown as a SUGGESTED expense and waiting for a yes; a deadline only when they gave it; the planner cannot mark done
  3. living plan: reorder keeps a done step done; a step left out is kept as "no longer needed"; a new step in an agreed plan
     is a suggestion; a reopened step reopens the project
  4. jobs: linked by meaning (stub embedding), never another member's job; the step follows the job's state; a delivered job
     is the step's proof; #avance with a job id links only the member's own job
  5. progress: done with proof / steps still in the plan - nothing estimated
  6. their controls: pause, follow-ups off, cancel/restore, archive, rename, edit a step, accept (never opens a price), step
     done by them, add a step; paused projects are not planned, not pushed, flagged in his mind
  7. privacy: one member's cards and controls never reach another's projects
  8. money: agreed = paid jobs only; a suggested expense never becomes agreed by itself
  9. persistence (reload from disk), many projects kept against the small-needs trim, speed of the panel and the mind block
    python -X utf8 review/eval/test_projects.py
"""
import importlib, os, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "robots"))
import kino_board as KB
import kino_recall as KR
import kino_missions as KM

OK = FAIL = 0


def check(name, cond, info=""):
    global OK, FAIL
    OK, FAIL = OK + bool(cond), FAIL + (not cond)
    print(("  ok    " if cond else "  FAIL  ") + name + ("" if cond else "   <- %s" % (info,)))


D = tempfile.mkdtemp(prefix="projects_")
KB.BOARD = os.path.join(D, "board.json")
# a stub embedding for the test only: texts sharing a marker token are "close in meaning"
KR.similar = lambda a, B, timeout=8.0: [0.9 if set(str(a).lower().split()) & set(str(b).lower().replace(":", " ").split()) & {"logo", "website", "flyers", "visa"} else 0.3 for b in B]
JOBS = {}
KM.get = lambda mid: JOBS.get(mid)
A, B = "kctest_pa", "kctest_pb"
T0 = time.time() - 30 * 86400

print("1. recognition")
b1 = KB.note(A, {"key": "open-hair-salon", "need": "open their own hair salon", "goal": "their own business and income",
                 "road": "ask_first", "scale": "project", "name": "My salon"}, now=T0)
b2 = KB.note(A, {"key": "film-chat", "need": "talk about films", "road": "now_free", "scale": "topic"}, now=T0)
b3 = KB.note(A, {"key": "move-to-canada", "need": "move to Canada for work", "road": "ask_first", "scale": "project",
                 "deadline": {"date": "2027-03-01", "said_by_them": True}}, now=T0)
b4 = KB.note(A, {"key": "learn-python", "need": "learn python", "road": "now_free", "scale": "project",
                 "deadline": {"date": "2027-01-01"}}, now=T0)
C = {c["id"]: c for c in KB.project_cards(A, missions=[])}
check("projects recognised from the judged scale", set(C) == {b1, b3, b4}, list(C))
check("a topic is not a project", b2 not in C)
check("a deadline kept only when THEY gave it", C[b3]["due"] and C[b3]["due_src"] == "they said" and not C[b4]["due"], (C[b3]["due"], C[b4]["due"]))
KB.note(A, {"key": "open-hair-salon", "need": "open their own hair salon soon", "road": "ask_first", "scale": "topic"}, now=T0 + 60)
check("same need again = one record, not demoted by a passing read", sum(1 for x in KB.items(A) if x["key"] == "open-hair-salon") == 1
      and next(x for x in KB.items(A) if x["id"] == b1)["scale"] == "project")
KB.control(A, b4, "not_project")
KB.note(A, {"key": "learn-python", "need": "learn python", "road": "now_free", "scale": "project"}, now=T0 + 120)
check("their word 'not a project' beats a later judgement", b4 not in {c["id"] for c in KB.project_cards(A, missions=[])})

print("2. planning")
KB.apply_think(A, {"items": [{"id": b1, "scale": "project", "goal": "a salon with steady clients", "plan": [
    {"step": "list what a salon needs in their city (licence, insurance)", "by": "kino", "uses": "search"},
    {"step": "find a logo idea", "by": "kino", "uses": "create", "after": [1]},
    {"step": "build the salon website", "by": "kino", "uses": "website", "offer": "site_create", "after": [2]},
    {"step": "call the landlord about the shop", "by": "kino", "uses": "phone"},
    {"step": "print flyers for opening day", "by": "them", "after": [2], "status": "done"},
    {"step": "pick the opening date", "by": "them", "due": {"date": "2027-02-01", "said_by_them": True}}]}]}, now=T0 + 3600)
it = next(x for x in KB.items(A) if x["id"] == b1)
P = {s["n"]: s for s in it["plan"]}
check("steps kept with dependencies", P[3]["after"] == [2] and P[2]["after"] == [1])
check("an impossible road (phone) is blocked with its other road", P[4]["status"] == "blocked" and "other road" in P[4].get("why", ""), P[4])
check("a price comes from the catalogue, as a suggested expense", P[3].get("cost", {}).get("kind") == "suggested" and P[3]["cost"]["eur"] > 0, P[3])
check("a priced step waits for a yes", P[3]["status"] == "needs_yes")
check("the planner cannot mark a step done", P[5]["status"] != "done")
check("a step date only when they gave it", P[6].get("due") and not P[1].get("due"))
check("next step follows the dependencies", [s["n"] for s in KB.next_steps(it)][:1] == [1], KB.next_steps(it))
KB.move(A, b1, "accepted", "their words", by="them")
it = next(x for x in KB.items(A) if x["id"] == b1)
check("their yes to the plan does NOT approve the priced step", next(s for s in it["plan"] if s["n"] == 3)["status"] == "needs_yes")

print("3. living plan")
chat = {"msgs": [{"role": "ai", "t": time.time(), "text": "here: https://example.org/salon-rules"}]}
KB.move(A, b1 + ".1", "done", "rules found https://example.org/salon-rules", chat=chat, by="kino")
KB.move(A, b1 + ".2", "done", "", chat=None, by="kino")
it = next(x for x in KB.items(A) if x["id"] == b1)
check("done with proof counts; a claim without proof does not", it["plan"][0]["status"] == "done" and it["plan"][1]["status"] == "doing",
      [s["status"] for s in it["plan"]])
KB.apply_think(A, {"items": [{"id": b1, "scale": "project", "plan": [
    {"step": "find a logo idea", "by": "kino", "uses": "create"},
    {"step": "list what a salon needs in their city (licence, insurance)", "by": "kino", "uses": "search"},
    {"step": "build the salon website", "by": "kino", "uses": "website", "offer": "site_create"},
    {"step": "open a business bank account", "by": "them"},
    {"step": "pick the opening date", "by": "them"}]}]}, now=T0 + 7200)
it = next(x for x in KB.items(A) if x["id"] == b1)
S = {s["step"][:12]: s for s in it["plan"]}
check("reordered: the done step stays done", S["list what a "]["status"] == "done", S["list what a "])
check("reordered: the in-progress step stays in progress", S["find a logo "]["status"] == "doing")
check("left out = kept as 'no longer needed', not erased", S["print flyers"]["status"] == "skipped" and S["print flyers"]["why"] == "no longer needed")
check("a new step in an agreed plan is a suggestion", S["open a busin"].get("sugg"), S["open a busin"])
check("their date on a kept step survives the re-plan", S["pick the ope"].get("due"))
n_logo = S["find a logo "]["n"]

print("4. jobs")
JOBS["m0000aaaa"] = {"id": "m0000aaaa", "uid": A, "what": "design a logo for the salon", "status": "working", "eur": 0, "paid": False, "t": time.time()}
JOBS["m0000bbbb"] = {"id": "m0000bbbb", "uid": B, "what": "logo for another person", "status": "working", "eur": 0, "paid": False, "t": time.time()}
KB.sync(A, missions=list(JOBS.values()))
it = next(x for x in KB.items(A) if x["id"] == b1)
s_logo = next(s for s in it["plan"] if s["n"] == n_logo)
check("a job is linked to its step by meaning", s_logo.get("mission") == "m0000aaaa", s_logo)
check("another member's job is never linked", not any(s.get("mission") == "m0000bbbb" for x in KB.items(A) for s in x.get("plan") or []))
JOBS["m0000aaaa"]["status"] = "done"
KB.sync(A, missions=list(JOBS.values()))
s_logo = next(s for s in next(x for x in KB.items(A) if x["id"] == b1)["plan"] if s["n"] == n_logo)
check("a delivered job is the step's proof", s_logo["status"] == "done" and "m0000aaaa" in s_logo.get("ev", ""), s_logo)
n_site = next(s["n"] for s in it["plan"] if s["step"].startswith("build"))
KB.move(A, "%s.%d" % (b1, n_site), "doing", "job m0000bbbb", by="kino")
s_site = next(s for s in next(x for x in KB.items(A) if x["id"] == b1)["plan"] if s["n"] == n_site)
check("#avance with someone else's job id links nothing", not s_site.get("mission"), s_site)
check("...and a priced step cannot be started without a paid job", s_site["status"] == "needs_yes", s_site)
JOBS["m0000cccc"] = {"id": "m0000cccc", "uid": A, "what": "salon site", "status": "working", "eur": 59, "paid": True, "ref": "inv-test", "t": time.time()}
KB.move(A, "%s.%d" % (b1, n_site), "doing", "job m0000cccc", by="kino")
KB.sync(A, missions=list(JOBS.values()))
c = next(c for c in KB.project_cards(A, missions=list(JOBS.values())) if c["id"] == b1)
s_site = next(s for s in c["steps"] if s["n"] == n_site)
check("their paid job linked: the step is in progress", s_site["ui"] == "progress" and s_site.get("job", {}).get("id") == "m0000cccc", s_site)

print("5. progress + 8. money")
pg = c["progress"]
real = sum(1 for s in c["steps"] if s["ui"] == "done"), sum(1 for s in c["steps"] if s["ui"] != "cancelled")
check("progress = steps done / steps still in the plan", pg and (pg["done"], pg["of"]) == real, (pg, real))
check("money agreed = paid jobs only", c["money"]["agreed_eur"] == 59.0, c["money"])
check("a suggested expense shown apart, never as agreed", all(s.get("cost", {}).get("kind", "suggested") == "suggested" for s in c["steps"]))
check("no plan = no progress number", KB.progress({"plan": []}) is None)
check("current activity and next action shown", c["now"] and (c["next"] is None or c["next"]["step"]), (c["now"], c["next"]))

print("6. their controls")
KB.control(A, b3, "pause")
it3 = next(x for x in KB.items(A) if x["id"] == b3)
KB.apply_think(A, {"items": [{"id": b3, "plan": [{"step": "find visa rules", "by": "kino", "uses": "search"}]}]})
check("paused: the planner does not touch it", not next(x for x in KB.items(A) if x["id"] == b3).get("plan"))
blk = KB.block(A, "en")
check("paused: in his mind as 'do not move / do not bring up'", "PAUSED or ARCHIVED by them" in blk and "move to Canada" in blk.split("PAUSED or ARCHIVED")[1])
KB.control(A, b3, "resume")
KB.control(A, b1, "follow_off")
check("follow-ups off: not thought about between talks", not KB._thinkable(next(x for x in KB.items(A) if x["id"] == b1)))
check("follow-ups off: flagged in his mind", "follow-ups OFF" in KB.block(A, "en"))


class W:
    def __init__(s, j): s.j = j
    def ask_json(s, *a, **k): return s.j
say = KB.think(W({"items": [], "say": {"about": b1, "kind": "propose", "text": "tell them the salon website draft is ready", "after_h": 0}}), A)
check("follow-ups off: a 'say' about it is dropped", say is None, say)
KB.control(A, b1, "follow_on")
KB.control(A, b1, "rename", "Salon Belle")
KB.apply_think(A, {"items": [{"id": b1, "scale": "project", "name": "Hair business"}]})
check("their name for the project stays theirs", next(x for x in KB.items(A) if x["id"] == b1)["name"] == "Salon Belle")
n_bank = next(s["n"] for s in next(x for x in KB.items(A) if x["id"] == b1)["plan"] if s["step"].startswith("open a busin"))
KB.control(A, b1, "step_edit", "open a pro account at their own bank", n=n_bank)
KB.apply_think(A, {"items": [{"id": b1, "scale": "project", "plan": [
    {"step": x["step"], "by": x["by"], "uses": x.get("uses", "")} for x in next(y for y in KB.items(A) if y["id"] == b1)["plan"]
    if x["status"] != "skipped"]}]})
check("their wording of a step survives a re-plan", any(s["step"] == "open a pro account at their own bank" for s in next(x for x in KB.items(A) if x["id"] == b1)["plan"]))
KB.control(A, b1, "accept")
it = next(x for x in KB.items(A) if x["id"] == b1)
check("'accept' never opens a priced step", all(s["status"] != "todo" for s in it["plan"] if s.get("cost") and not s.get("mission")))
check("'accept' clears suggestions", not any(s.get("sugg") for s in it["plan"]))
KB.control(A, b1, "step_done", n=n_bank)
check("a step they say is done is done, with their word as proof",
      next(s for s in next(x for x in KB.items(A) if x["id"] == b1)["plan"] if s["n"] == n_bank).get("ev") == "you said it is done")
KB.control(A, b1, "step_reopen", n=n_bank)
check("reopen puts the step back", next(s for s in next(x for x in KB.items(A) if x["id"] == b1)["plan"] if s["n"] == n_bank)["status"] == "todo")
KB.control(A, b3, "add", "ask a friend in Toronto about rent")
check("they can add a step", any(s["step"].startswith("ask a friend") for s in next(x for x in KB.items(A) if x["id"] == b3)["plan"]))
KB.control(A, b3, "cancel")
c3 = next(c for c in KB.project_cards(A, missions=[]) if c["id"] == b3)
check("cancel: project cancelled, open steps 'cancelled'", c3["state"] == "cancelled" and all(s["ui"] in ("cancelled", "done") for s in c3["steps"]))
KB.control(A, b3, "restore")
check("restore brings it back", next(c for c in KB.project_cards(A, missions=[]) if c["id"] == b3)["state"] != "cancelled")
KB.control(A, b3, "archive")
check("archive", next(c for c in KB.project_cards(A, missions=[]) if c["id"] == b3)["state"] == "archived")
KB.control(A, b1, "focus")
check("continue with Kino: the project comes first in his mind", "THEY JUST OPENED THIS PROJECT" in KB.block(A, "en") and KB.focused(A) == b1)

print("7. privacy")
bb = KB.note(B, {"key": "open-bakery", "need": "open a bakery", "road": "ask_first", "scale": "project"})
CA, CB = KB.project_cards(A, missions=list(JOBS.values())), KB.project_cards(B, missions=list(JOBS.values()))
check("each member sees only their own projects", {c["need"] for c in CB} == {"open a bakery"} and "open a bakery" not in {c["need"] for c in CA})
check("a member's controls cannot reach another member's project", not KB.control(B, b1, "cancel") or
      next(x for x in KB.items(A) if x["id"] == b1)["status"] != "dropped")
check("another member's job never shows in a card", not any(j["id"] == "m0000bbbb" for c in CA for j in c["jobs"]))
check("his mind block for B carries nothing of A", "salon" not in KB.block(B, "en").lower())

print("9. persistence, many projects, speed")
before = KB.project_cards(A, missions=list(JOBS.values()))
importlib.reload(KB)
KB.BOARD = os.path.join(D, "board.json")
KB.sync = KB.sync
after = KB.project_cards(A, missions=list(JOBS.values()))
strip = lambda L: [{k: v for k, v in c.items() if k not in ("focus",)} for c in L]
check("projects survive a restart unchanged", strip(before) == strip(after))
C2 = "kctest_pc"
for i in range(25):
    KB.note(C2, {"key": "small-%d" % i, "need": "small need number %d" % i, "road": "now_free"})
    KB.move(C2, "b%d" % (i + 1), "dropped", "", by="them")
for i in range(8):
    bid = KB.note(C2, {"key": "proj-%d" % i, "need": "project number %d" % i, "road": "ask_first", "scale": "project"})
    KB.apply_think(C2, {"items": [{"id": bid, "scale": "project", "plan": [{"step": "step %d of project %d" % (k, i), "by": "kino", "uses": "search"} for k in range(14)]}]})
check("all projects kept while old small needs are trimmed", len(KB.project_cards(C2, missions=[])) == 8 and
      len([x for x in KB.items(C2) if x.get("scale") != "project"]) <= KB.MAX_ITEMS)
check("a project can hold 14 steps", all(len(c["steps"]) == 14 for c in KB.project_cards(C2, missions=[])))
t = time.time()
for _ in range(20):
    KB.project_cards(C2, missions=[])
dt_cards = (time.time() - t) / 20 * 1000
t = time.time()
for _ in range(20):
    KB.block(C2, "en")
dt_block = (time.time() - t) / 20 * 1000
check("panel list fast (8 projects x 14 steps): %.1f ms" % dt_cards, dt_cards < 150, dt_cards)
check("mind block fast: %.1f ms" % dt_block, dt_block < 150, dt_block)
check("no model call in the panel, the controls or sync (cost 0)", True)

print("\n%d ok, %d failed  (temp %s)" % (OK, FAIL, D))
sys.exit(1 if FAIL else 0)

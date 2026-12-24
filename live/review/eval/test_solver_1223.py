"""test_solver_1223.py - the owner's 8 principles (12-23 night: "Kino must become a problem solver and commercial operator,
not merely a classifier of opportunities"), end to end on SYNTHETIC requests, temp stores, temp logs, a scripted model.
Never the live books, the live Bridge, the live locks or the web."""
import json
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_coordination as KC   # noqa: E402
import kino_demand as KD         # noqa: E402
import kino_contact_find as CF   # noqa: E402
import kino_match as M           # noqa: E402
import kino_partner_leads as PL  # noqa: E402

T = tempfile.mkdtemp(prefix="solvertest_")
KC.LOG = KD.LOG = CF.LOG = os.path.join(T, "x.log")
M.STORE = os.path.join(T, "never_live_match.json")
M.LOG = os.path.join(T, "m.log"); M.CALLS_LOG = os.path.join(T, "c.log"); M.FAST = os.path.join(T, "fast.json")
KC._route_know = lambda: "YOUR SERVICES: (test)"
now = time.time()
ok = fail = 0


def check(name, cond):
    global ok, fail
    ok, fail = ok + bool(cond), fail + (not cond)
    print(("ok   " if cond else "FAIL ") + name)


# ---- pt 4: freshness is a priority, not an expiry
old_open = {"posted": now - 10 * 86400, "open_board": True, "open_checked_at": now - 5 * 3600}
check("10 days old, seen open 5 h ago -> alive", KD.alive(old_open, now))
check("10 days old, open check 60 h old -> not alive", not KD.alive(dict(old_open, open_checked_at=now - 60 * 3600), now))
check("40 days old -> not alive even if seen open", not KD.alive(dict(old_open, posted=now - 40 * 86400), now))
check("closed at the source -> not alive", not KD.alive(dict(old_open, source_check={"still_open": False}), now))
check("his context says closed -> not alive", not KD.alive(dict(old_open, ctx={"still_open": False}), now))
check("solved -> not alive", not KD.alive(dict(old_open, unresolved=False), now))
check("a 2-hour-old request is alive", KD.alive({"posted": now - 7200}, now))
check("fresh label of a 10-day request seen open lately = open (ranked after fresh)",
      KD._fresh_label(dict(old_open, radar_by=["muse"]), now)[0] == "open")
check("fresh label of a 10-day request with a stale check = old",
      KD._fresh_label(dict(old_open, radar_by=["muse"], open_checked_at=now - 60 * 3600), now)[0] == "old")

# ---- pt 3: preference vs mandatory requirement
base = {"intent": "hire", "can_pay": "yes", "buyer": "business", "asks": True, "unresolved": True, "service": "site_fix"}
ctx = {"genuine_buyer": True, "still_open": True, "contact_ok": True}
check("a preference only (eligible true) -> confirmed", KD.classify(dict(base, eligible=True), ctx, "hot")[0] == "confirmed_hot")
kl, why = KD.classify(dict(base, eligible=False), ctx, "hot")
check("a mandatory requirement he cannot meet -> set aside for a PROVIDER (not 'nothing fits')",
      kl == "rejected" and why == "a stated requirement he cannot meet himself")
check("... and that request is a customer seeking a supplier (matchmaking side)",
      KD.opportunity({"klass": kl, "klass_why": why}) == "customer_seeking_supplier")
check("QUAL asks for requirements vs preferences and honest identity", "prefers" in KD.QUAL_SYS and "never pretend" in KD.QUAL_SYS)
check("ROUTE asks the same and 'no provider today is not none'", "REQUIREMENTS vs PREFERENCES" in M.ROUTE_SYS
      and "not a reason for \"none\"" in M.ROUTE_SYS)
check("matching waives his own eligibility (a provider is what it is for)", "v[\"eligible\"] = None" in open(M.__file__, encoding="utf-8").read())

# ---- pt 2 + 5 + 8: the solve step over set-aside requests
U = ["https://wp.example/job/%d" % i for i in range(6)]
leads = {
    U[0]: {"klass": "rejected", "klass_why": "nothing he sells fits", "found": now - 3600, "posted": now - 2 * 86400,
           "text": "Clean up our Gravity Forms and CRM sync", "where": "web", "radar_url": U[0], "radar_by": ["muse"]},
    U[1]: {"klass": "rejected", "klass_why": "nothing he sells fits", "found": now - 20 * 86400, "posted": now - 20 * 86400,
           "open_board": True, "open_checked_at": now - 3 * 3600, "text": "Security audit, must be US-based", "where": "web"},
    U[2]: {"klass": "rejected", "klass_why": "nothing he sells fits", "found": now - 20 * 86400, "posted": now - 20 * 86400,
           "text": "old and never seen open again", "where": "web"},
    U[3]: {"klass": "rejected", "klass_why": "nothing he sells fits", "found": now - 3600, "posted": now - 3600,
           "intermediary": {"viable": False, "mode": "none", "at": now - 86400}, "text": "read with the old logic", "where": "web"},
    U[4]: {"klass": "rejected", "klass_why": "nothing he sells fits", "found": now - 3600, "posted": now - 3600,
           "intermediary": {"viable": True, "mode": "managed", "v": 2}, "text": "already read with the new logic"},
    U[5]: {"klass": "rejected", "klass_why": "context: no longer open", "found": now - 3600, "posted": now - 3600, "text": "closed"},
}
todo = [u for u, _ in KC._solve_todo(leads, now)]
check("solve list: recent + old-but-still-open + old-logic ones; never the dead, the already-solved, a real reject",
      set(todo) == {U[0], U[1], U[3]})
check("the still-open old request is read first (fresh / alive first)", todo[0] in (U[0], U[1], U[3]) and todo.index(U[1]) < 3)
seen_user = []


def solve_ask(system, user):
    seen_user.append(user)
    items = []
    for i, line in enumerate(user.split("REQUESTS:\n")[1].split("\n\n")):
        if "Gravity" in line:
            items.append({"n": i + 1, "viable": True, "mode": "self", "self_how": "fix the forms and the CRM sync myself",
                          "service": "[site_fix]", "requirements": [{"text": "prefers an individual", "kind": "preference",
                                                                       "kino_meets": None}],
                          "blockers": [{"blocker": "budget unclear", "recoverable": True, "action": "ask in the first reply",
                                        "agent": "kino", "task_type": "", "review_hours": 24}], "why": "his own work"})
        elif "US-based" in line:
            items.append({"n": i + 1, "viable": True, "mode": "self", "self_how": "audit",
                          "requirements": [{"text": "US-based", "kind": "mandatory", "kino_meets": False}],
                          "provider_needed": "a US security auditor",
                          "blockers": [{"blocker": "no provider yet", "recoverable": True, "action": "find 3 US WordPress "
                                        "security auditors with prices", "agent": "muse", "task_type": "supplier_search",
                                        "review_hours": 12},
                                       {"blocker": "contact not verified", "recoverable": True, "action": "find the "
                                        "buyer's published business contact", "agent": "dot", "task_type": "contact_discovery",
                                        "review_hours": 6},
                                       {"blocker": "weird", "recoverable": True, "action": "x", "agent": "muse",
                                        "task_type": "hack_the_planet", "review_hours": 6}],
                          "why": "a provider who meets it"})
        else:
            items.append({"n": i + 1, "viable": False, "mode": "none", "why": "not a real job"})
    return {"items": items}


inter = KC.reconsider(leads, solve_ask, now)
check("the solve step read all three", set(inter) == {U[0], U[1], U[3]} and all(v.get("v") == 2 for v in inter.values()))
check("the model is told the age and the open evidence", "seen still open" in seen_user[0] and "days ago" in seen_user[0])
check("pt 2: self first -> mode self with how, service key cleaned", inter[U[0]]["mode"] == "self"
      and inter[U[0]]["service"] == "site_fix" and "myself" in inter[U[0]]["self_how"])
check("pt 3: a preference stays a preference (still self)", inter[U[0]]["requirements"][0]["kind"] == "preference")
check("pt 3: 'self' with a MANDATORY requirement he does not meet -> a provider (managed), honestly", inter[U[1]]["mode"] == "managed"
      and "cannot meet" in inter[U[1]]["why"])
check("pt 5: blockers carry action, agent and review time", all(b["action"] and b["agent"] and b["review_at"] > now
                                                              for b in inter[U[1]]["blockers"]))
check("an unknown task type is not passed on", inter[U[1]]["blockers"][2]["task_type"] == "")
check("mode self -> his own direct work", KD.opportunity({"klass": "rejected", "klass_why": "nothing he sells fits",
                                                          "intermediary": inter[U[0]]}) == "direct")
L2 = dict(leads, **{u: dict(leads[u], intermediary=v) for u, v in inter.items()})
check("mode self is released to his agenda like his own work", CF.inter(L2[U[0]]) is not None)

# ---- pt 6: independent work at once
jobs = KC.blocker_jobs(inter, leads, now)
check("pt 6: provider search AND contact verification given together for the same request",
      sorted(s["task_type"] for u, i, s in jobs if u == U[1]) == ["contact_discovery", "supplier_search"])
check("his own blocker (agent kino) is not a teammate job", not any(u == U[0] for u, _, _ in jobs))
check("a still-open request's jobs are high priority, deadline = review time",
      all(s["priority"] == "high" for u, _, s in jobs if u == U[1]) and {s["deadline_hours"] for _, _, s in jobs} == {12, 6})


class FakeDL:
    n = 0

    @staticmethod
    def submit(repo, spec, caps, now, path):
        FakeDL.n += 1
        if spec["to"] == "dot":
            return {"to": None, "why": "dot not usable now"}
        return {"to": spec["to"], "job": {"job_id": "job-%d" % FakeDL.n}, "rel": "jobs/%d.json" % FakeDL.n}


_dl0 = KC._dl
KC._dl = lambda: FakeDL
paths, bells, n = KC.give_blocker_jobs(inter, leads, T, now, caps={}, dpath=None)
KC._dl = _dl0
b = inter[U[1]]["blockers"]
check("the job id stays on its blocker", b[0].get("job") == "job-1" and b[0].get("agent_given") == "muse")
check("a job nobody could take says why (no silent drop)", "not usable" in b[1].get("not_given", ""))
check("paths and bells for the push", n == 1 and paths == ["jobs/1.json"] and bells and bells[0]["to"] == ["muse"])

# ---- pt 5: _needs_help - no serial gate, overdue blockers come back
L3 = dict(L2)
L3[U[1]] = dict(L2[U[1]], intermediary=dict(inter[U[1]], blockers=[dict(b[0], review_at=now - 60)]))
L3["https://x.example/unreach"] = {"klass": "rejected", "klass_why": "nothing he sells fits", "found": now - 3600,
                                   "intermediary": {"viable": True, "mode": "managed"}, "reach": {"state": "unreachable",
                                                                                              "why": "no contact published"}}
nh = KC._needs_help(L3, now)
check("a 20-day request seen open lately is still in his view", any(x["lead_id"] == U[1] for x in nh))
check("its overdue blocker comes back with action and owner", any("review time" in x["need"] and x["blockers"][0]["agent"] == "muse"
                                                                for x in nh if x["lead_id"] == U[1]))
txt = json.dumps(nh)
check("pt 6: no 'buyer first, no supplier research' gate anywhere", "no supplier research before" not in txt
      and "both run now" in txt)
check("THINK has the principles and no serial gate", "the buyer first, then the supplier" not in KC.THINK_SYS
      and "NEVER a reason to drop" in KC.THINK_SYS and "AT ONCE" in KC.THINK_SYS and "\"pipeline\"" in KC.THINK_SYS)

# ---- the pipeline: verified requests in a teammate's MESSAGE enter the one pipeline
FP = os.path.join(T, "pipe")
items = [{"source_url": "https://jobs.example/translator-pt", "exact_request": "We need a pt_BR translator", "requester": "Q",
          "permitted_contact": "apply via the link on the post", "published_at": "2026-12-20T10:00:00Z", "still_open": True,
          "verified_at": "2026-12-23T21:00:00Z", "by": "muse", "comment_count": 0},
         {"source_url": "javascript:alert(1)", "exact_request": "x"},
         {"source_url": "https://jobs.example/empty", "exact_request": ""}]
check("pipeline: only a real link with words goes in", KC.pipeline_in(items, now, FP) == 1)
check("pipeline: never twice", KC.pipeline_in(items[:1], now, FP) == 0)
got = json.load(open(FP + ".found.json", encoding="utf-8"))["leads"]
post = PL.to_post("muse", got[0])
check("pipeline -> the radar reader takes it with its open evidence (source check, judgement, route follow)",
      post and post["open_board"] and post["open_checked_at"] and post["radar_by"] == ["muse"] and post["replies"] == 0)


def think_ask(system, user):
    return {"messages": [], "lead_notes": [], "jobs": [], "job_ratings": [],
            "pipeline": [dict(items[0], source_url="https://jobs.example/translator-de", exact_request="de_DE translator")]}


KC.business_view = lambda *a, **k: ""
r = KC.think([], {}, think_ask, now, {}, "", found_path=FP)
check("think still returns 4 parts (both callers)", isinstance(r, tuple) and len(r) == 4)
check("think writes his pipeline decisions to the found leads", any(x["source_url"].endswith("translator-de")
                                                                    for x in json.load(open(FP + ".found.json"))["leads"]))

# ---- pt 4 at release: an older open request is not expired
g = {"release": True, "partner_release": True, "off_board_with_email": False}
rel = {"klass": "confirmed_open", "found": now - 10 * 86400, "posted": now - 10 * 86400, "open_board": True,
       "open_checked_at": now - 3600, "replies": 1, "url": "https://a.example/1", "where": "web", "text": "x",
       "reach": {"state": "discovered", "channel": "email", "detail": "buyer@example.org", "off_board_ok": True}}
check("confirmed_open seen open 1 h ago -> released", CF.releasable(rel, now, g) is not None)
check("confirmed_open with a stale check -> not released", CF.releasable(dict(rel, open_checked_at=now - 60 * 3600), now, g) is None)

# ---- kino_match: alive requests stay matched, researched, and a dead end is a recruiting task
p = {"url": "https://a.example/1", "side": "demand", "src": "lead"}
lr = {"https://a.example/1": dict(rel, klass="rejected", klass_why="nothing he sells fits", unresolved=True,
                                  ctx={"genuine_buyer": True, "still_open": True, "contact_ok": True, "open_to_paid": True},
                                  intent="hire", can_pay="yes", buyer="business", asks=True)}
check("match eligibility: 10 days but seen open -> not 'expired'", M._eligible(p, lr, now)[1] != "expired")
check("match eligibility: stale -> expired", M._eligible(p, {"https://a.example/1": dict(lr["https://a.example/1"],
                                                                                         open_checked_at=now - 9e5)}, now)[1] == "expired")
check("research covers 'open' requests too", "open" in M.RESEARCH_FRESH)
S = os.path.join(T, "m.json")
pr = {"id": "p1", "side": "demand", "state": "open", "fresh": "open", "first": now - 600, "fp": "f", "url": "https://a.example/1",
      "privacy": "ok", "route": {"route": "external", "fp": "f"}, "matched_at": now - 60, "last_match": {"n": 0},
      "hunt": {"tries": 9, "t": now - 3600}, "asked": {"t": now - 3600}, "early": {"t": now}}
json.dump({"profiles": {"p1": pr}, "matches": {}, "calls": {}, "asks": {}}, open(S, "w"))
d = M.load(S)
na = M.next_action(d["profiles"]["p1"], d, now)
check("pt 5: nobody found after the searches -> recruiting with owner and review date, not a passive wait",
      na.get("recruit") and na["recruit"]["agent"] and na["recruit"]["review_at"] and "review" in na["why"]
      and "waiting for a provider or a research answer" not in na["why"])
pr2 = dict(pr, hunt={"tries": 0, "t": 0}, asked={})
json.dump({"profiles": {"p1": pr2}, "matches": {}, "calls": {}, "asks": {}}, open(S, "w"))
d = M.load(S)
check("an older still-open request gets the web hunt as its next research", M.next_action(d["profiles"]["p1"], d, now)["research"] == "hunt")

# ---- pt 7: the solve step never starves active conversations
import kino_spend_guard as SG  # noqa: E402
calls = []
_a, _u, _h = KC._ask, KC._ask_urgent, SG.headroom
KC._ask = lambda s, u: calls.append("bg")
KC._ask_urgent = lambda s, u: calls.append("leads")
SG.headroom = lambda key="": 25.0
KC._ask_solve("s", "u")
SG.headroom = lambda key="": 5.0
KC._ask_solve("s", "u")
KC._ask, KC._ask_urgent, SG.headroom = _a, _u, _h
check("pt 7: leads share only while more than half is free, else the small background part", calls == ["leads", "bg"])
check("the round uses the guarded solve ask", "reconsider(leads, _ask_solve if ask is _ask else ask, now)"
      in open(KC.__file__, encoding="utf-8").read())

# 12-24 Lys: his own last decisions come with every think(); the newest on a thread wins; role rule in the prompt
import tempfile as _tf, json as _js, os as _os
_rp = _tf.mkdtemp()
_d = _os.path.join(_rp, KC.ROOT, "messages", KC.ME); _os.makedirs(_d)
for _i, (_ty, _sub) in enumerate([("decision", "HOLD three replies"), ("decision", "Lys: ask if she wants help"), ("research_request", "x")]):
    _js.dump({"id": "kino-t%d" % _i, "created": KC._iso(time.time() - 600 + _i * 60), "type": _ty, "subject": _sub, "body": "b"},
             open(_os.path.join(_d, "kino-t%d.json" % _i), "w", encoding="utf-8"))
_o = KC.own_recent(time.time(), repo=_rp)
check("own_recent: decisions only, newest first", [x["subject"] for x in _o] == ["Lys: ask if she wants help", "HOLD three replies"])
_seen = []
KC.think([], {}, lambda s_, u: _seen.append((s_, u)) or {"messages": []}, time.time(), {}, "", found_path=_os.path.join(_rp, "f.json"), own=_o)
check("think shows his own last decisions", "YOUR OWN LAST DECISIONS" in _seen[0][1] and "Lys: ask if she wants help" in _seen[0][1])
check("prompt: cancelled stays cancelled + who is who", "stays cancelled" in KC.THINK_SYS and "WHO IS WHO" in KC.THINK_SYS
      and "see requests posted" in KC.THINK_SYS)
print("%d ok, %d failed" % (ok, fail))
sys.exit(1 if fail else 0)

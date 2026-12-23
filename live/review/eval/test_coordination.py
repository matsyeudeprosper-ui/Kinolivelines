"""test_coordination.py - kino_coordination offline (2026-12-19): a throwaway bare git repo + two clones (Kino's side and a
"partner" side playing Muse and Dot), synthetic leads in a temp store, a scripted model. Checks the message protocol (unique
append-only files in the sender's own directory, never overwritten), inbox rules (to kino/all, expiry, dedup, wrong
directory refused), findings kept on the lead, his decision messages, acknowledgements, intermediary reconsideration of
scope-only rejects (never a promise), feedback with reason categories, the scoreboard, safe push after a concurrent push,
and that a refused decision leaves the inbox for next round."""
import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "robots"))
import kino_coordination as KC   # noqa: E402
import kino_demand as KD         # noqa: E402

T = tempfile.mkdtemp(prefix="coordtest_")
KC.OFF = os.path.join(T, "kino_coordination.off")   # 12-23 test isolation: the off switch in temp, never the live one
_off_before = os.path.exists(KC.OFF)
KC.LOG = KD.LOG = os.path.join(T, "x.log")
NOW = 1_900_000_000.0
ok = fail = 0


def check(name, cond):
    global ok, fail
    print(("PASS " if cond else "FAIL ") + name)
    ok, fail = ok + bool(cond), fail + (not cond)


def g(repo, *a):
    return subprocess.run(["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@t.example"] + list(a),
                          capture_output=True, text=True)


BARE, KIN, PAR = (os.path.join(T, x) for x in ("bare.git", "kino", "partner"))
subprocess.run(["git", "init", "-q", "--bare", "-b", "main", BARE])
subprocess.run(["git", "clone", "-q", BARE, KIN])
g(KIN, "commit", "-q", "--allow-empty", "-m", "init")
g(KIN, "push", "-q", "-u", "origin", "main")
subprocess.run(["git", "clone", "-q", BARE, PAR])


def post(frm, **kw):
    """a partner writes a message into its own directory and pushes (as Muse / Dot would)"""
    m = KC.new_msg(now=NOW - 60, frm=frm, **kw)
    d = os.path.join(PAR, KC.ROOT, "messages", frm)
    os.makedirs(d, exist_ok=True)
    json.dump(m, open(os.path.join(d, m["id"] + ".json"), "w"))
    g(PAR, "add", "-A")
    g(PAR, "commit", "-q", "-m", "msg")
    g(PAR, "pull", "-q", "--rebase")
    g(PAR, "push", "-q")
    return m


STORE = os.path.join(T, "kino_demand.json")
LEADS = {
    "https://board.example/p/1": {"via": "radar", "radar_by": ["muse"], "radar_url": "https://board.example/p/1", "klass": "rejected",
                                  "klass_why": "nothing he sells fits", "found": NOW - 3600, "where": "web", "src": "radar_muse",
                                  "text": "need a supplier of 500 printed tote bags in Lyon"},
    "https://board.example/p/2": {"via": "radar", "radar_by": ["dot"], "radar_url": "https://board.example/p/2", "klass": "confirmed_hot",
                                  "klass_why": "confirmed", "found": NOW - 1800, "where": "web", "src": "radar_dot",
                                  "reach": {"state": "unreachable", "why": "only the board's own messages"}},
    "https://board.example/p/3": {"via": "radar", "radar_by": ["dot"], "klass": "noncommercial", "klass_why": "not asking anyone",
                                  "found": NOW - 900, "where": "web", "src": "radar_dot"},
    "https://board.example/p/4": {"via": "radar", "radar_by": ["muse"], "klass": "rejected", "klass_why": "already solved",
                                  "found": NOW - 900, "where": "web", "src": "radar_muse"},
}
KD._mut(lambda d: d["leads"].update(json.loads(json.dumps(LEADS))), STORE)

m1 = post("muse", to=["kino"], type_="finding", subject="tote bag suppliers", body="3 printers in Lyon quote 2.1-2.8 EUR/bag",
          lead_id="https://board.example/p/1", evidence=[{"url": "https://printer.example/quote", "note": "price list"}])
m2 = post("dot", to=["all"], type_="question", subject="why was p/2 not contacted?", body="it looked hot",
          lead_id="https://board.example/p/2")
m3 = post("dot", to=["muse"], type_="feedback", subject="for muse only", body="x")
m4 = post("dot", to=["kino"], type_="question", subject="old", body="expired", expires_h=0.001)
m4x = dict(m4, expires=KC._iso(NOW - 10))
json.dump(m4x, open(os.path.join(PAR, KC.ROOT, "messages", "dot", m4["id"] + ".json"), "w"))
fake = KC.new_msg(["kino"], "decision", "I am muse", "pretend", now=NOW - 30, frm="muse")
json.dump(fake, open(os.path.join(PAR, KC.ROOT, "messages", "dot", fake["id"] + ".json"), "w"))   # muse's id in dot's dir
g(PAR, "add", "-A")
g(PAR, "commit", "-q", "-m", "more")
g(PAR, "push", "-q")

calls = []


def ask(system, user):
    calls.append(system[:30])
    if system is KC.INTER_SYS:
        return {"items": [{"n": 1, "viable": True, "mode": "matchmaking", "provider_needed": "a tote-bag printer in Lyon",
                           "margin_view": "commission if agreed", "risks": "quality", "next_step": "3 quotes", "why": "real need"}]}
    ids = [l.split('"id": "')[1].split('"')[0] for l in user.splitlines() if '"id": "' in l]
    return {"messages": [{"to": ["muse"], "type": "acknowledgement", "subject": "got the quotes", "body": "thanks, using them",
                          "reply_to": next((i for i in ids if i.startswith("muse-")), None), "lead_id": "https://board.example/p/1"},
                         {"to": ["dot"], "type": "research_request", "subject": "find a contact for p/2",
                          "body": "an address printed on their own site", "lead_id": "https://board.example/p/2",
                          "priority": "high", "expires_hours": 48},
                         {"to": ["dot"], "type": "answer", "subject": "bad type becomes question", "body": "x"}],
            "lead_notes": [{"lead_id": "https://board.example/p/2", "note": "asked Dot for a contact"}]}


R = KC.round_(now=NOW, store=STORE, ask=ask, repo=KIN, opps={})
check("inbox: only new messages to kino/all, unexpired, in their sender's own directory", R["in"] == 2)
L = KD._j(STORE)["leads"]
check("a finding about a lead is kept on that lead", any(n.get("id") == m1["id"] for n in L["https://board.example/p/1"].get("partner_notes") or []))
iv = L["https://board.example/p/1"].get("intermediary") or {}
check("scope-only reject reconsidered as intermediary work (never offered, nothing promised)",
      iv.get("viable") is True and iv.get("mode") == "matchmaking" and not L["https://board.example/p/1"].get("qualified"))
check("a reject for another reason is not reconsidered", not L["https://board.example/p/4"].get("intermediary"))
mine = sorted(os.listdir(os.path.join(KIN, KC.ROOT, "messages", "kino")))
M = [json.load(open(os.path.join(KIN, KC.ROOT, "messages", "kino", f))) for f in mine]
check("his decision: 3 messages, each its own file named by its unique id", len(M) == 3 and all(f == m["id"] + ".json" for f, m in zip(mine, M)))
ack = next(m for m in M if m["type"] == "acknowledgement")
check("acknowledgement replies to the partner's message id", ack["reply_to"] == m1["id"])
req = next(m for m in M if m["type"] == "research_request")
check("research request carries lead, priority, expiry", req["lead_id"] == "https://board.example/p/2" and req["priority"] == "high"
      and req["expires"] and req["to"] == ["dot"] and req["from"] == "kino" and req["created"])
check("an unknown type becomes a question (never invented types)", any(m["type"] == "question" and m["subject"].startswith("bad") for m in M))
check("his own lead note kept", any(n.get("from") == "kino" for n in L["https://board.example/p/2"].get("partner_notes") or []))
g(PAR, "pull", "-q", "--rebase")
pub = os.path.join(PAR, KC.ROOT, "state", "kino-lead-feedback.json")
check("pushed: the partner side sees his messages + feedback", os.path.exists(pub) and len(os.listdir(os.path.join(PAR, KC.ROOT, "messages", "kino"))) == 3)
FB = {f["lead_id"]: f for f in json.load(open(pub))["leads"]}
check("feedback: a reason category for every lead",
      FB["https://board.example/p/1"]["category"] == "accepted" and FB["https://board.example/p/1"]["side"] == "intermediary" and FB["https://board.example/p/2"]["category"] == "contact"
      and FB["https://board.example/p/3"]["category"] == "intent" and FB["https://board.example/p/4"]["category"] == "timing")
check("feedback: intermediary view included", FB["https://board.example/p/1"]["feasibility"]["intermediary"]["mode"] == "matchmaking")
SB = json.load(open(os.path.join(PAR, KC.ROOT, "state", "kino-scoreboard.json")))["sources"]
check("scoreboard per source", SB["muse"]["judged"] == 2 and SB["dot"]["hot"] == 1 and SB["muse"]["intermediary_viable"] == 1)
check("verdicts file published too (radar/kino-verdicts.json)", os.path.exists(os.path.join(PAR, "radar", "kino-verdicts.json")))

n = len(calls)
R2 = KC.round_(now=NOW + 60, store=STORE, ask=ask, repo=KIN, opps={})
check("dedup: nothing read twice, no new decision without news", R2["in"] == 0 and len(calls) == n)

post("muse", to=["kino"], type_="recommendation", subject="search more in Spanish", body="es boards answer more")
open(os.path.join(KIN, "local_note.txt"), "w").write("not his business")
R3 = KC.round_(now=NOW + 120, store=STORE, ask=lambda s, u: None, repo=KIN, opps={})
check("a refused decision leaves the message unread for next round", R3["in"] == 1 and R3["out"] == 0)
R4 = KC.round_(now=NOW + 780, store=STORE, ask=ask, repo=KIN, opps={})
check("next round it is read (after the 10-min pause that follows a failed decision)", R4["in"] == 1 and R4["out"] == 3)
st = g(KIN, "status", "--porcelain").stdout
check("he commits only his own paths (an unrelated local file stays uncommitted)", "local_note.txt" in st)
g(PAR, "pull", "-q", "--rebase")
check("concurrent pushes from both sides: nothing lost", len(os.listdir(os.path.join(PAR, KC.ROOT, "messages", "kino"))) == 6
      and g(PAR, "log", "--oneline").stdout.count("\n") >= 6)
n = len(calls)
post("dot", to=["kino"], type_="acknowledgement", subject="thanks", body="noted", reply_to=M[0]["id"])
R5 = KC.round_(now=NOW + 840, store=STORE, ask=ask, repo=KIN, opps={})
check("an acknowledgement alone is read but never answered (no ping-pong)", R5["in"] == 1 and R5["out"] == 0 and len(calls) == n)
import kino_contact_find as CF
CF.GATES = os.path.join(T, "gates.json")
json.dump({"release": True, "dot_doorbell": "once"}, open(CF.GATES, "w"))
rang = []
post("dot", to=["kino"], type_="question", subject="ring?", body="please confirm")
R6 = KC.round_(now=NOW + 900, store=STORE, ask=ask, repo=KIN, opps={}, bell=lambda s, b: rang.append(s))
check("doorbell 'once': exactly one ping for his message to dot, subject = tag + id, then the switch turns off",
      len(rang) == 1 and rang[0].startswith("[KINO-BRIDGE-DOT] kino-") and json.load(open(CF.GATES))["dot_doorbell"] == "off")
post("dot", to=["kino"], type_="question", subject="ring again?", body="?")
KC.round_(now=NOW + 960, store=STORE, ask=ask, repo=KIN, opps={}, bell=lambda s, b: rang.append(s))
check("doorbell off: no more pings", len(rang) == 1)
json.dump({"release": True, "dot_doorbell": "on"}, open(CF.GATES, "w"))
rang2, bf = [], os.path.join(T, "bell.json")
ms = [{"id": "kino-a", "to": ["dot"], "type": "finding"}, {"id": "kino-b", "to": ["all"], "type": "acknowledgement"},
      {"id": "kino-c", "to": ["muse"], "type": "finding"}]
KC.doorbell(ms, send=lambda s_, b_: rang2.append((s_, b_)), rung_file=bf)
KC.doorbell(ms, send=lambda s_, b_: rang2.append((s_, b_)), rung_file=bf)
check("doorbell 'on': one ping per id ever (body = the id only, so Resend takes it), none for acknowledgements or others' messages",
      rang2 == [("[KINO-BRIDGE-DOT] kino-a", "kino-a")] and json.load(open(CF.GATES))["dot_doorbell"] == "on")
try:
    KC.write_files([dict(M[0])], KIN)
    check("a message file is never overwritten", False)
except FileExistsError:
    check("a message file is never overwritten", True)
check("the engineer's off switch is honoured on the live store (switch file in temp)",
      (open(KC.OFF, "a").close() or True) and KC.round_(now=NOW, ask=ask) == {"off": True})
if not _off_before:
    os.remove(KC.OFF)
print("%d passed, %d failed" % (ok, fail))

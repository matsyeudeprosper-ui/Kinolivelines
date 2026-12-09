"""2026-12-09 Universal Thread Intelligence (roadmap T1-T7) on kino_lifemem. Synthetic people, temp store, fake embeddings."""
import json, os, sys, tempfile, time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_lifemem as LM

T = tempfile.mkdtemp(prefix="thtest_")
LM.DB = os.path.join(T, "lm.sqlite")
LM.LOG = os.path.join(T, "lm.log")
LM.CONFIG = os.path.join(T, "none.json")
TOPICS = ["derivative", "free will", "bakery", "enzyme", "mother", "piano", "weather"]


def fake(texts):
    return [[1.0 if w in t.lower() else 0.01 for w in TOPICS] for t in texts]


LM.EMBED = fake
ok = fail = 0


def chk(c, m):
    global ok, fail
    ok, fail = ok + bool(c), fail + (not c)
    print(("ok   " if c else "FAIL ") + m)


D = 86400.0
now = time.time()
P, Q = "kctest_th_a", "kctest_th_b"

# --- a student's learning thread from readings (any field, nature in free words)
ids = LM.from_read(P, [{"id": "", "status": "new", "what": "learning derivative rules for the exam", "title": "Calculus",
                        "nature": "learning: calculus",
                        "entries": [{"type": "discussed", "who": "them", "text": "chain rule"},
                                    {"type": "mistake", "who": "them", "text": "forgot the inner derivative twice"},
                                    {"type": "question", "who": "them", "text": "why does the chain rule work?"}],
                        "stop": "stopped mid-exercise 4 (sin(3x^2))", "next": "redo exercise 4, then product rule",
                        "progress": "3/10"}], now=now - 20 * D)
s1 = ids[0]
C = LM.card(P, s1)
chk(C["title"] == "Calculus" and C["nature"] == "learning: calculus", "new thread: title + free-words nature kept")
chk(C["stop"]["text"].startswith("stopped mid-exercise 4"), "where it stopped is recorded")
chk(C["progress"] == {"done": 3, "of": 10}, "a real count becomes progress")
chk(len(C["open"]) == 1 and C["discussed"] and not C["demonstrated"], "covered vs demonstrated kept apart; open question")
qid = C["open"][0]["qid"]
LM.from_read(P, [{"id": s1, "status": "update", "what": "derivative", "progress": "about half",
                  "entries": [{"type": "demonstrated", "who": "them", "text": "chain rule"},
                              {"type": "answered", "who": "kino", "text": "composition of rates", "answers": qid}]}], now=now - 19 * D)
C = LM.card(P, s1)
chk(not C["open"] and C["demonstrated"] and not C["discussed"], "answer closes the named question; demonstrated replaces 'covered'")
chk(C["progress"] == {"done": 3, "of": 10}, "a vague 'about half' does not invent a percentage")

# --- a debate: positions by who; a change of mind keeps the old view and the reason
d = LM.from_read(P, [{"id": "", "status": "new", "what": "debate on free will", "nature": "debate: philosophy",
                      "entries": [{"type": "position", "who": "them", "text": "free will is an illusion"},
                                  {"type": "position", "who": "kino", "text": "compatibilism holds"},
                                  {"type": "fact", "who": "", "text": "Libet experiments measured readiness potentials"},
                                  {"type": "hypothesis", "who": "them", "text": "choices are fixed before awareness"}]}],
                 now=now - 180 * D)[0]
pid = [p for p in LM.card(P, d)["positions"] if p["who"] == "them"][0]["qid"]
LM.from_read(P, [{"id": d, "status": "update", "what": "free will",
                  "entries": [{"type": "revised", "who": "them", "replaces": pid,
                               "text": "was: an illusion; now: partly real; because the veto findings"}]}], now=now - 2 * D)
C = LM.card(P, d)
chk([p["who"] for p in C["positions"]] == ["kino"] and C["revised"], "revised view replaces the old position, the change is kept")
chk(C["facts"] and C["hypotheses"] and C["facts"][0]["kind"] == "fact", "facts and hypotheses stay apart")
txt = LM.card_text(P, d)
chk("changes of mind" in txt and "hypotheses (not established)" in txt and "you: compatibilism" in txt,
    "card text marks who holds what and which is a hypothesis")

# --- continue with Kino: the chosen thread is first in mind with its full card
chk(LM.focus(P, s1) and LM.focused(P) == s1, "focus set")
b = LM.block(P, "hello", now=time.time())
chk("THE THREAD THEY CHOSE TO CONTINUE" in b and "exercise 4" in b, "block carries the chosen thread's card (where it stopped)")
chk(LM.focused(P, now=time.time() + LM.FOCUS_S + 10) == "", "focus fades after its hours")
chk(s1 in LM.for_read(P, "hello"), "the reading sees the chosen thread id (continues it, never doubles)")

# --- a redirect: direction change recorded, new nature current
LM.from_read(P, [{"id": s1, "status": "redirect", "what": "derivative", "nature": "learning: integrals"}], now=now - D)
C = LM.card(P, s1)
chk(C["nature"] == "learning: integrals" and any("direction changed" in h["text"] for h in C["developments"]),
    "change of direction: new nature, the old one stays in history")

# --- connections
b2 = LM.from_read(P, [{"id": "", "status": "new", "what": "opening a bakery", "nature": "business"}], now=now - 10 * D)[0]
LM.from_read(P, [{"id": b2, "status": "update", "what": "bakery", "links": [s1, "s999"]}], now=now - 9 * D)
chk([l["to"] for l in LM.links(P, b2)] == [s1], "connects to an existing thread; an unknown id is ignored")

# --- missions linked by meaning, finished -> milestone (missions are not copied)
M = [{"id": "m1", "uid": "u", "what": "find bakery suppliers", "t": now - 8 * D, "status": "done", "end": now - 7 * D},
     {"id": "m2", "uid": "u", "what": "translate a contract", "t": now - 8 * D, "status": "open"}]
LM.focus(P, d)  # an old focus, but m1/m2 were not opened during it
LM._db().execute("UPDATE focus SET t=?", (now - 300 * D,)).connection.commit()
n = LM.sync_missions(P, "u", missions=M, now=now)
C = LM.card(P, b2)
chk(n == 1 and C["missions"] == ["m1"], "the bakery mission links to the bakery thread; the unrelated one does not")
chk(any(h["text"].startswith("mission finished") for h in C["milestones"]), "a finished linked mission lands as a milestone")
LM.sync_missions(P, "u", missions=M, now=now)
chk(sum(1 for h in LM.card(P, b2)["milestones"] if h["text"].startswith("mission finished")) == 1, "milestone lands once")

# --- member actions
chk(LM.rename(P, b2, "My bakery") and LM.card(P, b2)["title"] == "My bakery", "rename")
chk(LM.set_status(P, b2, "archived") and LM.card(P, b2)["status"] == "archived", "archive")
A = LM.attention(P, "nothing at all", now=now)
chk(b2 not in [x["sid"] for s, x, w, h in A], "an archived thread does not come to mind by itself")
A = LM.attention(P, "the bakery", now=now)
chk(b2 in [x["sid"] for s, x, w, h in A], "an archived thread still comes back when they bring it up")
LM.set_status(P, b2, "active")
ev = LM.add(P, "piano exam", kind="event", importance=4, expect_t=now - D, expect_what="how it went", t=now - 20 * D)
chk(ev in [x["sid"] for s, x, w, h in LM.attention(P, "x", now=now)], "a due follow-up comes to mind")
LM.set_proactive(P, ev, False)
chk(ev not in [x["sid"] for s, x, w, h in LM.attention(P, "x", now=now)], "proactive off: not brought up by Kino")
chk(ev in [x["sid"] for s, x, w, h in LM.attention(P, "my piano", now=now)], "proactive off: still there when they bring it up")
dup = LM.create(P, "Derivative revision", nature="learning")
chk(dup and LM.merge(P, s1, dup), "manual create + merge")
chk(dup not in [x["sid"] for x in LM.threads(P)] and any(h["kind"] == "merged" for h in LM.history(P, s1, 400)),
    "merged thread leaves the list, the merge is in the history")
H = [h for h in LM.history(P, d, 400) if h["kind"] in ("fact", "hypothesis")]
ns = LM.split(P, d, "Libet experiments", [h["n"] for h in H])
chk(ns and LM.card(P, ns)["facts"] and not LM.card(P, d)["facts"], "split moves the chosen entries to a new thread")
ex = LM.export(P)
chk(json.dumps(ex) and len(ex["threads"]) >= 4 and all("history" in t for t in ex["threads"]), "export: cards + full histories")
chk(LM.threads(P, q="bakery")[0]["sid"] == b2, "search by meaning")
H = LM.history(P, s1, 400)
e = [h for h in H if h["kind"] == "mistake"][0]
chk(LM.entry_fix(P, s1, e["n"], "forgot the inner derivative once") and
    [h for h in LM.history(P, s1, 400) if h["kind"] == "mistake"][0]["text"].endswith("once"), "member corrects one history line")
chk(not LM.entry_fix(Q, s1, e["n"], "x y z"), "another member cannot correct it")
chk(LM.entry_del(P, s1, e["n"]) and not [h for h in LM.history(P, s1, 400) if h["kind"] == "mistake"], "member erases one line")

# --- Kino's own threads: who heard it, and only what was said with them
LM.from_read(P, [{"whose": "kino", "status": "new", "what": "learning to compose piano pieces", "news": "my first melody",
                  "nature": "creative"}], now=now)
LM.from_read(Q, [{"whose": "kino", "status": "update", "what": "learning to compose piano pieces", "news": "a waltz now"}], now=now)
kp = LM.kino_threads_for(P)
chk(len(kp) == 1 and len(LM.kino_threads_for(Q)) == 1, "one Kino thread, heard by both (same thread by meaning)")
cp = LM.card(LM.KINO_P, kp[0]["sid"], viewer=P)
chk(any("first melody" in h["text"] for h in cp["developments"]) and not any("waltz" in h["text"] for h in cp["developments"]),
    "a member sees only what Kino said with THEM in his own thread")
chk(set(LM.heard_by(kp[0]["sid"])) == {P, Q}, "heard_by knows who to share a development with")

# --- shadow mode (capture_h3): typed fields kept, Kino's own life goes to his thread
R = "kctest_th_c"
cs = LM.capture_h3(R, [{"id": "h1", "status": "new", "what": "enzyme kinetics for the biology exam", "title": "Enzymes",
                        "nature": "learning: biology", "entries": [{"type": "fact", "who": "", "text": "Km is half Vmax"}],
                        "stop": "stopped at inhibitors", "links": ["h9"]},
                       {"whose": "kino", "status": "new", "what": "Kino learning piano harmony", "news": "a new chord"}],
                   None, [{"id": "h1", "what": "enzyme kinetics for the biology exam"}], now=now)
C = LM.card(R, cs[0]) if cs else {}
chk(C.get("title") == "Enzymes" and C.get("facts") and C.get("stop"), "shadow capture keeps title, typed entries, stop")
chk(len(cs) == 1 and R in [p for k in LM.kino_threads_for(R) for p in LM.heard_by(k["sid"])], "shadow: Kino's own life -> his thread")

# --- retrieval v2: people on situations, the conversation's people, chains, the people index
V = "kctest_th_v2"
v1 = LM.from_read(V, [{"status": "new", "what": "mother has a hospital check on her heart", "title": "Mum's heart",
                       "people": ["mother:Marie"]}], now=now - 9 * D)[0]
v2 = LM.from_read(V, [{"status": "new", "what": "thinking of moving closer to the family", "people": ["mother"]}],
                  now=now - 5 * D)[0]
v3 = LM.from_read(V, [{"status": "new", "what": "learning piano chords", "people": []}], now=now - 4 * D)[0]
chk(sorted(LM.people_of(V).get(v1, [])) == ["marie", "mother"], "people labels split + lowercased")
chk(any("move" in c or "moving" in c for c in LM.chain(V, v1)), "chain: same person -> connected situation")
chk("mother" in LM.people_line(V) and "piano" not in LM.people_line(V), "people index lists people only")
LM.mentioned(V, ["mother"], now)
chk(LM.in_talk(V, now) == ["mother"], "the conversation's people are kept")
A = LM.attention(V, "", now, cap=3)
chk(A and A[0][1]["sid"] in (v1, v2) and "about someone the conversation is about" in A[0][2], "people of the talk lift their situations")
chk(LM.in_talk(V, now + LM.MENT_S + 5) == [], "the conversation's people fade")
LM.merge(V, v1, v2)
chk("mother" in LM.people_of(V).get(v1, []) and v2 not in LM.people_of(V), "merge carries the people")
LM.forget(V, v1)
chk(v1 not in LM.people_of(V), "forget erases the people links")
LM.forget_person(V)
chk(LM.in_talk(V, now) == [] and not LM.people_of(V), "forget_person erases the conversation's people too")

# --- reciprocal continuity (point 3): what each person knows of Kino's life, how they took it, his real news since
RA, RB = "kctest_th_ra", "kctest_th_rb"
kr = LM.from_read(RA, [{"status": "new", "whose": "kino", "what": "Kino is learning to play piano by ear", "title": "Piano by ear",
                        "news": "told them he got the first tune", "reaction": "encouraged"}], now=now - 6 * D)
ksid = LM.kino_threads_for(RA)[0]["sid"]
LM.kino_from_read(RB, {"id": ksid, "what": "Kino is learning to play piano by ear", "news": "B said it is a waste of time",
                       "reaction": "challenged"}, now - 5 * D)
chk(LM.self_news("played a whole piano piece by ear for the first time", "milestone", title="Piano by ear", t=now - 2 * D) == ksid,
    "self_news files a verified development into the right thread of his")
ka, kb = LM.kino_block(RA, now), LM.kino_block(RB, now)
chk("encouraged you" in ka and "whole piano piece" in ka, "A: knows the thread, encouraged, sees the real news since")
chk("challenged you" in kb and "whole piano piece" in kb, "B: challenged, sees the same verified news")
chk("waste of time" not in ka, "A never sees what was said with B")
chk(LM.kino_block("kctest_th_nobody", now) == "", "someone who never heard of it sees nothing")
LM.kino_from_read(RA, {"id": ksid, "what": "Kino is learning to play piano by ear", "news": "told A about the whole piece"}, now - D)
chk("since then" not in LM.kino_block(RA, now), "once told again, the news is no longer new for them")

# --- privacy: scope and deletion propagate
chk(all(t["sid"] for t in LM.threads(Q)) and not LM.threads(Q), "member B has no threads of A")
chk(LM.card(Q, s1) == {}, "member B cannot open A's thread by id")
chk(LM.forget(P, b2) and not LM.links(P, b2) and b2 not in [t["sid"] for t in LM.threads(P)], "forget erases links too")
LM.forget_person(P)
chk(not LM.threads(P) and P not in LM.heard_by(kp[0]["sid"]), "forget_person: their threads and told links go")
chk(not any("first melody" in h["text"] for h in LM.history(LM.KINO_P, kp[0]["sid"], 400)),
    "forget_person: what they said inside Kino's thread goes too")
chk(LM.focused(P) == "", "forget_person: focus goes")
print("RESULT %s (%d ok, %d fail)" % ("OK" if not fail else "FAIL", ok, fail))

"""offline test of kino_after (the merged after-reply read) - 2026-12-09.
No model call, no network: robot_warm is never imported (a stub W answers), every store is a temp file, every module lock is a
local threading.RLock, side-effect modules (rumination, inner, wisdom, ...) are stubs. Synthetic members only.
Run:  python -X utf8 review/eval/test_after_merged.py   (from C:/Projects/KinoliveLines/live)"""
import importlib.util
import io
import json
import os
import shutil
import sys
import tempfile
import threading
import types

LIVE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ROBOTS = os.path.join(LIVE, "robots")
sys.path.insert(0, ROBOTS)
BAK = os.environ.get("AFTER_BAK", "")                  # the modules as they were before the refactor (equivalence check)
ok = [0, 0]


def t(c, name):
    ok[0 if c else 1] += 1
    print(("ok   " if c else "FAIL ") + name, flush=True)


# ------------------------------------------------------------------ stubs (never the live engines)
REC = {}


def reset_rec():
    REC.clear()
    REC.update({"stirs": [], "klog": [], "bets": [], "tickets": [], "found": [], "web": [], "mq_cb": []})


reset_rec()
RUN = {"default": True}                                # effort ticket answer, per kind (default run)
WAYS = {}
PSY = {"persons": {}}


def stub(name, **attrs):
    m = types.ModuleType(name)
    m.__dict__.update(attrs)
    sys.modules[name] = m
    return m


assert "robot_warm" not in sys.modules
stub("robot_warm")                                     # importing it by mistake gives an empty module: no model can be called
stub("kino_rumination", stir=lambda person, kind, what, w=None: REC["stirs"].append((person, kind, what)))
stub("kino_inner", feelings=lambda uid=None: [], feel=lambda *a, **k: None, mood_nudge=lambda *a, **k: None)
stub("kino_belief", add=lambda uid, cid, b: REC["bets"].append((uid, cid, b)))
stub("kino_one", _log=lambda cid, kind, msg: REC["klog"].append((cid, kind, msg)),
     transcript=lambda msgs, n=40, lang="fr": "\n".join("%s: %s" % (m.get("role"), m.get("text")) for m in list(msgs)[-n:]))
stub("kino_world", person_record=lambda person, n=3: "")
stub("kino_ways", entries=lambda person: list(WAYS.get(person, [])))
stub("kino_recall", scores=lambda say, items, wait_s=0: None)
stub("kino_wisdom", experience=lambda *a, **k: None)
stub("kino_ablate", on=lambda p: True)
stub("kino_psyche", _load=lambda: PSY)
stub("kino_effort", worth=lambda kind, uid, cid, since=0.0, **k: (REC["tickets"].append((kind, uid, cid)) or
                                                                   {"run": RUN.get(kind, RUN["default"]), "kind": kind, "uid": uid, "cid": cid}),
     found=lambda tk, yes, what="": REC["found"].append((tk["kind"], tk["uid"], bool(yes))))
stub("kino_web", search=lambda q, n=5: (REC["web"].append(q) or []), fetch=lambda url, n=2500: "")

import kino_witness as KWt, kino_introspect as KIp, kino_conflict as KCf, kino_depth as KDa, kino_beliefs as KBl, kino_debate as KDb
import kino_after as KA

MODS = {"kino_witness": KWt, "kino_introspect": KIp, "kino_depth": KDa, "kino_beliefs": KBl, "kino_debate": KDb}
TMP = []


def world(cfg=None):
    """a fresh, empty, private world: temp stores, local locks, config"""
    d = tempfile.mkdtemp(prefix="after_")
    TMP.append(d)
    for name, M in MODS.items():
        if hasattr(M, "STORE"):
            M.STORE = os.path.join(d, name + ".json")
        if hasattr(M, "LOG"):
            M.LOG = os.path.join(d, name + ".log")
        if hasattr(M, "_LK"):
            M._LK = threading.RLock()
        if hasattr(M, "_BUSY"):
            M._BUSY.clear()
    KA.CONFIG = os.path.join(d, "kino_economy_config.json")
    KA.SHADOW_LOG = os.path.join(d, "kino_after_shadow.jsonl")
    KA.LOG = os.path.join(d, "kino_after.log")
    KA.HERE = d                                        # the analysers' own logs (kino_depth.log...) go here too
    if cfg is not None:
        json.dump(cfg, io.open(KA.CONFIG, "w", encoding="utf-8"))
    reset_rec()
    RUN.clear()
    RUN["default"] = True
    WAYS.clear()
    PSY["persons"] = {}
    return d


def store(M):
    try:
        return json.load(io.open(M.STORE, encoding="utf-8"))
    except Exception:
        return {}


# ------------------------------------------------------------------ canned answers (what each check would say)
WIT = {"did": "it warmed me", "notice": "they trusted me with it", "stake": "being useful", "feel": "warmth", "lean": "stay close",
       "weight": 0.7}
INTRO = {"describes": True, "missing": [], "invented": ["calm"], "unmeasured": []}
MQ = {"misquote": True, "which": "risk per trade", "theirs": "never more than one percent", "why": "I said two percent"}
SIMA = {"they_feel": "a bit hurt", "valence": -0.7, "they_reply": "ok...", "risk": "too blunt", "tags": ["advice", "life", "nonsense"]}
BEL = {"stances": [{"claim": "patience beats speed when the market is thin", "topic": "trading", "firmness": 0.7, "about_them": False}],
       "bets": [{"text": "gold ends the week higher", "p": 0.6, "resolves": "friday"}]}
DEB = {"discussion": True, "topic": "risk", "his": "small risk", "theirs": "bigger risk", "best_his": "survival", "best_theirs": "growth",
       "conceded": "", "open": "", "deeper": "", "their_money": True, "facts": [], "claims": []}
ALL = {"witness": WIT, "introspect": INTRO, "misquote": MQ, "landing": SIMA, "beliefs": BEL, "debate": DEB}


class W(object):
    """a stub model: answers by which prompt it is shown"""

    def __init__(self, merged=None, parts=None, raise_merged=False):
        self.calls, self.merged, self.parts, self.raise_merged, self.mt = [], merged, dict(ALL if parts is None else parts), raise_merged, None
        self.lk = threading.Lock()

    def member_turn(self, f):
        self.mt = f

    def ask_json(self, system, user, models=(), timeout=0, log=None, warm=True, **k):
        with self.lk:
            self.calls.append((system, user, tuple(models)))
        if system == KA.system():
            if self.raise_merged:
                raise RuntimeError("model down")
            return self.merged(user) if callable(self.merged) else self.merged
        by = {KWt.WATCH: "witness", KIp.SYSTEM: "introspect", KCf.QUOTE: "misquote", KDa.SIM: "landing", KBl.SYSTEM: "beliefs",
              KDb.READ: "debate"}
        p = by.get(system)
        return json.loads(json.dumps(self.parts.get(p))) if p in self.parts else None

    def kinds(self):
        by = {KWt.WATCH: "witness", KIp.SYSTEM: "introspect", KCf.QUOTE: "misquote", KDa.SIM: "landing", KBl.SYSTEM: "beliefs",
              KDb.READ: "debate", KA.system(): "MERGED"}
        return [by.get(s, "?") for s, u, m in self.calls]


NOW = 1765300000.0


def member(n):
    """a synthetic member (kctest...), their chat, and a long message of Kino's"""
    uid, cid = "kctest_after_%s" % n, "kctest_after_%s_1" % n
    msgs = [{"role": "user", "t": NOW - 400, "text": "member %s: what risk should I take per trade?" % n},
            {"role": "ai", "t": NOW - 390, "text": "Tell me your account size first."},
            {"role": "user", "t": NOW - 30, "text": "member %s: ten thousand, and I want to go faster honestly" % n}]
    say = ("Member %s, with ten thousand I would keep it at two percent per trade, and I am calm about it: patience beats speed "
           "when the market is thin." % n)
    return uid, cid, msgs, say


def run(Wm, n, mode="on", landing=True, person=None, readout="feelings: calm 0.10 (no cause recorded)"):
    uid, cid, msgs, say = member(n)
    return KA.run_turn(Wm, uid, person or uid, cid, say, msgs, lang="en", mode=mode, since=NOW - 30, landing=landing,
                       readout=(lambda: readout), on_misquote=lambda mq: REC["mq_cb"].append((cid, mq)), now=NOW,
                       search=lambda q, n=5: (REC["web"].append(q) or []), fetch=lambda u, n=2500: "")


def strip_t(x):
    if isinstance(x, dict):
        return {k: strip_t(v) for k, v in x.items() if k not in ("t", "last", "since")}
    if isinstance(x, list):
        return [strip_t(v) for v in x]
    return x


# ================================================================== 1 the switch
world()
t(KA.mode() is None and KA.take("u", "c") is None, "config absent: off, the server's old blocks run")
world({"after_merged": "off"})
t(KA.take("u", "c") is None, "after_merged off: off")
world({"after_merged": True})
t(KA.take("u", "c") == "on", "after_merged true: on")
world({"after_merged": "on"})
t(KA.take("u", "c") == "on" and KA.models() == ("sonnet",), "after_merged on: on, default model sonnet")
world({"after_merged": "shadow", "after_shadow_pct": 30})
t(KA.take("u", "c", rnd=lambda: 0.29) == "shadow" and KA.take("u", "c", rnd=lambda: 0.31) is None, "shadow: only after_shadow_pct % of turns")
world({"after_merged": "maybe", "after_models": ["haiku", "sonnet"]})
t(KA.take("u", "c") is None and KA.models() == ("haiku", "sonnet"), "unknown value = off; after_models read")
world({"after_models": ["gpt"]})
t(KA.models() == ("sonnet",), "an unknown model name falls back to sonnet")

# ================================================================== 2 the refactor changed nothing (old module vs new module)
if BAK and os.path.isdir(BAK):
    def load_old(name):
        path0, mods0 = list(sys.path), set(sys.modules)
        spec = importlib.util.spec_from_file_location("old_" + name, os.path.join(BAK, name + ".py"))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        sys.path[:] = path0                            # an old module may put its own folder first: the live code stays first
        for k in set(sys.modules) - mods0:
            if os.path.dirname(os.path.abspath(getattr(sys.modules[k], "__file__", "") or "x")) == os.path.abspath(BAK):
                sys.modules.pop(k, None)
        return m

    pairs = {n: (load_old(n), M) for n, M in list(MODS.items()) + [("kino_conflict", KCf)]}

    def same_run(name, fn):
        res = []
        for M in pairs[name]:
            d = world()
            if hasattr(M, "STORE"):
                M.STORE = os.path.join(d, name + ".json")
            if hasattr(M, "LOG"):
                M.LOG = os.path.join(d, name + ".log")
            if hasattr(M, "_LK"):
                M._LK = threading.RLock()
            if hasattr(M, "_BUSY"):
                M._BUSY.clear()
            WAYS["pA"] = [{"topic": "risk per trade", "said": "never more than one percent", "t": NOW - 99}]
            Wm = W(merged=None)
            r = fn(M, Wm)
            res.append((Wm.calls, strip_t(r), strip_t(store(M)) if hasattr(M, "STORE") else None, list(REC["bets"])))
        return res[0] == res[1], res

    uid, cid, msgs, say = member("eq")
    e, _ = same_run("kino_witness", lambda M, Wm: M.watch(Wm, "pA", uid, "talk", "a: hi\nb: hello there", now=NOW))
    t(e, "witness.watch: same prompt, same result, same store as before the refactor")
    e, _ = same_run("kino_witness", lambda M, Wm: M.caught("pA", uid, dict(WIT), now=NOW))
    t(e, "witness.caught (stream): unchanged")
    e, _ = same_run("kino_introspect", lambda M, Wm: M.check(Wm, "pA", say, "calm 0.1"))
    t(e, "introspect.check: unchanged")
    e, _ = same_run("kino_conflict", lambda M, Wm: M.misquote(Wm, "pA", say))
    t(e, "conflict.misquote: unchanged")
    e, _ = same_run("kino_depth", lambda M, Wm: M.simulate(Wm, "mood: tired", "a: hi", say, lived="they laughed last time"))
    t(e, "depth.simulate: unchanged")
    e, _ = same_run("kino_beliefs", lambda M, Wm: M.harvest(Wm, "pA", cid, say, "what risk?"))
    t(e, "beliefs.harvest: unchanged")
    e, _ = same_run("kino_debate", lambda M, Wm: M.after_exchange(Wm, cid, "a: x\nb: y", "I disagree, a bigger risk is better",
                                                                  search=lambda q, n=5: [], fetch=lambda u, n=0: "", now=NOW))
    t(e, "debate.after_exchange: unchanged")
else:
    print("(skip: set AFTER_BAK to the pre-refactor copies to compare old and new modules)")

# ================================================================== 3 the merged read, on
world({"after_merged": "on"})
WAYS["kctest_after_A"] = [{"topic": "risk per trade", "said": "never more than one percent", "t": NOW - 99}]
Wm = W(merged=dict(ALL))
o = run(Wm, "A")
uidA, cidA = "kctest_after_A", "kctest_after_A_1"
t(Wm.kinds() == ["MERGED"], "on: ONE model call for the whole turn (was %d)" % len(o["parts"]))
t(sorted(o["merged"]) == sorted(KA.PARTS) and not o["fallback"], "all six parts answered by the merged read, none fell back")
t(Wm.calls[0][2] == ("sonnet",) and Wm.mt is True, "on the configured model, as part of the member's turn")
u = Wm.calls[0][1]
t(all(("=== INPUT %s ===" % p) in u for p in ("witness", "introspect", "misquote", "landing", "beliefs")) and "ANSWER THESE PARTS" in u
  and "never more than one percent" in u and "calm 0.10" in u, "the message carries each part's own input (notebook, readout, ...)")
t(u.count("patience beats speed") == 1, "his message is in it once")
mom = store(KWt).get("moments") or []
t(len(mom) == 1 and mom[0]["person"] == uidA and mom[0]["kind"] == "talk" and mom[0]["feel"] == "warmth"
  and float((store(KWt).get("last") or {}).get(uidA + ":talk") or 0) == NOW, "witness: kept as a talk moment, rate clock set")
ist = store(KIp).get(uidA) or {}
t(ist.get("checked") == 1 and ist.get("invented") == 1 and ist.get("after") == 1, "introspect: counted as before")
t(REC["mq_cb"] and REC["mq_cb"][0][0] == cidA and REC["mq_cb"][0][1]["why"] == "I said two percent", "misquote: the correction is asked")
kinds = [k for c, k, m in REC["klog"]]
t({"MISQUOTE_AFTER", "INTROSPECT_AFTER", "IMAGINE_AFTER"} <= set(kinds), "the same chat-log lines as the server wrote")
t(sorted(k for p, k, w in REC["stirs"]) == ["imagine", "introspect", "misquote"] and all(p == uidA for p, k, w in REC["stirs"]),
  "rumination stirred for him, about this member")
bl = [x for x in store(KBl).get("items") or [] if x.get("claim", "").startswith("patience")]
t(len(bl) == 1 and bl[0]["src"] == uidA and bl[0]["uid"] is None and REC["bets"] and REC["bets"][0][0] == uidA,
  "beliefs: the stance and the bet kept through kino_beliefs.apply")
t((store(KDb).get(cidA) or {}).get("discussion") is True and (store(KDb).get(cidA) or {}).get("topic") == "risk", "debate: where it stands kept")
t(sorted(k for k, u_, y in REC["found"]) == ["introspect", "landing", "witness"] and all(y for k, u_, y in REC["found"]),
  "effort: each ticket told what it found")
t(KA.misquote_event(MQ) == ("YOU MISQUOTED THEM - in the message you just sent you restated their instruction (%s) differently from "
                            "their newest word: %s. Their newest wording: \"%s\". Put it right now, briefly and in your own words, "
                            "then go on. Whatever that message already did (an email, a post, an order) is done - do not do it "
                            "again." % (MQ["which"], MQ["why"], MQ["theirs"])),   # 12-22 c5cee8d3: the fix turn never redoes actions
  "the correction note: the server's exact words")

# ================================================================== 4 field mapping: merged answer == the same answers through the old calls
snap = {"wit": strip_t(store(KWt)), "intro": store(KIp), "bel": strip_t(store(KBl)), "deb": strip_t(store(KDb)),
        "klog": sorted(REC["klog"]), "stirs": sorted(REC["stirs"]), "mq": REC["mq_cb"], "bets": REC["bets"], "found": sorted(REC["found"])}
world({"after_merged": "on"})
WAYS["kctest_after_A"] = [{"topic": "risk per trade", "said": "never more than one percent", "t": NOW - 99}]
Wf = W(merged=None)                                    # the merged call fails -> every part through its old call, same answers
o2 = run(Wf, "A")
t(sorted(o2["fallback"]) == sorted(KA.PARTS) and not o2["merged"], "merged call failed: every part fell back to its old call")
t(sorted(Wf.kinds()) == sorted(["MERGED"] + list(KA.PARTS)), "fallback: one try, then the six old calls")
t(strip_t(store(KWt)) == snap["wit"], "mapping witness: identical store")
t(store(KIp) == snap["intro"], "mapping introspect: identical counts")
t(strip_t(store(KBl)) == snap["bel"] and REC["bets"] == snap["bets"], "mapping beliefs: identical store and bets")
t(strip_t(store(KDb)) == snap["deb"], "mapping debate: identical store")
t(sorted(REC["klog"]) == snap["klog"] and sorted(REC["stirs"]) == snap["stirs"] and REC["mq_cb"] == snap["mq"]
  and sorted(REC["found"]) == snap["found"], "mapping: identical logs, rumination, correction, effort")

# ================================================================== 5 fallback per part
world({"after_merged": "on"})
WAYS["kctest_after_A"] = [{"topic": "risk per trade", "said": "never more than one percent", "t": NOW - 99}]
part = dict(ALL)
part.pop("landing")
part["witness"] = {"notice": "no 'did' key"}           # lacks what its check needs
Wp = W(merged=part)
o3 = run(Wp, "A")
t(sorted(o3["fallback"]) == ["landing", "witness"] and sorted(Wp.kinds()) == ["MERGED", "landing", "witness"],
  "a part left out or malformed falls back alone (%s)" % ",".join(o3["fallback"]))
t(len(store(KWt).get("moments") or []) == 1 and any(k == "IMAGINE_AFTER" for c, k, m in REC["klog"]), "and its work is still done")
world({"after_merged": "on"})
Wr = W(merged=None, raise_merged=True)
o4 = run(Wr, "A")
t(len(o4["fallback"]) == len(o4["parts"]) > 0, "merged call raised: everything fell back, nothing lost")
world({"after_merged": "on"})
Wn = W(merged=["not", "a", "dict"])
o5 = run(Wn, "A")
t(len(o5["fallback"]) == len(o5["parts"]), "merged answer not an object: everything fell back")

# ================================================================== 6 gates are the same as before
world({"after_merged": "on"})
RUN["landing"] = False
RUN["witness"] = False
Wg = W(merged=dict(ALL))
o6 = run(Wg, "A", landing=True)
t("landing" not in o6["parts"] and "witness" not in o6["parts"] and "introspect" in o6["parts"], "an effort ticket that says no: part skipped")
t("misquote" not in o6["parts"], "no notebook: no misquote part")
world({"after_merged": "on"})
o7 = run(W(merged=dict(ALL)), "A", landing=False)
t("landing" not in o7["parts"], "landing not asked by the server (haiku / correction / auto order): skipped")
o8 = run(W(merged=dict(ALL)), "A")
t("witness" not in o8["parts"], "witness: second turn inside 90 s is not watched again")
world({"after_merged": "on"})
uid, cid, msgs, say = member("S")
o9 = KA.run_turn(W(merged=dict(ALL)), uid, uid, cid, "ok merci", msgs, lang="en", mode="on", since=NOW, landing=False,
                 readout=lambda: "", now=NOW)
t(not set(o9["parts"]) & {"introspect", "misquote", "beliefs"}, "a short message: no introspect / misquote / beliefs")
world({"after_merged": "on"})
o10 = run(W(merged={}), "A")
t(set(o10["fallback"]) == set(o10["parts"]), "empty answer: fall back")

# ================================================================== 7 shadow
world({"after_merged": "shadow", "after_shadow_pct": 100})
WAYS["kctest_after_A"] = [{"topic": "risk per trade", "said": "never more than one percent", "t": NOW - 99}]
mg = dict(ALL)
mg["misquote"] = {"misquote": False}                   # the merged read disagrees on one part
mg["landing"] = dict(SIMA, valence=-0.5)
Ws = W(merged=mg)
os_ = run(Ws, "A", mode="shadow")
t(sorted(Ws.kinds()) == sorted(["MERGED"] + list(KA.PARTS)), "shadow: the six old calls AND one merged call")
t(len(store(KWt).get("moments") or []) == 1 and len([x for x in store(KBl).get("items") or []]) == 1 and len(REC["mq_cb"]) == 1,
  "shadow: the work is kept ONCE (the old calls'), the merged read is dry")
rows = [json.loads(l) for l in io.open(KA.SHADOW_LOG, encoding="utf-8")]
r0 = rows[0] if rows else {}
t(len(rows) == 1 and r0.get("merged_ok") and set(r0.get("agree") or {}) == set(KA.PARTS), "shadow row written, every part compared")
ag = r0.get("agree") or {}
t(ag.get("misquote", {}).get("same") is False and ag.get("introspect", {}).get("same") is True
  and ag.get("witness", {}).get("same_feel") is True and ag.get("landing", {}).get("v_diff") == 0.2
  and ag.get("landing", {}).get("bad") == [True, True] and ag.get("debate", {}).get("same") is True
  and ag.get("beliefs", {}).get("new") == [1, 1], "agreement fields right (misquote disagrees, others agree, valence diff 0.2)")
line = io.open(KA.SHADOW_LOG, encoding="utf-8").read()
t("patience" not in line and "ten thousand" not in line and "kctest_after_A" not in line and "two percent" not in line,
  "shadow log holds no member text and no chat id (hashed)")
rp = KA.report(KA.SHADOW_LOG)
t(rp["turns"] == 1 and rp["misquote"]["agree"] == 0.0 and rp["introspect"]["agree"] == 1.0, "report() sums agreement per part")
world({"after_merged": "shadow"})
Wsf = W(merged=None)
osf = run(Wsf, "A", mode="shadow")
rows = [json.loads(l) for l in io.open(KA.SHADOW_LOG, encoding="utf-8")]
t(rows and rows[0]["merged_ok"] is False and len(store(KWt).get("moments") or []) == 1, "shadow with a failed merged call: logged, work done")

# ================================================================== 8 isolation: A's turn never writes B's things
world({"after_merged": "on"})
WAYS["kctest_after_A"] = [{"topic": "risk per trade", "said": "never more than one percent", "t": NOW - 99}]


def answer_for(user):
    a = json.loads(json.dumps(ALL))
    if "Member B" in user:
        a["witness"]["feel"] = "curiosity"
        a["beliefs"]["stances"][0]["claim"] = "member B view: speed matters less than sleep"
        a["beliefs"]["stances"][0]["about_them"] = True
        a["debate"]["topic"] = "B topic"
    return a


Wi = W(merged=answer_for)
run(Wi, "A")          # one after the other: the stores' own file writes are not what is tested here (Windows replace races)
run(Wi, "B")
uB, cB = "kctest_after_B", "kctest_after_B_1"
uA_ = [c for c in Wi.calls if "Member A" in c[1]]
uB_ = [c for c in Wi.calls if "Member B" in c[1]]
t(len(uA_) == 1 and len(uB_) == 1 and "never more than one percent" not in uB_[0][1] and "Member A" not in uB_[0][1]
  and "member A" not in uB_[0][1], "B's prompt holds nothing of A (no notebook, no words)")
mom = store(KWt).get("moments") or []
t(sorted((m["person"], m["feel"]) for m in mom) == [(uidA, "warmth"), (uB, "curiosity")], "witness: each moment under its own member")
t(set(store(KIp)) == {uidA, uB} and store(KIp)[uB].get("checked") == 1 and store(KIp)[uidA].get("checked") == 1,
  "introspect: counted per member")
bi = {x["claim"]: x for x in store(KBl).get("items") or []}
t(bi["member B view: speed matters less than sleep"]["uid"] == uB and bi["member B view: speed matters less than sleep"]["src"] == uB
  and bi["patience beats speed when the market is thin"]["src"] == uidA, "beliefs: B's private stance is B's, never A's")
t(store(KDb)[cB]["topic"] == "B topic" and store(KDb)[cidA]["topic"] == "risk", "debate: per chat")
t([c for c, mq in REC["mq_cb"]] == [cidA], "misquote: only A (B has no notebook) - B is never told A's rule")
t(all(p == {"A": uidA, "B": uB}[w.split("Member ")[1][0]] for p, k, w in REC["stirs"] if "Member" in w) and
  sorted({p for p, k, w in REC["stirs"]}) == sorted({uidA, uB}), "rumination per member")
t(all(u_ in (uidA, uB) for k, u_, c_ in REC["tickets"]) and all((u_ == uidA) == (c_ == cidA) for k, u_, c_ in REC["tickets"]),
  "effort tickets carry the right member and chat")

# ================================================================== 9 kino_read glance: never blanks what it does not ask
try:
    import kino_person as KP, kino_read as KR
    assert os.path.dirname(os.path.abspath(KR.__file__)) == ROBOTS, KR.__file__
    d = world()
    KP.STORE = os.path.join(d, "kino_person.json")
    if hasattr(KP, "_LK"):
        KP._LK = threading.RLock()
    KR.quick_model = lambda: "haiku"
    U, C = "kctest_after_G", "kctest_after_G_1"
    chat = {"id": C, "msgs": [{"role": "user", "t": NOW - 5, "text": "hi, long day"}]}
    KP.set_read(U, C, {"mood": "calm", "energy": "medium", "engaged": "high", "humour": "dry"}, t=NOW - 100)

    class WG(object):
        def ask_json(self, system, user, models=(), timeout=0, log=None, warm=True, **k):
            return {"mood": "worn out", "valence": -0.4, "reaching_for": "to be heard", "on_his_mind": "his day",
                    "calls_for_answer": "yes", "next_move": "listen", "weight": 0.5}

        def member_turn(self, f):
            pass

    KR.quick(WG(), U, chat)
    raw = json.dumps(json.load(io.open(KP.STORE, encoding="utf-8")))
    rd = None

    def find(x):
        global rd
        if isinstance(x, dict):
            if C in x and isinstance(x[C], dict) and "mood" in x[C]:
                rd = x[C]
            for v in x.values():
                find(v)

    find(json.load(io.open(KP.STORE, encoding="utf-8")))
    t(rd is not None and rd.get("mood") == "worn out" and rd.get("energy") == "medium" and rd.get("engaged") == "high"
      and rd.get("humour") == "dry", "glance: mood updated, the full read's energy / engaged kept (was blanked)")
except Exception as e:
    t(False, "glance test raised %r" % e)

for d in TMP:
    shutil.rmtree(d, ignore_errors=True)
print("RESULT %s (%d ok, %d fail)" % ("OK" if not ok[1] else "FAIL", ok[0], ok[1]))

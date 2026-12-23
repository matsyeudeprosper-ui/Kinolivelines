"""test_delegate.py - kino_delegate offline (2026-12-19): capability registry + asynchronous jobs through a throwaway git repo
(bare + Kino's clone + a partner clone), synthetic leads and costs in temp files, a scripted model. Checks discovery
(own-name files only, stale / unavailable flagged), routing by measurements (no hardcoded assistant), explicit choices
honoured only when capable, unique append-only job files, status checks with no model call, bounded results, automatic and
Kino's own quality, timeouts, cancel, jobs to Kino answered from his records, his own queue, measured local cost, metrics
and savings, his capability document published only on change, and the full coordination round (a job given, a result
coming back to his next decision, never waiting)."""
import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "robots"))
import kino_delegate as DL       # noqa: E402
import kino_coordination as KC   # noqa: E402
import kino_demand as KD         # noqa: E402

T = tempfile.mkdtemp(prefix="delegtest_")
KC.LOG = KD.LOG = DL.LOG = os.path.join(T, "x.log")
NOW = 1_900_000_000.0
DL.FIT_ASK = lambda s, u: {"fits": True, "why": ""}     # the rule reader is scripted (never a real model in tests)
DL.MEDIA = os.path.join(T, "media_default")             # 12-23 test isolation: never the live delegated_media folder
# 12-23 test isolation: kino_coordination._dl() reloads kino_delegate every round / chat_job / mission_job, which put MEDIA
# back on the live folder and FIT_ASK back on the real model. Keep this test's settings across those reloads.
DL.PICK_ANY = lambda s, u: None     # the any-teammate reader too: "no pick" (what the old, guard-blocked model call gave)
_KEEP = ("MEDIA", "FIT_ASK", "PICK_ANY", "LOG")
_dl_real = KC._dl


def _dl_keep():
    keep = {k: getattr(DL, k) for k in _KEEP}
    m = _dl_real()
    for k, v in keep.items():
        setattr(DL, k, v)
    return m


KC._dl = _dl_keep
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


def put(repo, rel, body):
    p = os.path.join(repo, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(body, open(p, "w", encoding="utf-8"))


def cap(agent, types, verified=NOW - 600, **kw):
    d = {"schema_version": 1, "agent": agent, "kind": "assistant", "available": True, "last_verified": DL._iso(verified),
         "task_types": [{"type": t, "description": "x", "est_turnaround_min": m} for t, m in types],
         "concurrency": {"max_parallel": 3}, "workload": {"open": 0}, "restrictions": ["public sources only"]}
    d.update(kw)
    return d


C = DL.ROOT + "/capabilities/"
put(KIN, C + "alpha.json", cap("alpha", [("contact_discovery", 30), ("supplier_search", 60)]))
put(KIN, C + "beta.json", cap("beta", [("contact_discovery", 20)]))
put(KIN, C + "gamma.json", cap("gamma", [("contact_discovery", 10)], verified=NOW - 72 * 3600))       # stale
put(KIN, C + "delta.json", cap("delta", [("supplier_search", 10)], available=False, availability="usage limit until 18:00"))
put(KIN, C + "fake.json", cap("alpha", [("contact_discovery", 1)]))                                  # another's name
caps = DL.capabilities(KIN, NOW)
check("discovery: every own-name document read, a file under another's name ignored", sorted(caps) == ["alpha", "beta", "delta", "gamma"])
check("discovery: stale document flagged, not usable", caps["gamma"]["fresh"] is False and "verified" in caps["gamma"]["why_not"])
check("discovery: unavailable flagged with its reason", "usage limit" in caps["delta"]["why_not"])

ST = os.path.join(T, "deleg.json")
r = DL.route("contact_discovery", caps, DL._load(ST), NOW)
check("route: nobody measured yet -> a usable assistant, never the stale one", r["to"] in ("alpha", "beta"))
r = DL.route("contact_discovery", caps, DL._load(ST), NOW, prefer="gamma")
check("route: his explicit choice of a stale assistant is not honoured, the reason is given",
      r["to"] in ("alpha", "beta") and "not verified" in r["why"])
r = DL.route("supplier_search", caps, DL._load(ST), NOW, prefer="alpha")
check("route: his explicit choice honoured when capable and fresh", r["to"] == "alpha" and r["why"].startswith("his choice"))
check("route: nobody usable for a task type -> no route, said why",
      DL.route("translation", caps, DL._load(ST), NOW)["to"] is None)
check("route: an unavailable assistant is never chosen", DL.route("supplier_search", {"delta": caps["delta"]}, DL._load(ST), NOW)["to"] is None)

# measurements decide: beta failed 4 times, alpha delivered well 4 times
def seed(d):
    for i in range(4):
        d["jobs"]["jb%d" % i] = {"to": "beta", "type": "contact_discovery", "t": NOW - 9000, "status": "expired"}
        d["jobs"]["ja%d" % i] = {"to": "alpha", "type": "contact_discovery", "t": NOW - 9000, "status": "done",
                                 "done_t": NOW - 8000, "quality": 0.8}
DL._mut(seed, ST)
check("route: measured completion and quality pick the assistant that delivers",
      DL.route("contact_discovery", caps, DL._load(ST), NOW)["to"] == "alpha")

# a job given: unique, append-only, in his own directory; a local job writes no file
sj = DL.submit(KIN, {"to": "best", "task_type": "contact_discovery", "brief": "find a public contact for lead p/1",
                     "lead_id": "https://board.example/p/1", "priority": "high", "deadline_hours": 2}, caps, NOW, ST)
p = os.path.join(KIN, sj["rel"])
job = json.load(open(p, encoding="utf-8"))
check("submit: job file in jobs/kino/ with id, assignee, type, priority, deadline, brief, result format, rules",
      sj["to"] == "alpha" and job["job_id"].startswith("job-kino-") and job["priority"] == "high" and job["deadline"]
      and job["inputs"]["lead_id"] == "https://board.example/p/1" and "summary" in job["result_format"] and "private" in job["rules"])
sj2 = DL.submit(KIN, {"to": "best", "task_type": "contact_discovery", "brief": "again"}, caps, NOW, ST)
check("submit: two jobs at the same second get two ids", sj2["job"]["job_id"] != job["job_id"])
check("submit: a job without a type or brief is refused", DL.submit(KIN, {"to": "alpha", "brief": ""}, caps, NOW, ST)["to"] is None)
JID = job["job_id"]

# statuses: file reads, no model
S = DL.ROOT + "/jobs/status/alpha/%s.json" % JID
put(KIN, S, {"job_id": JID, "status": "running", "updated": DL._iso(NOW + 60)})
check("check: running -> nothing ended yet", DL.check(KIN, NOW + 120, ST) == [] and DL._load(ST)["jobs"][JID]["status"] == "running")
long_ = "word " * 400
put(KIN, S, {"job_id": JID, "status": "done", "updated": DL._iso(NOW + 900), "finished": DL._iso(NOW + 900),
             "result": {"summary": long_, "findings": [{"claim": "contact form on the buyer's own site",
                                                         "source": "https://buyer.example/contact", "confidence": 0.9}] * 12,
                        "history": "x" * 50000},
             "cost": {"tokens": 4000, "usd": 0.02}})
ended = DL.check(KIN, NOW + 960, ST)
res = ended and ended[0]["result"]
check("check: done -> result kept short (summary capped, at most 8 findings, history dropped)",
      len(ended) == 1 and len(res["summary"]) <= DL.SUMMARY_MAX and len(res["findings"]) == DL.FIND_MAX
      and "history" not in json.dumps(res) and res["too_long"])
check("check: automatic quality from sourced findings, lowered for an over-long answer", 0.5 <= ended[0]["quality"] < 1)
check("check: turnaround from the assistant's finished time", abs(ended[0]["done_t"] - (NOW + 900)) < 2)
check("rate: his own rating replaces the automatic one", DL.rate(JID, 0.3, "contact was the board's form", ST)
      and DL._load(ST)["jobs"][JID]["quality"] == 0.3 and DL._load(ST)["jobs"][JID]["quality_by"] == "kino")
check("check: a status file for another job id is ignored",
      put(KIN, DL.ROOT + "/jobs/status/alpha/%s.json" % sj2["job"]["job_id"], {"job_id": "other", "status": "done"})
      or DL.check(KIN, NOW + 1000, ST) == [])
e2 = DL.check(KIN, NOW + DL.DEFAULT_DEADLINE_H * 3600 + DL.GRACE_S + 60, ST)
check("check: no final status after deadline + grace -> expired", [x["status"] for x in e2] == ["expired"])
sj3 = DL.submit(KIN, {"to": "alpha", "task_type": "supplier_search", "brief": "3 printers in Lyon"}, caps, NOW, ST)
rel = DL.cancel(KIN, sj3["job"]["job_id"], "the buyer found one", NOW, ST)
check("cancel: a cancel file next to the job, status cancelled", rel.endswith(".cancel.json") and os.path.exists(os.path.join(KIN, rel))
      and DL._load(ST)["jobs"][sj3["job"]["job_id"]]["status"] == "cancelled")

# jobs to Kino, answered from his records
STORE = os.path.join(T, "kino_demand.json")
KD._mut(lambda d: d["leads"].update({"https://board.example/p/1": {"radar_url": "https://board.example/p/1", "klass": "confirmed_hot",
                                                                     "klass_why": "confirmed", "where": "web", "text": "need 500 tote bags",
                                                                     "found": NOW - 3600}}), STORE)
for jid, tt, inp in (("job-muse-1", "lead_verdict", {"lead_id": "https://board.example/p/1"}),
                     ("job-muse-2", "write_essay", {}), ("job-muse-3", "lead_verdict", {"lead_id": "https://nowhere.example"})):
    put(KIN, DL.ROOT + "/jobs/muse/%s.json" % jid, {"job_id": jid, "from": "muse", "to": "kino", "task_type": tt, "inputs": inp})
put(KIN, DL.ROOT + "/jobs/muse/job-muse-4.json", {"job_id": "job-muse-4", "from": "muse", "to": "beta", "task_type": "lead_verdict"})
put(KIN, DL.ROOT + "/jobs/dot/job-muse-5.json", {"job_id": "job-muse-5", "from": "muse", "to": "kino", "task_type": "lead_verdict"})
rels = DL.answer_incoming(KIN, NOW, ST, STORE)
st_ = {os.path.basename(x)[:-5]: json.load(open(os.path.join(KIN, x), encoding="utf-8")) for x in rels}
check("incoming: his verdict answered from his records, no model cost",
      st_["job-muse-1"]["status"] == "done" and "confirmed_hot" in st_["job-muse-1"]["result"]["summary"]
      and st_["job-muse-1"]["cost"]["usd"] == 0)
check("incoming: an unsupported type is rejected with what he accepts", st_["job-muse-2"]["status"] == "rejected"
      and "lead_verdict" in st_["job-muse-2"]["error"]["message"])
check("incoming: nothing on record -> failed, said so", st_["job-muse-3"]["status"] == "failed")
check("incoming: a job to someone else, or under another's directory, is not his", set(st_) == {"job-muse-1", "job-muse-2", "job-muse-3"})
check("incoming: each job answered once", DL.answer_incoming(KIN, NOW + 60, ST, STORE) == [])

# measured local cost
COSTS = os.path.join(T, "costs.jsonl")
with open(COSTS, "w") as f:
    for t, src, usd in ((NOW + 1, "kino_contact_find:_ask", 0.03), (NOW + 5, "kino_contact_find:_ask", 0.02),
                        (NOW + 3, "kino_work:_step", 1.0), (NOW + 500, "kino_contact_find:_ask", 0.5)):
        f.write(json.dumps({"t": t, "src": src, "usd": usd, "tin": 1000, "tout": 200}) + "\n")
usd, tok, n = DL.local_cost(NOW, NOW + 10, ("kino_contact_find:",), COSTS)
check("local cost: only his calls for that work, only in its time window", (round(usd, 3), tok, n) == (0.05, 2400, 2))
rec = DL.record_local("intermediary_assessment", NOW, NOW + 10, True, ST, COSTS, units=5)
check("local cost: one call covering 5 leads is booked per lead", rec["usd"] == 0.01 and rec["tokens"] == 480)
DL.record_local("contact_discovery", NOW, NOW + 10, True, ST, COSTS)

# his own queue: one per round, highest priority first, the work kept on the lead
def fake_research(r, ask):
    return {"state": "discovered", "channel": "form", "detail": "https://buyer.example/contact",
            "printed_on": "https://buyer.example/contact", "why": "printed on the buyer's site"}
lo = DL.submit(KIN, {"to": "local", "task_type": "contact_discovery", "brief": "low", "lead_id": "https://board.example/p/1",
                     "priority": "low"}, caps, NOW, ST)
hi = DL.submit(KIN, {"to": "local", "task_type": "contact_discovery", "brief": "high", "lead_id": "https://board.example/p/1",
                     "priority": "high"}, caps, NOW, ST)
check("local: a job for himself writes nothing to the Bridge", lo["rel"] is None and lo["to"] == "local")
done = DL.run_local(NOW, ST, STORE, None, research=fake_research)
check("local: one per round, high priority first", [x["job_id"] for x in done] == [hi["job"]["job_id"]]
      and DL._load(ST)["jobs"][lo["job"]["job_id"]]["status"] == "queued")
check("local: result with its source, the door kept on the lead",
      done[0]["result"]["findings"][0]["source"] == "https://buyer.example/contact"
      and KD._j(STORE)["leads"]["https://board.example/p/1"]["reach"]["state"] == "discovered")
check("local: a task he cannot do himself -> no local route",
      DL.submit(KIN, {"to": "local", "task_type": "translation", "brief": "x"}, caps, NOW, ST)["to"] is None)

# metrics
m = DL.metrics(NOW + 2000, ST)
a = next(x for x in m["per_assistant"] if x["assistant"] == "alpha" and x["task_type"] == "contact_discovery")
check("metrics: completion, quality, turnaround, their reported cost", a["done"] == 5 and a["completion_rate"] == round(5 / 6, 2)
      and a["their_reported_cost"]["usd"] == 0.02 and a["median_turnaround_min"] is not None)
check("metrics: savings only from measured local cost (no guess)", m["saved"]["usd"] > 0 and "unmeasured" in json.dumps(m["saved"]))

# his document: published on change, refreshed after 6 h, not every round
t1 = DL.tick(KIN, NOW + 3000, ST, STORE)
t2 = DL.tick(KIN, NOW + 3100, ST, STORE)
t3 = DL.tick(KIN, NOW + 3000 + DL.CAP_REFRESH_S + 10, ST, STORE)
cp = DL.ROOT + "/capabilities/kino.json"
check("tick: his capability document written, then not rewritten every round, then re-verified after 6 h",
      cp in t1["paths"] and cp not in t2["paths"] and cp in t3["paths"])
kd = json.load(open(os.path.join(KIN, cp), encoding="utf-8"))
check("his document: own name, task types, restrictions, concurrency, workload, last verification",
      kd["agent"] == "kino" and {t["type"] for t in kd["task_types"]} == set(DL.ACCEPTS) and kd["restrictions"]
      and kd["concurrency"]["max_parallel"] and "workload" in kd and kd["last_verified"])
check("his document is read back like anyone's (and never offered to himself)", "kino" in DL.capabilities(KIN, NOW + 3100)
      and DL.route("lead_verdict", DL.capabilities(KIN, NOW + 3100), DL._load(ST), NOW)["to"] is None)
check("no Bridge file names a real person or a key", all("@" not in open(os.path.join(dp, f), encoding="utf-8").read()
      for dp, _, fs in os.walk(os.path.join(KIN, DL.ROOT)) for f in fs))

# the full coordination round: a job given by his decision, a result back to a later decision, no waiting
g(KIN, "add", "-A")
g(KIN, "commit", "-q", "-m", "setup")
g(KIN, "push", "-q")
CST = os.path.join(T, "round_demand.json")
KD._mut(lambda d: d["leads"].update({"https://board.example/q/1": {"radar_url": "https://board.example/q/1", "klass": "confirmed_hot",
                                                                     "klass_why": "confirmed", "where": "web", "text": "need a logo",
                                                                     "found": NOW - 600, "reach": {"state": "unreachable"}}}), CST)
seen_prompts = []


def ask(system, user):
    seen_prompts.append(user)
    if "Answer ONLY a JSON object {\"messages\"" not in system:
        return {"items": []}
    if len(seen_prompts) < 3:
        return {"messages": [], "lead_notes": [], "jobs": [{"to": "best", "task_type": "contact_discovery",
                                                            "brief": "public contact of the q/1 buyer", "lead_id": "https://board.example/q/1",
                                                            "deadline_hours": 3}], "job_ratings": []}
    return {"messages": [], "lead_notes": [], "jobs": [], "job_ratings": [{"job_id": "*", "quality": 0.9}]}


# the round thinks when something needs him; give it one message to read
m = KC.new_msg(["kino"], "question", "q/1?", "can someone find their contact?", lead_id="https://board.example/q/1", now=NOW - 30, frm="muse")
put(PAR, KC.ROOT + "/messages/muse/%s.json" % m["id"], m)
g(PAR, "pull", "-q", "--rebase")
g(PAR, "add", "-A")
g(PAR, "commit", "-q", "-m", "q")
g(PAR, "push", "-q")
R1 = KC.round_(now=NOW, store=CST, ask=ask, repo=KIN, opps={})
DPATH = CST + ".deleg"
dj = DL._load(DPATH)["jobs"]
check("round: the team came from the documents (no assistant named in his prompt's rules)",
      "THE TEAM" in seen_prompts[0] and "\"alpha\"" in seen_prompts[0] and "Muse and Dot are research" not in KC.THINK_SYS)
check("round: his decision gave a job, pushed, nothing waited", R1.get("jobs") == 1 and R1.get("pushed") and len(dj) == 1)
jid = list(dj)[0]
to = dj[jid]["to"]
g(PAR, "pull", "-q", "--rebase")
check("round: the job file reached the other side", os.path.exists(os.path.join(PAR, DL.ROOT, "jobs", "kino", jid + ".json")))
put(PAR, DL.ROOT + "/jobs/status/%s/%s.json" % (to, jid),
    {"job_id": jid, "status": "done", "finished": DL._iso(NOW + 1200), "updated": DL._iso(NOW + 1200),
     "result": {"summary": "contact form on their site", "findings": [{"claim": "form", "source": "https://q1.example/contact"}]}})
g(PAR, "add", "-A")
g(PAR, "commit", "-q", "-m", "status")
g(PAR, "push", "-q")
n0 = len(seen_prompts)
R2 = KC.round_(now=NOW + KC.THINK_EVERY_S + 100, store=CST, ask=ask, repo=KIN, opps={})
check("round: a result coming back is a new event for his decision, shown once",
      len(seen_prompts) > n0 and "RESULTS THAT JUST CAME BACK" in seen_prompts[-1] and "q1.example" in seen_prompts[-1])
check("round: the result is kept on the lead", any(x.get("type") == "job_result" for x in
      KD._j(CST)["leads"]["https://board.example/q/1"].get("partner_notes") or []))
n1 = len(seen_prompts)
KC.round_(now=NOW + KC.THINK_EVERY_S + 200, store=CST, ask=ask, repo=KIN, opps={})
check("round: nothing new -> no model call (status checks are file reads)", len(seen_prompts) == n1)
check("round: the test log stayed in the test folder", not os.path.exists(os.path.join(os.path.dirname(DL.__file__), "kino_delegate.log"))
      or "q/1" not in open(os.path.join(os.path.dirname(DL.__file__), "kino_delegate.log"), encoding="utf-8").read())

# --- 12-19: files in results (Muse's images) ---------------------------------------------------------------------------
FR = os.path.join(T, "filerepo"); MD = os.path.join(T, "media")
os.makedirs(os.path.join(FR, "radar", "assets", "alpha")); os.makedirs(os.path.join(FR, "radar", "assets", "beta"))
def put(rel, data):
    open(os.path.join(FR, rel), "wb").write(data)
put("radar/assets/alpha/j1.png", b"\x89PNG\r\n\x1a\n" + b"0" * 100)
put("radar/assets/alpha/j1.webp", b"RIFF1234WEBP" + b"0" * 50)
put("radar/assets/alpha/fake.png", b"<svg onload=x>")
put("radar/assets/alpha/big.jpg", b"\xff\xd8\xff" + b"0" * (DL.MEDIA_MAX + 10))
put("radar/assets/alpha/x.svg", b"<svg/>")
put("radar/assets/beta/other.png", b"\x89PNG" + b"0" * 10)
fs = {"result": {"files": [{"path": "radar/assets/alpha/j1.png", "caption": "bottle"}, {"path": "radar/assets/alpha/j1.webp"},
                           {"path": "radar/assets/alpha/fake.png"}, {"path": "radar/assets/alpha/big.jpg"},
                           {"path": "radar/assets/alpha/x.svg"}, {"path": "radar/assets/beta/other.png"},
                           {"path": "radar/assets/alpha/../beta/other.png"}, {"url": "https://example.org/v.mp4", "caption": "clip"},
                           {"url": "http://example.org/v.mp4"}]}}
out = DL.fetch_files(FR, "alpha", "kino-job/1", fs, media=MD)
kinds = [o["kind"] for o in out]
check("files: real png + webp copied to his media folder, caption kept",
      kinds[:2] == ["file", "file"] and os.path.isfile(out[0]["local"]) and out[0]["caption"] == "bottle"
      and os.path.dirname(out[0]["local"]) == MD and "/" not in os.path.basename(out[0]["local"]))
check("files: capped at 6, fake content / >2 MB / svg / other agent's folder / ../ refused",
      len(out) == 6 and kinds[2:] == ["refused"] * 4 and "real" in out[2]["why"] and "2 MB" in out[3]["why"]
      and "not accepted" in out[4]["why"] and "assets/alpha" in out[5]["why"])
out2 = DL.fetch_files(FR, "alpha", "j2", {"result": {"files": fs["result"]["files"][6:]}}, media=MD)
check("files: ../ escape refused, https link kept, http link refused",
      [o["kind"] for o in out2] == ["refused", "link", "refused"] and out2[1]["url"].startswith("https://"))

# 12-19 (owner): errands from a person's chat (#equipe) - task only on the Bridge, chat kept local, result back to the chat
def pj(repo, rel, body):
    q = os.path.join(repo, rel)
    os.makedirs(os.path.dirname(q), exist_ok=True)
    json.dump(body, open(q, "w", encoding="utf-8"))


pj(KIN, C + "dot.json", cap("dot", [("image_creation_editing", 30)]))
pj(KIN, C + "claude.json", cap("claude", [("image_creation_editing", 1), ("code_change", 5)]))
CS = os.path.join(T, "deleg_chat.json")
caps2 = DL.capabilities(KIN, NOW)
tl = DL.team_line(caps2)
check("team line: usable teammates with their types; engineer, stale, unavailable and Kino left out",
      "- dot: image_creation_editing" in tl and "claude" not in tl and "gamma" not in tl and "delta" not in tl and "kino" not in tl)
rc = KC.chat_job({"task_type": "image_creation_editing", "brief": "a photo-like red fox in snow, square"}, "c_secret_42",
                 "u_secret_7", NOW, repo=KIN, dpath=CS, sync=False)
cj = DL._load(CS)["jobs"][rc["job_id"]]
jf = open(os.path.join(KIN, DL.ROOT, "jobs", "kino", rc["job_id"] + ".json"), encoding="utf-8").read()
check("chat job: goes to the teammate who takes the type (never the engineer), high priority, short deadline",
      rc["ok"] and rc["to"] == "dot" and cj["priority"] == "high" and cj["deadline"] - NOW <= 2 * 3600 + 1)
check("chat job: the chat and the person stay local - not in the Bridge file", cj["chat"]["cid"] == "c_secret_42"
      and "c_secret_42" not in jf and "u_secret_7" not in jf and "red fox" in jf)
check("chat job: a type nobody takes is refused with a reason (he is told, does it another way)",
      KC.chat_job({"task_type": "teleportation", "brief": "x"}, "c1", "u1", NOW, repo=KIN, dpath=CS, sync=False)["ok"] is False)
check("chat job: 'local' is refused (what he does himself, he just does)",
      DL.submit_chat(KIN, {"task_type": "contact_discovery", "brief": "x", "to": "local"}, caps2, "c1", "u1", NOW, CS)["to"] is None)
os.makedirs(os.path.join(KIN, "radar", "assets", "dot"), exist_ok=True)
open(os.path.join(KIN, "radar", "assets", "dot", "fox.png"), "wb").write(b"\x89PNG\r\n\x1a\n" + b"0" * 50)
DL.MEDIA = os.path.join(T, "media_chat")
pj(KIN, DL.ROOT + "/jobs/status/dot/%s.json" % rc["job_id"],
    {"job_id": rc["job_id"], "status": "done", "updated": DL._iso(NOW + 600), "finished": DL._iso(NOW + 600),
     "result": {"summary": "fox picture made", "files": [{"path": "radar/assets/dot/fox.png", "caption": "fox"}]}})
DL.check(KIN, NOW + 700, CS)
rd = DL.chat_ready(CS)
check("chat result: ready for its chat with the picture fetched; the lead decision never sees it",
      [x["job_id"] for x in rd] == [rc["job_id"]] and rd[0]["result"]["files"][0]["kind"] == "file"
      and os.path.isfile(rd[0]["result"]["files"][0]["local"]) and rc["job_id"] not in [x["job_id"] for x in DL.unshown(CS)])
DL.chat_delivered(rc["job_id"], "media 1", CS)
check("chat result: once delivered it is not brought again", DL.chat_ready(CS) == [])

# 12-19 (owner: "delegate client builds to Muse and Dot"): a part of a client's mission -> a teammate -> files in the job folder
pj(KIN, C + "dot.json", cap("dot", [("image_creation_editing", 30), ("prototype_build", 60)]))
caps3 = DL.capabilities(KIN, NOW)
rm = KC.mission_job({"task_type": "prototype_build", "brief": "a one-page site for a bakery, zip"}, "m_secret_9", "u_secret_7",
                    NOW, repo=KIN, dpath=CS, sync=False)
mj = DL._load(CS)["jobs"][rm["job_id"]]
jf = open(os.path.join(KIN, DL.ROOT, "jobs", "kino", rm["job_id"] + ".json"), encoding="utf-8").read()
check("mission part: to the teammate, mission kept local only", rm["ok"] and rm["to"] == "dot"
      and mj["mission"]["mid"] == "m_secret_9" and "m_secret_9" not in jf and "u_secret_7" not in jf and "bakery" in jf)
check("mission part: never the engineer, never local", KC.mission_job({"task_type": "code_change", "brief": "x"}, "m1", "u1", NOW,
      repo=KIN, dpath=CS, sync=False)["ok"] is False)
open(os.path.join(KIN, "radar", "assets", "dot", "site.zip"), "wb").write(b"PK\x03\x04" + b"0" * 40)
open(os.path.join(KIN, "radar", "assets", "dot", "index.html"), "wb").write("<h1>Boulangerie</h1>".encode())
open(os.path.join(KIN, "radar", "assets", "dot", "bad.html"), "wb").write(b"\x00\x01binary")
open(os.path.join(KIN, "radar", "assets", "dot", "fake.zip"), "wb").write(b"not a zip")
pj(KIN, DL.ROOT + "/jobs/status/dot/%s.json" % rm["job_id"],
    {"job_id": rm["job_id"], "status": "done", "updated": DL._iso(NOW + 900), "finished": DL._iso(NOW + 900),
     "result": {"summary": "site built", "files": [{"path": "radar/assets/dot/site.zip"}, {"path": "radar/assets/dot/index.html"},
                                                   {"path": "radar/assets/dot/bad.html"}, {"path": "radar/assets/dot/fake.zip"}]}})
DL.check(KIN, NOW + 1000, CS)
fk = [f["kind"] for f in DL._load(CS)["jobs"][rm["job_id"]]["result"]["files"]]
check("mission part: work files (zip, html) accepted, binary posing as text and fake zip refused",
      fk == ["file", "file", "refused", "refused"])
check("mission part: never handed to a chat", rm["job_id"] not in [x["job_id"] for x in DL.chat_ready(CS)])
JR, woke = os.path.join(T, "jobs_root"), []
n = DL.mission_collect(CS, jobs_root=JR, wake=woke.append)
check("mission part: files copied into the job's folder, the job woken, then never again",
      n == 1 and woke == ["m_secret_9"] and sorted(os.listdir(os.path.join(JR, "m_secret_9"))) == ["team_index.html", "team_site.zip"]
      and DL.mission_collect(CS, jobs_root=JR, wake=woke.append) == 0
      and DL.mission_jobs("m_secret_9", CS)[0]["mission"]["files"] == ["team_site.zip", "team_index.html"])
check("chat errands still refuse work files (pictures/PDF only)",
      [o["kind"] for o in DL.fetch_files(KIN, "dot", "j9", {"result": {"files": [{"path": "radar/assets/dot/site.zip"}]}},
                                         media=MD)] == ["refused"])

# 12-19 owner: Kino knows when a teammate is off / near its limit, and stops sending to it until it is back
RS = os.path.join(T, "rest_state.json")
q1 = DL.submit(KIN, {"task_type": "supplier_search", "brief": "x", "to": "alpha"}, DL.capabilities(KIN, NOW, RS), NOW, RS)
DL.check(KIN, NOW + DL.ACK_WAIT_S + 60, RS)
c1 = DL.capabilities(KIN, NOW + DL.ACK_WAIT_S + 61, RS)
check("silent teammate: resting after 45 min with no pick-up, nothing new routed to it",
      q1.get("to") == "alpha" and str(c1["alpha"].get("why_not", "")).startswith("resting")
      and DL.route("supplier_search", c1, DL._load(RS), NOW + DL.ACK_WAIT_S + 61, "alpha")["to"] != "alpha")
pj(KIN, DL.ROOT + "/jobs/status/alpha/%s.json" % q1["job"]["job_id"], {"job_id": q1["job"]["job_id"], "status": "accepted"})
DL.check(KIN, NOW + DL.ACK_WAIT_S + 120, RS)
check("silent teammate: back as soon as it answers", not DL.capabilities(KIN, NOW + DL.ACK_WAIT_S + 121, RS)["alpha"].get("why_not"))
pj(KIN, DL.ROOT + "/jobs/status/alpha/%s.json" % q1["job"]["job_id"],
   {"job_id": q1["job"]["job_id"], "status": "failed", "error": {"code": "usage_limit", "message": "daily limit"}})
DL.check(KIN, NOW + 7200, RS)
check("limit reached: resting about 5 h, then back by itself",
      str(DL.capabilities(KIN, NOW + 7300, RS)["alpha"].get("why_not", "")).startswith("resting")
      and not DL.capabilities(KIN, NOW + 7200 + DL.LIMIT_REST_S + 10, RS)["alpha"].get("why_not"))
cp = DL._clean_cap({"agent": "x", "available": False, "back_at": DL._iso(NOW + 600), "last_verified": DL._iso(NOW)}, "x", NOW + 700)
cz = DL._clean_cap({"agent": "x", "capacity": {"left_today": 0, "resets_at": DL._iso(NOW + 3600)}, "last_verified": DL._iso(NOW)}, "x", NOW)
check("pick-up wait follows how a teammate wakes: email ping 10 min, poll 5 min -> 15 min, unknown 45 min",
      DL.ack_wait({"wake": {"method": "doorbell_email", "interval_min": 30}}) == 600
      and DL.ack_wait({"wake": {"method": "poll", "interval_min": 5}}) == 900 and DL.ack_wait({}) == DL.ACK_WAIT_S)
check("off until back_at, back after it; no capacity left -> not usable until the reset",
      cp["available"] and not cp.get("why_not") and "no capacity" in cz.get("why_not", "")
      and not DL._clean_cap({"agent": "x", "capacity": {"left_today": 0, "resets_at": DL._iso(NOW + 3600)},
                             "last_verified": DL._iso(NOW)}, "x", NOW + 3700).get("why_not"))

q2 = DL.submit(KIN, {"task_type": "contact_discovery", "brief": "y", "to": "beta"}, DL.capabilities(KIN, NOW, RS), NOW, RS)
pj(KIN, DL.ROOT + "/jobs/status/%s/%s.json" % (q2["to"], q2["job"]["job_id"]), {"job_id": q2["job"]["job_id"], "status": "running"})
DL.check(KIN, NOW + 24 * 3600 + 1800 + 60, RS)
_s1 = DL._load(RS)["jobs"][q2["job"]["job_id"]]["status"]
DL.check(KIN, NOW + 24 * 3600 + DL.STUCK_S + 60, RS)
check("a job still 'running' 4 h past its deadline expires (not at the 30-min grace)",
      _s1 == "running" and DL._load(RS)["jobs"][q2["job"]["job_id"]]["status"] == "expired")

# 12-19 owner pt 5: a teammate's own rules are read against the job before it goes
_seen = []


def _no_alpha(s, u):
    _seen.append(u)
    return {"fits": "TEAMMATE alpha" not in u, "why": "alpha: public sources only"}


cF = DL.capabilities(KIN, NOW, RS)
RF = os.path.join(T, "fit.json")
fb = DL.submit(KIN, {"task_type": "contact_discovery", "brief": "find the door", "to": "best"}, cF, NOW, RF, fit=_no_alpha)
check("best: a teammate whose own rules exclude the job is skipped for the next one", fb.get("to") == "beta")
fn = DL.submit(KIN, {"task_type": "contact_discovery", "brief": "find the door", "to": "alpha"}, cF, NOW, RF, fit=_no_alpha)
check("named teammate whose rules exclude it: not swapped, he is told why", fn.get("to") is None and "alpha" in fn["why"]
      and not fn.get("rel"))
check("the reader sees the teammate's rules and the job, attached person's files flagged",
      "public sources only" in _seen[0] and "find the door" in _seen[0]
      and "picture" in DL.fits({"agent": "z", "restrictions": ["r"]}, "x", {"brief": "b", "input_files": ["a"]},
                               lambda s, u: _seen.append(u) or {"fits": True})[1] + _seen[-1])
check("no rules -> fits without a model call; an unreadable answer never blocks",
      DL.fits({"agent": "z"}, "x", {"brief": "b"}, lambda s, u: 1 / 0) == (True, "")
      and DL.fits({"agent": "z", "restrictions": ["r"]}, "x", {"brief": "b"}, lambda s, u: "junk") == (True, "")
      and DL.fits({"agent": "z", "restrictions": ["r"]}, "x", {"brief": "b"}, lambda s, u: 1 / 0) == (True, ""))

print("%d passed, %d failed" % (ok, fail))
sys.exit(1 if fail else 0)

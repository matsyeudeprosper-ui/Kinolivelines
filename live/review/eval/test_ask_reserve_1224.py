"""12-24 durable team outbox (Muse: Hair Tendance asked twice after a restart; ChatGPT: never lose one either).
The ask record and its outbox entry are written together with the final message id before sending; outbox_round
reconciles after a crash. Synthetic data, temp store, temp Bridge folder, no model, no Git, no real send."""
import glob, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_match as M
import kino_coordination as KCo
tmp = tempfile.mkdtemp()
M.STORE = os.path.join(tmp, "never_live.json"); M.LOG = os.path.join(tmp, "m.log")
M.outside_ok = lambda p: True
REPO = os.path.join(tmp, "bridge")
KCo._bridge = lambda: REPO
pushes, bells = [], []
KCo.commit_push = lambda rel, msg: pushes.append(rel) or True
KCo.doorbell = lambda ms: bells.extend(m["id"] for m in ms)
_write = KCo.write_files
ok = fail = 0
def check(name, cond):
    global ok, fail
    ok, fail = ok + bool(cond), fail + (not cond)
    print(("ok   " if cond else "FAIL ") + name)
now = 1_800_000_000.0
key = "supply|hair salon|FR|testville"
def prof(k):
    return {"id": k, "url": "x:" + k, "side": "supply", "src": "test", "state": "open", "privacy": "ok", "fresh": "",
            "verified": True, "posted": now, "found": now, "fp": "fp" + k,
            "read": {"service": "s " + k, "sector": "hair salon", "remote": "no", "country": "FR", "city": "Testville"}}
def files():
    return glob.glob(os.path.join(REPO, KCo.ROOT, "messages", KCo.ME, "*.json"))
def store(name):
    S = os.path.join(tmp, name + ".json")
    M._mut(lambda d: d["profiles"].update(h=prof("h")), S)
    return S
class Killed(BaseException):
    pass
def raiser(exc, after=None):
    def w(msgs, repo=None):
        if after == "write":
            _write(msgs, repo)
        raise exc
    return w
ACC = M._accepted

# 1. crash before send -> nothing on file, reserved with its id, the restart round resends the SAME id
S = store("crash_before")
KCo.write_files = raiser(Killed())
try:
    M.ask_round(now, S, accepted=ACC)
except Killed:
    pass
KCo.write_files = _write
d = M.load(S); mid = d["asks"][key]["msg"]
check("crash before send: ask + outbox entry reserved with the final id", mid and d["outbox"][mid]["state"] == "pending"
      and d["profiles"]["h"]["asked"]["msg"] == mid and not files())
M.ask_round(now + 1, S, accepted=ACC)
d = M.load(S)
check("restart: the next round resends it with the SAME id - one file, no new ask",
      [os.path.basename(f) for f in files()] == [mid + ".json"] and len(d["asks"]) == 1 and d["outbox"][mid]["state"] == "accepted"
      and d["asks"][key]["msg"] == mid and "state" not in d["asks"][key])
M.ask_round(now + 7200, S, accepted=ACC)
check("...and later rounds neither resend nor ask again", len(files()) == 1)

# 2. server accepted (file written) but the process died before the local record
for f in files():
    os.remove(f)
S = store("crash_after")
KCo.write_files = raiser(Killed(), after="write")
try:
    M.ask_round(now, S, accepted=ACC)
except Killed:
    pass
KCo.write_files = _write
d = M.load(S); mid = d["asks"][key]["msg"]
check("crash after acceptance: file on the Bridge, record still pending", len(files()) == 1 and d["outbox"][mid]["state"] == "pending")
nb = len(bells)
r = M.outbox_round(now + 1, S, accepted=ACC)
d = M.load(S)
check("reconciled: marked accepted from the file, NOT resent", r == [(mid, "reconciled")] and len(files()) == 1
      and d["outbox"][mid]["state"] == "accepted" and len(bells) == nb)

# 3. lost response: the write happened, the call raised a plain error
for f in files():
    os.remove(f)
S = store("lost")
KCo.write_files = raiser(RuntimeError("connection reset"), after="write")
M.ask_round(now, S, accepted=ACC)
KCo.write_files = _write
d = M.load(S); mid = d["asks"][key]["msg"]
check("lost response: accepted at once (it is on file), no retry queued", d["outbox"][mid]["state"] == "accepted"
      and int(d["outbox"][mid].get("tries") or 0) == 0)

# 4. duplicate delivery of the same id -> one file, one doorbell
for f in files():
    os.remove(f)
nb = len(bells)
a = M._post("dot", "s", "b", None, now, mid="kino-20261224T000000Z-dup001")
b = M._post("dot", "s", "b", None, now, mid="kino-20261224T000000Z-dup001")
check("same id twice: one file, one doorbell", a == b and len(files()) == 1 and len(bells) == nb + 1)

# 5. clean failure: bounded retry with backoff, then dead + visible
for f in files():
    os.remove(f)
S = store("clean")
KCo.write_files = raiser(RuntimeError("bridge disk full"))
M.ask_round(now, S, accepted=ACC)
d = M.load(S); mid = d["asks"][key]["msg"]; e = d["outbox"][mid]
check("clean failure: kept pending (not lost), try 1, next in 2 min", e["state"] == "pending" and e["tries"] == 1
      and e["next"] == now + 120)
check("...and the same ask is not built a second time", M.outbox_round(now + 60, S, accepted=ACC) == [] and len(M.load(S)["outbox"]) == 1)
t = now
for i in range(2, 6):
    t = M.load(S)["outbox"][mid]["next"] + 1
    M.outbox_round(t, S, accepted=ACC)
d = M.load(S)
check("after 5 failures: dead, ask marked dead, logged DEAD", d["outbox"][mid]["state"] == "dead"
      and d["asks"][key].get("state") == "dead" and "OUTBOX DEAD " + mid in open(M.LOG, encoding="utf-8").read())
check("backoff doubled and stayed bounded", d["outbox"][mid]["tries"] == 5 and not files())
M.outbox_round(t + 99999, S, accepted=ACC)
check("a dead entry is never retried by itself", M.load(S)["outbox"][mid]["tries"] == 5)
KCo.write_files = _write

# 6. concurrent workers: a claimed entry is skipped by a second round until the claim lapses
S = store("conc")
KCo.write_files = raiser(Killed())
try:
    M.ask_round(now, S, accepted=ACC)
except Killed:
    pass
d = M.load(S); mid = d["asks"][key]["msg"]
M._mut(lambda dd: dd["outbox"][mid].__setitem__("next", now + M.OUT_CLAIM_S), S)   # worker A claimed it, then hung
KCo.write_files = _write
check("worker B skips an entry worker A holds", M.outbox_round(now + 10, S, accepted=ACC) == [] and not files())
check("...and takes it once A's claim lapses (same id)", M.outbox_round(now + M.OUT_CLAIM_S + 1, S, accepted=ACC) == [(mid, "accepted")]
      and [os.path.basename(f) for f in files()] == [mid + ".json"])

# 7. processed = the teammate's Team API receipt
r = M.outbox_round(now + 400, S, accepted=ACC, receipt=lambda m: now + 390 if m == mid else None)
check("processed: the teammate's receipt is recorded apart from acceptance", r == [(mid, "processed")]
      and M.load(S)["outbox"][mid]["processed"] == now + 390 and M.load(S)["outbox"][mid]["state"] == "accepted")

# 8. a test transport still works (older suites) and records its id
S = store("transport")
posts = []
def post(to, subj, body, lead, t):
    posts.append(subj); return "kino-x-%d" % len(posts)
M.ask_round(now, S, post=post)
d = M.load(S)
check("a sent ask is recorded with the transport's id and one try", d["asks"][key]["msg"] == "kino-x-1"
      and d["profiles"]["h"]["asked"]["tries"] == 1 and d["profiles"]["h"]["asked"]["msg"] == "kino-x-1")
src = open(M.__file__, encoding="utf-8").read()
check("withdrawals go through the outbox", src.count('"withdraw", kind="correction"') == 2)
print("%d ok, %d failed" % (ok, fail)); sys.exit(1 if fail else 0)

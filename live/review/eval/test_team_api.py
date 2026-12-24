"""Kino Team API - synthetic data, temp DB / repo / secrets only (never the live inbox, locks or web)."""
import importlib
import json
import os
import shutil
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_inbox as KI
import kino_team_api as KT

OK = FAIL = 0


def check(name, cond, extra=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("PASS", name)
    else:
        FAIL += 1
        print("FAIL", name, extra)


T = tempfile.mkdtemp(prefix="kta_")
DBP = os.path.join(T, "inbox.db")
REPO = os.path.join(T, "repo")
SEC = os.path.join(T, "secret.json")
MSG = os.path.join(REPO, "radar", "coordination", "messages")
for d in ("kino", "muse", "dot"):
    os.makedirs(os.path.join(MSG, d))
KT.LOG = os.path.join(T, "api.log")
KI.LOG = os.path.join(T, "inbox.log")
NOW = time.time()


def tok(agent):
    f = KT.issue(agent, SEC, T)
    return open(f).read().strip()


TM, TD = tok("muse"), tok("dot")
H = lambda t: {"Authorization": "Bearer " + t}


def call(method, p, t=None, body=None, now=None, ip="1.2.3.4"):
    b = body if isinstance(body, (bytes, type(None))) else json.dumps(body).encode()
    return KT.handle(method, KT.PREFIX + p, H(t) if t else {}, b or b"", ip, REPO, DBP, SEC, now or time.time())


def kino_msg(mid, to, typ="research_request", subject="find a provider", prio="high"):
    m = {"schema": "kl-coord/1", "id": mid, "from": "kino", "to": to, "type": typ, "created": KI._iso(NOW - 60),
         "subject": subject, "body": "synthetic mission", "priority": prio}
    json.dump(m, open(os.path.join(MSG, "kino", mid + ".json"), "w", encoding="utf-8"))
    return m


# secrets: only hashes stored
sd = json.load(open(SEC))
check("only a hash is stored", TM not in json.dumps(sd) and len(sd["agents"]["muse"]["sha256"]) == 64)

# auth
check("no token -> 401", call("GET", "/ping")[0] == 401)
check("wrong token -> 401", call("GET", "/ping", "kta_muse_nope")[0] == 401)
c, a = call("GET", "/ping", TM)
check("ping as muse", c == 200 and a["agent"] == "muse")
for _ in range(KT.BAD_AUTH_RATE + 1):
    c, _a = call("GET", "/ping", "bad", ip="9.9.9.9")
check("failed logins rate limited per address", c == 429)
check("other address not blocked", call("GET", "/ping", TM, ip="8.8.8.8")[0] == 200)

# submissions
m1 = {"id": "muse-20261223T120000Z-aaaaaa", "to": "kino", "created_at": KI._iso(NOW - 30), "subject": "Afro hair, Evry",
      "body": "synthetic request https://example.org/post/1", "priority": "urgent"}
c, a = call("POST", "/messages", TM, m1)
check("legacy-shaped message stored + acked (202)", c == 202 and a["status"] == "acked" and a["schema_notes"], a)
cdb = KI._db(DBP)
row = cdb.execute("SELECT status, priority FROM events WHERE id=?", (m1["id"],)).fetchone()
stages = [r[0] for r in cdb.execute("SELECT stage FROM journal WHERE event_id=? ORDER BY n", (m1["id"],))]
cdb.close()
check("in the durable inbox, urgent", row == ("acked", 0), row)
check("journal received/acknowledged/via_api", stages[:3] == ["received", "acknowledged", "via_api"], stages)
check("wake file touched", os.path.exists(DBP + ".wake"))
c, a = call("POST", "/messages", TM, m1)
check("same id again -> duplicate, one event", c == 200 and a["duplicate"])
c, a = call("POST", "/messages", TM, dict(m1, id="muse-x2", **{"from": "dot"}))
check("posting as another agent -> 403", c == 403)
c, a = call("POST", "/messages", TM, b"{not json")
check("malformed JSON -> 400 with error", c == 400 and a["errors"])
c, a = call("POST", "/messages", TM, {"id": "bad id/../x", "to": ["kino"]})
check("unsafe id -> 400", c == 400 and a["errors"])
c, a = call("POST", "/messages", TM, {"id": "muse-noto", "subject": "x"})
check("no recipient -> 400 invalid, named", c == 400 and a["status"] == "invalid" and any("recipient" in e for e in a["errors"]), a)
c, a = call("POST", "/messages", TM, b"x" * (KT.MAX_BODY + 1))
check("oversized body -> 413", c == 413)

# Git copy arriving too (dual path) -> one event; archive copies the API ones
json.dump(dict(m1), open(os.path.join(MSG, "muse", m1["id"] + ".json"), "w"))
KI.ingest(REPO, time.time(), DBP)
cdb = KI._db(DBP)
n = cdb.execute("SELECT COUNT(*) FROM events WHERE id=?", (m1["id"],)).fetchone()[0]
cdb.close()
check("API + Git same id = one event", n == 1)
os.remove(os.path.join(MSG, "muse", m1["id"] + ".json"))
rel = KI.archive_spool(REPO, DBP)
check("archive copies API message into Git folder", any(m1["id"] in r for r in rel) and
      os.path.exists(os.path.join(MSG, "muse", m1["id"] + ".json")), rel)

# Kino -> agent messages and jobs
kino_msg("kino-20261223T120100Z-job001", ["muse"])
kino_msg("kino-20261223T120101Z-note01", ["muse", "dot"], typ="feedback", subject="thanks")
kino_msg("kino-20261223T120102Z-dot001", ["dot"], typ="decision", subject="review this letter")
c, a = call("GET", "/messages", TM)
ids = [m["id"] for m in a["messages"]]
check("muse gets her messages, not dot's", "kino-20261223T120100Z-job001" in ids and "kino-20261223T120102Z-dot001" not in ids, ids)
check("high priority first", ids[0] == "kino-20261223T120100Z-job001", ids)
c, a = call("POST", "/messages/kino-20261223T120101Z-note01/ack", TM)
check("ack", c == 200 and a["acknowledged"])
c, a = call("GET", "/messages", TM)
check("acked message no longer listed", "kino-20261223T120101Z-note01" not in [m["id"] for m in a["messages"]])
c, a = call("GET", "/messages", TD)
check("dot still has the shared one", "kino-20261223T120101Z-note01" in [m["id"] for m in a["messages"]])
check("ack of a message not for you -> 404", call("POST", "/messages/kino-20261223T120102Z-dot001/ack", TM)[0] == 404)

# jobs = Kino's own delegation store (never a message)
import kino_delegate as DL
DL.LOG, DL.MEDIA = os.path.join(T, "deleg.log"), os.path.join(T, "media")
DP = DBP + ".deleg"


def kino_job(to, brief="find 3 Afro hairdressers near Evry (synthetic)", deadline_h=2, now=None):
    j = DL.new_job(to, "provider_search", brief, {"lead_id": "lead-synth-1"}, "high", deadline_h, now or time.time())
    d = os.path.join(REPO, DL.ROOT, "jobs", "kino")
    os.makedirs(d, exist_ok=True)
    json.dump(j, open(os.path.join(d, j["job_id"] + ".json"), "w", encoding="utf-8"))

    def f(st):
        st["jobs"][j["job_id"]] = {"to": to, "type": j["task_type"], "t": now or time.time(), "deadline": DL._ts(j["deadline"]),
                                   "priority": "high", "status": "submitted", "why": "test", "brief": j["brief"],
                                   "inputs": j["inputs"], "lead_id": "lead-synth-1"}
    DL._mut(f, DP)
    return j["job_id"]


J = kino_job("muse")
JD = kino_job("dot")
JOLD = kino_job("muse", deadline_h=0.25, now=time.time() - 3600)          # its deadline passed
c, a = call("GET", "/jobs", TM)
got = [j["job_id"] for j in a["jobs"]]
check("jobs come from his delegation store, and only open in-date ones for her", got == [J], got)
check("a historical research_request MESSAGE is not a job", "kino-20261223T120100Z-job001" not in got)
check("the job carries its brief and deadline", a["jobs"][0]["brief"].startswith("find 3") and a["jobs"][0]["deadline"])
check("a past-deadline job cannot be claimed", call("POST", "/jobs/%s/claim" % JOLD, TM)[0] == 410)
check("dot cannot claim muse's job", call("POST", "/jobs/%s/claim" % J, TD)[0] == 404)
c, a = call("POST", "/jobs/%s/claim" % J, TM, {"worker": "runner-A", "lease_s": 60})
LID = a.get("lease_id")
check("claim gives one worker a lease id", c == 200 and a["worker"] == "runner-A" and LID, a)
s1 = json.load(open(os.path.join(KT.status_dir(DBP), "muse", J + ".json"), encoding="utf-8"))
check("claim = 'accepted' status for his delegation check", s1["status"] == "accepted")
ended = DL.check(REPO, time.time(), DP)
check("his delegation store sees it accepted", DL._load(DP)["jobs"][J]["status"] == "accepted" and J not in [e["job_id"] for e in ended])
check("the past-deadline job expired in his store", DL._load(DP)["jobs"][JOLD]["status"] == "expired")
c, a = call("POST", "/jobs/%s/claim" % J, TM, {"worker": "runner-B"})
check("second worker refused while leased (no double contact)", c == 409, a)
c, a = call("POST", "/jobs/%s/claim" % J, TM, {"worker": "runner-A", "lease_id": LID, "lease_s": 60})
check("the holder renews with its lease id", c == 200 and a["renewed"] and a["lease_id"] == LID, a)
res = {"status": "done", "result": {"summary": "3 providers found (synthetic)",
                                    "findings": [{"claim": "salon A", "source": "https://example.org/a", "confidence": 0.8}]}}
check("result without a lease id refused", call("POST", "/jobs/%s/result" % J, TM, res)[0] == 409)
c, a = call("POST", "/jobs/%s/result" % J, TM, dict(res, lease_id=LID), now=time.time() + 120)
check("result after the lease ran out refused", c == 409 and "ran out" in a["error"], a)
c, a = call("POST", "/jobs/%s/claim" % J, TM, {"worker": "runner-B"}, now=time.time() + 120)
LID2 = a.get("lease_id")
check("expired lease -> another worker may take it, new lease id", c == 200 and a["worker"] == "runner-B" and LID2 != LID, a)
check("the old worker's lease id no longer works",
      call("POST", "/jobs/%s/result" % J, TM, dict(res, lease_id=LID), now=time.time() + 130)[0] == 409)
check("a done result needs content", call("POST", "/jobs/%s/result" % J, TM, {"status": "done", "lease_id": LID2},
                                          now=time.time() + 130)[0] == 400)
c, a = call("POST", "/jobs/%s/result" % J, TM, dict(res, lease_id=LID2), now=time.time() + 130)
check("result stored", c == 202 and a["stored"], a)
c, a = call("POST", "/jobs/%s/result" % J, TM, dict(res, lease_id=LID2), now=time.time() + 131)
check("same result again -> duplicate, nothing re-run", c == 200 and a.get("duplicate"), a)
c, a = call("POST", "/jobs/%s/result" % J, TM, {"status": "done", "lease_id": LID2, "result": {"summary": "other"}},
            now=time.time() + 132)
check("a second, different result -> 409", c == 409, a)
check("finished job cannot be claimed again", call("POST", "/jobs/%s/claim" % J, TM, now=time.time() + 133)[0] == 409)
ended = DL.check(REPO, time.time(), DP)
check("Kino's delegation check ends the job with her result",
      [e["job_id"] for e in ended] == [J] and DL._load(DP)["jobs"][J]["result"]["summary"].startswith("3 providers"), ended)
check("the finished job is gone from her list", J not in [j["job_id"] for j in call("GET", "/jobs", TM)[1]["jobs"]])
rel = KI.archive_spool(REPO, DBP)
check("the job status gets its Git copy (same path as Git teammates)",
      "radar/coordination/jobs/status/muse/%s.json" % J in rel, rel)

# simultaneous claims: exactly one worker wins
JC = kino_job("muse", brief="concurrency test (synthetic)")
wins = []


def grab(k):
    c, a = call("POST", "/jobs/%s/claim" % JC, TM, {"worker": "w%d" % k})
    if c == 200:
        wins.append(k)


ths = [threading.Thread(target=grab, args=(k,)) for k in range(12)]
[t.start() for t in ths]
[t.join() for t in ths]
check("12 workers claim at once -> exactly one lease", len(wins) == 1, wins)

# 12-24 (Dot): the claim's 200 is lost; the same worker retries with the same claim_id -> same lease, others still 409
JL = kino_job("muse", brief="lost response test (synthetic)")
c, a = call("POST", "/jobs/%s/claim" % JL, TM, {"worker": "runner-L", "claim_id": "req-1"})
LL = a.get("lease_id")                                      # the client never sees this answer
c, a = call("POST", "/jobs/%s/claim" % JL, TM, {"worker": "runner-L"})
check("retry WITHOUT claim_id still refused (old behaviour kept)", c == 409, a)
c, a = call("POST", "/jobs/%s/claim" % JL, TM, {"worker": "runner-L", "claim_id": "req-1"})
check("lost 200: same worker + same claim_id gets the same lease back", c == 200 and a["lease_id"] == LL and a["renewed"], a)
c, a = call("POST", "/jobs/%s/claim" % JL, TM, {"worker": "runner-L", "claim_id": "req-2"})
check("same worker, other claim_id -> refused", c == 409, a)
c, a = call("POST", "/jobs/%s/claim" % JL, TM, {"worker": "runner-X", "claim_id": "req-1"})
check("another worker with the same claim_id -> refused", c == 409 and "lease_id" not in a, a)
c, a = call("POST", "/jobs/%s/claim" % JL, TD, {"worker": "runner-L", "claim_id": "req-1"})
check("another agent with the same worker + claim_id -> not her job", c == 404, a)
c, a = call("POST", "/jobs/%s/result" % JL, TM, dict(res, lease_id=LL))
check("the recovered lease submits the result", c == 202, a)

# files: images, documents, audio, video
import io
import zipfile
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
PDF = b"%PDF-1.4\n%synthetic\n"
MP3 = b"ID3\x03\x00" + b"\x00" * 64
MP4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 64
WAV = b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 32
zb = io.BytesIO()
with zipfile.ZipFile(zb, "w") as z:
    z.writestr("[Content_Types].xml", "<Types/>")
    z.writestr("word/document.xml", "<w:document/>")
DOCX = zb.getvalue()
fid = {}
for name, data, mime in (("flyer.png", PNG, "image/png"), ("brief.pdf", PDF, "application/pdf"), ("note.mp3", MP3, "audio/mpeg"),
                         ("clip.mp4", MP4, "video/mp4"), ("voice.wav", WAV, "audio/wav"),
                         ("offer.docx", DOCX, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")):
    c, a = call("POST", "/files?name=%s&to=kino" % name, TM, data)
    fid[name] = a.get("file_id")
    check("upload %s -> %s" % (name, mime), c == 201 and a["type"] == mime, a)
c, a = call("POST", "/files?name=flyer.png&to=kino", TM, PNG)
check("same file again -> duplicate, one copy", c == 200 and a["duplicate"] and a["file_id"] == fid["flyer.png"])
check("an .exe is refused", call("POST", "/files?name=x.exe", TM, b"MZ\x90\x00" + b"\x00" * 64)[0] == 415)
check("a fake png (wrong bytes) is refused", call("POST", "/files?name=x.png", TM, b"hello")[0] == 415)
check("a zip renamed docx without office content is refused", call("POST", "/files?name=x.docx", TM,
                                                                     b"PK\x03\x04" + b"\x00" * 40)[0] == 415)
c, a = call("POST", "/files?name=page.html", TM, b"<script>alert(1)</script>")
check("html is kept as plain text, never served as a page", c == 201 and a["type"] == "text/plain", a)
check("a file over the size limit -> 413", call("POST", "/files?name=big.pdf", TM, b"%PDF" + b"0" * (KT.FILE_MAX + 1))[0] == 413)
c, a = KT.handle("GET", KT.PREFIX + "/files/" + fid["clip.mp4"], H(TM), b"", "1.2.3.4", REPO, DBP, SEC)
check("download gives the same bytes back", c == 200 and a["_raw"] == MP4 and a["_type"] == "video/mp4")
check("dot cannot read a file not shared with dot", call("GET", "/files/" + fid["clip.mp4"], TD)[0] == 404)
c, a = call("POST", "/files?name=flyer.png&to=dot", TM, PNG)
check("sharing it later widens its readers", "dot" in a["readers"])
check("now dot can read it", call("GET", "/files/" + fid["flyer.png"], TD)[0] == 200)
c, a = KT.put_file("kino", PDF + b"kino", "brief-for-dot.pdf", ["dot"], DBP)
check("Kino sends a mission attachment to dot", c == 201 and call("GET", "/files/" + a["file_id"], TD)[0] == 200)
check("muse cannot read Kino's file for dot", call("GET", "/files/" + a["file_id"], TM)[0] == 404)
check("a path-trick id -> 404", call("GET", "/files/..%2Fsecret.json", TM)[0] == 404)
c, a = call("GET", "/files", TM)
check("list shows her files", fid["offer.docx"] in [f["file_id"] for f in a["files"]])

# a message with attachments: checked at the door, Kino sees what each file is
def amsg(mid, at):
    return {"id": mid, "to": ["kino"], "type": "finding", "subject": "flyer for the salon (synthetic)", "body": "see file",
            "attachments": at}
c, a = call("POST", "/messages", TM, amsg("att-1", [{"file_id": fid["flyer.png"], "caption": "draft flyer"}]))
check("a message with her uploaded file is accepted", c == 202, a)
row = KI._db(DBP).execute("SELECT raw FROM events WHERE id='att-1'").fetchone()
at = json.loads(row[0]).get("attachments") or [{}]
check("Kino's stored copy names the file and its type", at[0].get("name") == "flyer.png" and at[0].get("type") == "image/png", at)
check("he can open it", KT.get_file("kino", at[0]["file_id"], DBP)[0] == 200)
c, a = call("POST", "/messages", TD, dict(amsg("att-2", [{"file_id": fid["clip.mp4"]}]), **{}))
check("dot cannot attach a file of muse's she was never given -> 400 with the reason", c == 400 and a["errors"], a)
check("nothing was stored for that refused message", KI._db(DBP).execute("SELECT 1 FROM events WHERE id='att-2'").fetchone() is None)
c, a = call("POST", "/messages", TM, amsg("att-3", [{"file_id": "f-" + "0" * 24}]))
check("an unknown file id is refused", c == 400)
c, a = call("POST", "/messages", TM, amsg("att-4", ["just text"]))
check("a malformed attachment is refused with its reason", c == 400 and any("attachment" in e for e in a["errors"]), a)
c, a = call("POST", "/messages", TM, amsg("att-1", [{"file_id": fid["flyer.png"]}]))
check("the same message again -> duplicate", c == 200 and a["duplicate"])

# a result with files reaches Kino's delegation store as real files
JF = kino_job("muse", brief="make a flyer (synthetic)")
c, a = call("POST", "/jobs/%s/claim" % JF, TM, {"worker": "r1"})
LF = a["lease_id"]
check("a result citing an unknown file is refused", call("POST", "/jobs/%s/result" % JF, TM, {
    "lease_id": LF, "status": "done", "result": {"summary": "x", "files": [{"file_id": "f-" + "0" * 24}]}})[0] == 400)
c, a = call("POST", "/jobs/%s/result" % JF, TM, {"lease_id": LF, "status": "done", "result": {
    "summary": "flyer + voice note (synthetic)", "files": [{"file_id": fid["flyer.png"], "caption": "flyer"},
                                                           {"file_id": fid["voice.wav"], "caption": "voice"}]}})
check("result with two files stored", c == 202, a)
ended = DL.check(REPO, time.time(), DP)
fl = (DL._load(DP)["jobs"][JF].get("result") or {}).get("files") or []
check("Kino gets both files, bytes identical", [f["kind"] for f in fl] == ["file", "file"] and
      open(fl[0]["local"], "rb").read() == PNG and open(fl[1]["local"], "rb").read() == WAV, fl)

# heartbeat + status
c, a = call("POST", "/heartbeat", TM, {"usage_pct": 16, "available": True, "open": 2})
check("heartbeat", c == 200)
v = KI.status_view(time.time(), DBP)
check("heartbeat published in status file view", v["teammates"].get("muse", {}).get("said", {}).get("usage_pct") == 16, v.get("teammates"))
c, a = call("GET", "/status", TM)
check("status shows only her submissions", a["items"] and all(x["from"] == "muse" for x in a["items"].values()))

# rate limit per agent
KT._HITS.clear()
t0 = time.time()
codes = [call("GET", "/ping", TD, now=t0)[0] for _ in range(KT.RATE + 1)]
check("rate limit per agent -> 429", codes[-1] == 429 and codes[0] == 200)
check("muse unaffected by dot's limit", call("GET", "/ping", TM, now=t0)[0] == 200)
KT._HITS.clear()

# simultaneous submissions
errs = []


def burst(k):
    for i in range(10):
        c, a = call("POST", "/messages", TM if k % 2 else TD, {"id": "x-%d-%d" % (k, i), "to": ["kino"], "subject": "s"})
        if c != 202:
            errs.append((c, a))


ths = [threading.Thread(target=burst, args=(k,)) for k in range(6)]
[t.start() for t in ths]
[t.join() for t in ths]
cdb = KI._db(DBP)
n = cdb.execute("SELECT COUNT(*) FROM events WHERE id LIKE 'x-%'").fetchone()[0]
cdb.close()
check("60 simultaneous submissions, all stored once", n == 60 and not errs, (n, errs[:2]))

# revoke + restart (module reload = new process state; DB persists)
KT.revoke("dot", SEC)
check("revoked credential -> 401", call("GET", "/ping", TD)[0] == 401)
importlib.reload(KT)
KT.LOG = os.path.join(T, "api.log")
c, a = call("GET", "/jobs", TM)
check("after restart a finished job stays finished", J not in [j["job_id"] for j in a["jobs"]], a)
c, a = call("POST", "/jobs/%s/claim" % JC, TM, {"worker": "after-restart"})
check("after restart a live lease still holds", c == 409, a)
c, a = call("POST", "/messages", TM, m1)
check("after restart a duplicate is still a duplicate", a.get("duplicate"))

# Git outage: repo folder without git -> API still serves (no git call in the request path)
c, a = call("GET", "/messages", TM)
check("API works with no Git at all", c == 200)

# internal error never leaks or stores half
c, a = KT.handle("POST", KT.PREFIX + "/messages", H(TM), b"{}", "", "/nonexistent\0bad", DBP, SEC)
check("bad state -> clean JSON error, no crash", c in (400, 500))

shutil.rmtree(T, ignore_errors=True)
print("%d passed, %d failed" % (OK, FAIL))
sys.exit(1 if FAIL else 0)

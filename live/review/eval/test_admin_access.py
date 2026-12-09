"""2026-12-09 owner point 4: the owner does not automatically read members' confidential material. Explicit, time-limited,
logged admin pass. Synthetic people, temp files, no model."""
import json, os, sys, tempfile, time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
T = tempfile.mkdtemp(prefix="kadm_")
import kino_own as KO

KO.ADMIN, KO.ADMIN_LOG, KO.CONFIG, KO.LOG = (os.path.join(T, n) for n in ("adm.json", "adm.log", "cfg.json", "own.log"))
KO.SOURCES = lambda: {
    "kctest_ana": {"text": "my shop is Boulangerie Zorvane, call 0611223344", "names": ["kctest_ana"], "ai": ""},
    "kctest_bo": {"text": "I teach guitar near Quimvelle", "names": ["kctest_bo"], "ai": ""},
    "kino": {"text": "owner notes", "names": ["kino"], "ai": ""},
}
KO.person = lambda u: u
KO.build(force=True)
ok = fail = 0


def chk(c, m):
    global ok, fail
    ok, fail = ok + bool(c), fail + (not c)
    print(("ok   " if c else "FAIL ") + m)


def mode(v):
    json.dump({"owner_privacy": v} if v else {}, open(KO.CONFIG, "w"))


TXT = "line one\nAna said Boulangerie Zorvane is struggling, number 0611223344\nline three"
REC = {"src": "kctest_ana", "text": "private worry"}

mode("on")
o, n = KO.screen(TXT, "kino", "prompt", likely=False)
chk("Zorvane" not in o and n == 1, "on: the owner's prompt loses another member's marks")
chk(not KO.mine(REC, "kino"), "on: the owner does not get a member's stamped record")
chk(KO.mine({"src": "kino", "text": "x"}, "kino"), "on: the owner keeps his own records")
chk(KO.mine({"src": "", "text": "nobody's"}, "kino"), "on: nobody's records stay open")
r, c = KO.cut("Sure. Call her at 0611223344 today.", "kino", "reply")
chk("0611223344" not in r and c == 1, "on: the owner's reply is cut like a member's")
chk(KO.admin_open("kctest_bo", 30, "curious")["err"] == "owner only", "a member cannot open a pass")
chk(KO.admin_open("kino", 30, "")["err"], "a pass needs a reason")
p = KO.admin_open("kino", 600, "refund dispute check", now=time.time())
chk(p["until"] - p["t"] == KO.ADMIN_MAX_S, "a pass is capped at %d h" % (KO.ADMIN_MAX_S // 3600))
o, n = KO.screen(TXT, "kino", "prompt", likely=False)
chk("Zorvane" in o and n == 0, "pass open: the owner reads")
chk(KO.mine(REC, "kino"), "pass open: the stamped record is open to the owner")
chk(not KO.mine(REC, "kctest_bo"), "pass open: still never another member")
lg = open(KO.ADMIN_LOG, encoding="utf-8").read()
chk("OPEN by=kino" in lg and "READ reader=kino" in lg and "refund dispute" in lg, "the opening and each read are logged with the reason")
chk("0611223344" not in lg and "Zorvane" not in lg, "the log carries no member content")
KO.admin_close("kino")
chk(not KO.mine(REC, "kino") and "CLOSE" in open(KO.ADMIN_LOG, encoding="utf-8").read(), "closed: back to screened, close logged")
json.dump({"t": 1, "until": time.time() - 5, "why": "old", "by": "kino"}, open(KO.ADMIN, "w"))
chk(KO.admin_pass() is None and not KO.mine(REC, "kino"), "an expired pass opens nothing")

mode("shadow")
o, n = KO.screen(TXT, "kino", "prompt", likely=False)
chk("Zorvane" in o and "WOULD reader=kino" in open(KO.ADMIN_LOG, encoding="utf-8").read(), "shadow: owner still reads, the loss is counted")
o, n = KO.screen(TXT, "kctest_bo", "prompt", likely=False)
chk("Zorvane" not in o, "shadow: members screened as before")
mode("")
chk(KO.owner_mode() == "shadow", "absent key = shadow")
mode("admin_all")
chk(KO.mine(REC, "kino"), "admin_all: the old behaviour (rollback)")
print("RESULT %s (%d ok, %d fail)" % ("OK" if not fail else "FAIL", ok, fail))

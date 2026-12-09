"""2026-12-09 point 5: one member erased everywhere, nobody else touched, nothing comes back. Temp folder, synthetic data,
no live store, no live lock."""
import io, json, os, sqlite3, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "robots"))
import kino_erase as KE, kino_lifemem as LM, kino_recall as KR

T = tempfile.mkdtemp(prefix="erase_")
KE.ROOT = T
LM.DB, LM.LOG, LM.CONFIG = os.path.join(T, "kino_lifemem.sqlite"), os.path.join(T, "lm.log"), os.path.join(T, "none.json")
LM.EMBED = lambda texts: [[0.1] * 4 for _ in texts]          # no live model, no live cache
KR.DB, KR.LOG = os.path.join(T, "kino_embed.sqlite"), os.path.join(T, "kr.log")
R = {"ok": 0, "fail": 0}


def chk(c, m):
    R["ok" if c else "fail"] += 1
    print(("ok   " if c else "FAIL ") + m)


def w(name, d):
    os.makedirs(os.path.dirname(os.path.join(T, name)), exist_ok=True)
    io.open(os.path.join(T, name), "w", encoding="utf-8").write(json.dumps(d))


def r(name):
    return json.load(io.open(os.path.join(T, name), encoding="utf-8"))


A, B = "u_kctest_ea", "u_kctest_eb"
NL = chr(10)
LOG0 = NL.join(["12:00 reply to kctest_alice: rent talk", "12:01 reply to kctest_bob", "12:02 kctest_alicex other", ""])
w("persons.json", {A: "kctest_alice", B: "kctest_bob"})
w("kino_trust.json", {"kctest_alice": {"note": "alice private worry about rent"}, "kctest_bob": {"note": "bob ok"}})
w("kino_psyche.json", {"persons": {"kctest_alice": {"mood": "alice sad"}, "kctest_bob": {"mood": "bob fine"}}, "v": 1})
w("kino_beliefs.json", {"items": [{"uid": A, "text": "alice believes in ghosts"}, {"uid": B, "text": "bob likes tea"}]})
w("kino_missions.json", [{"cid": "chat_alice_1", "what": "alice mission"}, {"cid": "chat_bob_1", "what": "bob mission"}])
w("kino_ledger.json", {"rows": [{"uid": A, "amount": 15}]})
w("kino_dream.json", {"dreams": ["a dream where kctest_alice laughed"]})
w("chats/chat_alice_1.json", {"id": "chat_alice_1", "uid": A, "msgs": [{"role": "user", "text": "alice secret message here"}]})
io.open(os.path.join(T, "chats", "chat_alice_1.log"), "w").write("log")
io.open(os.path.join(T, "kino_one.log"), "w").write(LOG0)
w("chats/_trash/chat_alice_0.json", {"id": "chat_alice_0", "uid": A, "msgs": [{"role": "user", "text": "alice old trashed chat"}]})
w("chats/chat_bob_1.json", {"id": "chat_bob_1", "uid": B, "msgs": [{"role": "user", "text": "bob message"}]})
w("chat_memory/%s.json" % A, {"notes": ["alice note"]})
w("kino_person.json.123.tmp", {"kctest_alice": "stale copy"})
os.utime(os.path.join(T, "kino_person.json.123.tmp"), (time.time() - 3600, time.time() - 3600))
s1 = LM.add("kctest_alice", "alice is looking for a new flat", kind="ongoing", t=time.time() - 86400)
LM.add("kctest_bob", "bob is training for a marathon", kind="ongoing", t=time.time() - 86400)
c = sqlite3.connect(os.path.join(T, "kino_embed.sqlite"))
c.execute("CREATE TABLE v (k TEXT PRIMARY KEY, model TEXT, dim INT, vec BLOB, t REAL)")
for t in ("alice secret message here", "alice believes in ghosts", "bob likes tea"):
    c.execute("INSERT INTO v VALUES (?,?,?,?,?)", (KR._key("bge-m3", t), "bge-m3", 1, KR._pack([0.1]), 0))
c.commit(); c.close()

before = json.dumps({f: r(f) for f in ("kino_trust.json", "kino_psyche.json", "kino_beliefs.json")})
dry = KE.erase(A, dry=True)
chk(json.dumps({f: r(f) for f in ("kino_trust.json", "kino_psyche.json", "kino_beliefs.json")}) == before, "dry run changes nothing")
chk(dry["stores"].get("kino_trust") == 1 and dry["stores"].get("kino_beliefs") == 1, "dry run lists what would go")
rep = KE.erase(A, dry=False)
chk("kctest_alice" not in r("kino_trust.json") and "kctest_bob" in r("kino_trust.json"), "per-person store: alice gone, bob kept")
chk("kctest_alice" not in r("kino_psyche.json")["persons"] and r("kino_psyche.json")["v"] == 1, "nested key gone, rest intact")
chk([x["uid"] for x in r("kino_beliefs.json")["items"]] == [B], "owned list items gone")
chk([x["cid"] for x in r("kino_missions.json")] == ["chat_bob_1"], "items tied to her chats gone")
chk(r("kino_ledger.json")["rows"] and "kino_ledger" in rep["kept"], "money records kept and named as kept")
chk(not os.path.exists(os.path.join(T, "chats", "chat_alice_1.json")) and not os.path.exists(os.path.join(T, "chats", "chat_alice_1.log")),
    "her chat + log deleted (not moved)")
chk(not os.path.exists(os.path.join(T, "chats", "_trash", "chat_alice_0.json")), "her trashed chat deleted too")
chk(os.path.exists(os.path.join(T, "chats", "chat_bob_1.json")), "bob's chat kept")
chk(not os.path.exists(os.path.join(T, "chat_memory", "%s.json" % A)), "memory notes deleted")
chk(A not in r("persons.json") and B in r("persons.json"), "persons map")
chk(not os.path.exists(os.path.join(T, "kino_person.json.123.tmp")), "stale temp copy deleted")
c = sqlite3.connect(os.path.join(T, "kino_embed.sqlite"))
left = [k for (k,) in c.execute("SELECT k FROM v")]
c.close()
chk(left == [KR._key("bge-m3", "bob likes tea")], "vectors of her words gone, bob's kept")
chk(not [x for x in LM.all_for("kctest_alice") if x.get("what")] and LM.all_for("kctest_bob"), "life memory forgotten, bob's kept")
chk(rep["mentions_left"].get("kino_dream.json") == 1, "free-text mention counted for a human decision")
chk(io.open(os.path.join(T, "kino_one.log")).read() == LOG0.split(NL, 1)[1], "log lines naming her go; others (and a longer id) stay")
chk(KE.erased(A) and KE.erased("kctest_alice") and not KE.erased(B), "erasure register (hashes)")
chk("kctest_alice" not in io.open(os.path.join(T, "kino_erased.json")).read(), "register holds no readable id")
again = KE.erase(A, dry=True)
chk(not again["stores"] and not again["files"].get("chats") and again["vectors_removed"] == 0, "nothing comes back: a second look finds nothing")
try:
    KE.erase("kino", dry=True); chk(False, "refuses to erase kino")
except ValueError:
    chk(True, "refuses to erase kino")
print("RESULT %s (%d ok, %d fail)" % ("OK" if not R["fail"] else "FAIL", R["ok"], R["fail"]))

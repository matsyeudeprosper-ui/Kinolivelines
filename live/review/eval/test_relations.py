"""2026-12-09 (owner review point 8): consent-based relational memory (kino_relations). Synthetic members, temp store, own
lock, a stub meaning function, a module clock - no model, no network, no real member, the live store is never touched."""
import os, sys, tempfile, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
T = tempfile.mkdtemp(prefix="krel_")
import kino_state
import kino_relations as KR

LIVE = KR.STORE
live_existed = os.path.exists(LIVE)
KR.STORE, KR.LOG, KR._LK = os.path.join(T, "rel.json"), os.path.join(T, "rel.log"), kino_state.xlock("kctest_relations")
NOW = [1796000000.0]
KR.CLOCK = lambda: NOW[0]
KR.PERSON = lambda u: {"kino": "kino", "std": "kino", "expenses": "kino"}.get(u, u)    # the owner's logins = one person
N, F = [0], [0]


def ok(c, what):
    N[0] += 1
    print(("  ok    " if c else "  FAIL  ") + what)
    if not c:
        F[0] += 1


A, B, C, OW, OW2 = "kctest991", "kctest992", "kctest993", "kino", "std"
ok(KR.propose_start(A, "X").get("err", "").startswith("test account"), "the live rule: a test account never starts a shared project")
ok(KR.invite_open("abc", A).get("err") == "test account", "the live rule: a test account never joins one")
KR._is_test = lambda uid: False           # the synthetic kctest members below stand for real members
PRIV = {A: ["Zorvelle", "Quimbaya-sur-Lac", "0611223344"], B: ["Thandrik", "Port-Velmont", "0799887766"],
        C: ["Oswinna", "Bryndale", "0455667788"], OW: ["Halcyra", "Mont-Ferrelle", "0122334455"]}
# their private conversations, in a temp chats folder: nothing of these may ever reach any block
os.makedirs(os.path.join(T, "chats"))
for u, P in PRIV.items():
    json.dump({"uid": u, "msgs": [{"role": "user", "text": "secret: my sister %s lives in %s, call %s" % tuple(P)}]},
              open(os.path.join(T, "chats", u + "_1.json"), "w", encoding="utf-8"))


def sim_for(key):          # stub meaning: the project whose text holds the key is "what this moment is about"
    return lambda cue, texts: [0.9 if key in t else 0.1 for t in texts]


def everything(reader):
    return KR.block(reader, "x", sim=lambda cue, texts: [0.9] * len(texts)) + " " + KR.allowed_text(reader)


def private_sweep(label, shared=()):
    for r in (A, B, C, OW, OW2):
        txt = everything(r)
        for u, P in PRIV.items():
            if KR.PERSON(u) != KR.PERSON(r):
                ok(not any(x in txt for x in P if x not in shared), "%s: no private fact of %s reaches %s" % (label, u, r))


# ---- 1. an unverified claim creates nothing
q = KR.propose_start(A, "Maison du lac", kind="his wife", scope="the renovation plan and budget", other="matsy")
ok(q.get("key") and q["for"] == A, "a #projet line makes a pending card for the member who asked")
ok(KR.block(OW, "renovation") == "" and KR.block(A, "renovation") == "", "before any tap: no project, no link, nothing in any block")
ok(KR.verified(A) == "", "a claim in chat verifies nobody")
ok(KR.confirm(q["key"], B).get("err") == "not yours", "another member cannot confirm someone else's card")
ok(KR.confirm(q["key"], OW).get("err") == "not yours", "the owner cannot confirm a member's card either")
ok(KR.propose_start(A, "X", other="kctest992").get("err"), "a member cannot name another member by account (no lookup of people)")

# ---- 2. A confirms her side; the owner's side is a card in the owner's chat
r = KR.confirm(q["key"], A, name="Member A")
ok(r.get("ok") and r.get("pid") and r.get("deliver", {}).get("to") == "kino", "A's tap creates the project and a join card for the owner")
P1 = r["pid"]
ok(KR.verified(A) == "account", "A is verified by her own logged-in tap")
ok(KR.block(OW, "renovation") == "", "until the owner taps, he sees nothing of the project")
d0 = KR._load()
rel = [x for x in d0["relations"].values() if x["pid"] == P1][0]
ok(rel["confirmed"] == [A], "the stated link is one-sided until the other confirms")
jk = r["deliver"]["card"]["key"]
ok(KR.confirm(jk, C).get("err") == "not yours", "the owner's join card cannot be taken by another member")
ok(KR.confirm(jk, OW2).get("ok"), "the owner joins from his other login (same person)")
d0 = KR._load()
rel = [x for x in d0["relations"].values() if x["pid"] == P1][0]
ok(sorted(rel["confirmed"]) == sorted([A, "kino"]), "the link is now confirmed by both, each from their own account")
ok("his wife" in KR.block(A, "renovation", sim=sim_for("Maison")), "the confirmed link is known to its parties")

# ---- 3. filing: only under one's own active grant
n1 = KR.add_note(A, P1, "budget 40k, roof first, %s" % PRIV[A][1])      # she chooses to share her town into the project
ok(n1.get("ok"), "A files a note under her grant")
ok(KR.add_note(OW, P1, "the owner's idea").get("err"), "the owner has granted nothing yet: nothing of his can be filed")
bo = KR.block(OW, "roof budget", sim=sim_for("Maison"))
ok("budget 40k" in bo and "PARTAG" in bo, "the owner sees A's shared note, labelled as shared with consent")
ok(PRIV[A][1] in bo and PRIV[A][0] not in bo and PRIV[A][2] not in bo,
   "what she shared into the project is there; what stayed in her private chat is not")
ok(PRIV[A][1] in KR.allowed_text(OW), "the privacy screen is told her shared words are allowed for the owner")
g = KR.propose_grant(OW, P1, "my calendar for the works")
ok(KR.confirm(g["key"], OW).get("ok"), "the owner grants his own side, for this project")
ok(KR.add_commitment(OW, P1, "call the roofer", due="15/12").get("ok"), "a joint commitment filed under his grant")
ba = KR.block(A, "roof", sim=sim_for("Maison"))
ok("call the roofer" in ba and "15/12" in ba, "A sees the owner's commitment")

# ---- 4. scope: project A's consent is not project B's
s2 = KR.propose_start(A, "Atelier poterie", scope="opening hours", other="")
r2 = KR.confirm(s2["key"], A)
P2, code = r2["pid"], r2.get("code")
ok(code and not r2.get("deliver"), "a project with a non-owner person: an invite code A hands over herself")
ok(KR.invite_open(code, A).get("err"), "the inviter cannot open her own code")
j2 = KR.invite_open(code, C)
ok(KR.confirm(j2["key"], C).get("ok"), "C joins with the code, from her own account")
ok(KR.invite_open(code, B).get("err"), "a used code opens nothing for anybody else")
ok(KR.add_note(A, P2, "pottery opens at 9").get("ok"), "A files into project 2 under project 2's grant")
bo = everything(OW)
ok("pottery" not in bo and "Atelier" not in bo, "the owner sees nothing of project 2 (not a member, no grant)")
bc = everything(C)
ok("budget 40k" not in bc and "roofer" not in bc and "Maison" not in bc, "C sees nothing of project 1")
ok("pottery opens at 9" in bc, "C sees project 2's shared note")
ok(KR.add_note(C, P1, "intrusion").get("err"), "a non-member cannot file into project 1")
ok(KR.propose_grant(C, P1, "anything").get("err"), "a non-member cannot even propose a grant there")
ok(KR.add_note(C, P2, "C's thought").get("err"), "C joined but granted nothing: nothing of hers can be filed")

# ---- 5. relevance by meaning; no meaning answer -> headlines only
bm = KR.block(A, "pottery", sim=sim_for("poterie"))
ok("pottery opens at 9" in bm and "budget 40k" not in bm and "Maison du lac" in bm,
   "the moment is about project 2: its context in full, project 1 as a one-line headline")
bn = KR.block(A, "anything", sim=lambda cue, texts: None)
ok("budget 40k" not in bn and "pottery opens" not in bn and "Maison du lac" in bn, "no meaning answer: headlines only")

# ---- 6. revocation takes effect at once; the record stays
private_sweep("before revocation", shared=(PRIV[A][1],))     # her town: she put it into project 1 herself
ok(KR.revoke(A, pid=P1).get("revoked") == 1, "A revokes her permission for project 1")
bo = everything(OW)
ok("budget 40k" not in bo and PRIV[A][1] not in bo, "from that instant the owner's context no longer carries her note")
ok("pottery" not in bo, "and still nothing of project 2")
ok("call the roofer" in KR.block(OW, "roof", sim=sim_for("Maison")), "his own commitment is still his")
ok("call the roofer" in KR.block(A, "roof", sim=sim_for("Maison")), "her revocation does not take back what HE granted")
ok("pottery opens at 9" in KR.block(C, "pottery", sim=sim_for("poterie")), "revoking project 1 leaves project 2 untouched")
ok(KR.add_note(A, P1, "after revoke").get("err"), "nothing more can be filed under a revoked grant")
m = KR.mine(A)
p1 = [x for x in m if x["pid"] == P1][0]
ok(any(x["text"].startswith("budget 40k") for x in p1["filed"]) and all(g["revoked_at"] for g in p1["grants"]),
   "the record of what she shared is kept, marked revoked")
ok("Matsy" in p1["seen_by"][n1["id"]], "and who it was shown to before the revocation")
NOW[0] += 60
g2 = KR.propose_grant(A, P1, "only the roof dates")
KR.confirm(g2["key"], A)
ok("budget 40k" not in everything(OW), "a NEW grant does not bring back what was filed under the revoked one")

# ---- 7. leave; withdraw; owner vouch
KR.add_note(A, P1, "roof on 20/12")
ok("roof on 20/12" in everything(OW), "under the new grant, the new note flows")
wn = [x for x in KR.mine(A) if x["pid"] == P1][0]["filed"][-1]["id"]
ok(KR.withdraw(A, wn).get("ok") and "roof on 20/12" not in everything(OW), "one item withdrawn: gone from the owner's context at once")
ok(KR.leave(C, P2).get("ok") and "pottery" not in everything(C), "C leaves project 2: she no longer sees it")
ok(KR.vouch(A, B).get("err") == "owner only" and KR.vouch(OW, B, "B").get("ok") and KR.verified(B) == "owner",
   "only the owner can vouch for someone's identity")

# ---- 8. isolation sweep across every reader, and structural guarantees
private_sweep("after revocation")
for r in (A, B, C, OW):
    ok(all(x in KR.allowed_text(r) or x not in everything(r) for x in ["budget 40k"]), "allowed_text matches the block for %s" % r)
ok(KR.block(B, "x", sim=lambda c, t: [0.9] * len(t)) == "", "a person in no project gets nothing (no fishing by being connected)")
src = open(os.path.join(os.path.dirname(KR.__file__), "kino_relations.py"), encoding="utf-8").read()
code_only = src.split('"""', 2)[2]
ok(not any(w in code_only for w in ("CHATS", "chats", "kino_clients", "kino_online", "chart_chat", "kino_memory", "_chat_load", "elsewhere(")),
   "the module never opens a conversation, an email or a memory: no path from a relation to a private talk")
ok("OWNERS" not in code_only and "is_admin" not in code_only, "no administrator bypass: the owner is a member here")
ok(os.path.exists(LIVE) == live_existed and os.path.dirname(KR.STORE) == T, "the live store was not created or touched")

print("RESULT %s (%d ok, %d fail)" % ("OK" if not F[0] else "FAIL", N[0] - F[0], F[0]))
sys.exit(1 if F[0] else 0)

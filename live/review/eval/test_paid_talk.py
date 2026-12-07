"""test_paid_talk.py - 2026-12-07 (owner point 6): the paid-job exemption covers project talk only, with a daily bound.
The real function is lifted out of owl_app_server.py (ast) and run against a temp mission store; the real multilingual
embedding is used when it answers (kino_recall.similar), and the no-backend path is tested with a stub."""
import ast, json, os, sys, tempfile, time, types

LIVE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(LIVE, "robots"))
OK = [0, 0]


def check(name, cond):
    OK[0 if cond else 1] += 1
    print(("PASS " if cond else "FAIL ") + name)


src = open(os.path.join(LIVE, "owl_app_server.py"), encoding="utf-8").read()
tree = ast.parse(src)
fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_paid_talk_ok")
tmp = tempfile.mkdtemp()
G = {"time": time, "json": json, "os": os, "__import__": __import__, "PAID_TALK_DAY": 3, "PAID_TALK_SIM": 0.40,
     "PAID_TALK_FILE": os.path.join(tmp, "pt.json"),
     "_jload": lambda p, d: json.load(open(p, encoding="utf-8")) if os.path.exists(p) else d}
exec(compile(ast.Module([fn], []), "owl_app_server._paid_talk_ok", "exec"), G)
f = G["_paid_talk_ok"]

job = {"id": "m1", "paid": True, "status": "working", "uid": "u1", "cid": "c1", "t": time.time(),
       "what": "Studio Nadi : préparer un aperçu d'une galerie Réalisations sur son site, sans modifier le site en ligne"}
fake = types.ModuleType("kino_missions")
fake.OPEN = ("open", "working", "waiting")
fake.REVISION_DAYS = 14
fake._load = lambda: {"missions": [job]}
sys.modules["kino_missions"] = fake


def chat(text, prev="Je te montre un aperçu de la galerie demain avant 18 h, ton site ne bouge pas avant ton oui.", role="user"):
    return {"id": "c1", "msgs": [{"role": "ai", "text": prev, "t": time.time() - 60}, {"role": role, "text": text, "t": time.time()}]}


import kino_recall
emb = kino_recall.similar("test", ["test"]) is not None
print("embedding backend:", emb)
if emb:
    check("project question passes", f({"id": "u1"}, "u1", chat("tu as avancé sur la galerie ?")))
    os.remove(G["PAID_TALK_FILE"])
    check("short answer to his job message passes ('oui vas-y')", f({"id": "u1"}, "u1", chat("oui vas-y")))
    check("unrelated talk does NOT pass (football)", not f({"id": "u1"}, "u1", chat("tu as vu le match hier soir ? on a gagné 3-1, incroyable")))
    check("unrelated personal talk does NOT pass", not f({"id": "u1"}, "u1", chat("je me sens un peu seule ce soir, on peut parler de tout et de rien ?")))
    check("other language, project talk passes", f({"id": "u1"}, "u1", chat("what do you think about the gallery layout?")))
check("a file sent into the job chat passes", f({"id": "u1"}, "u1", chat("", role="image")))
check("daily bound: the 4th project message of the day is refused (bound 3)", not f({"id": "u1"}, "u1", chat("tu as avancé sur la galerie ?")))
os.remove(G["PAID_TALK_FILE"])
check("someone else's chat never passes", not f({"id": "u2"}, "u2", chat("tu as avancé sur la galerie ?")))
job["paid"] = False
check("an unpaid job gives no exemption", not f({"id": "u1"}, "u1", chat("tu as avancé sur la galerie ?")))
job["paid"] = True
real = kino_recall.similar
kino_recall.similar = lambda *a, **k: None
os.remove(G["PAID_TALK_FILE"]) if os.path.exists(G["PAID_TALK_FILE"]) else None
check("no embedding backend: the daily bound alone decides (passes)", f({"id": "u1"}, "u1", chat("n'importe quoi")))
kino_recall.similar = real
job["status"], job["closed_t"] = "done", time.time() - 3600
check("delivered job: no exemption outside the care window call", not f({"id": "u1"}, "u1", chat("tu as avancé sur la galerie ?")))
if emb:
    check("delivered job inside its revision window (care=True): project talk passes",
          f({"id": "u1"}, "u1", chat("tu peux mettre la photo des tresses boho en premier dans la galerie ?"), care=True))
print("\n%d/%d passed" % (OK[0], OK[0] + OK[1]))
sys.exit(1 if OK[1] else 0)

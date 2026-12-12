"""12-12 (owner point 4, faster file search): the "files" action finds by name and by literal text, inside his world only,
skips another person's job folder, and stops early on a time cap. Isolated: a temp world, synthetic files."""
import sys, os, tempfile, time
sys.path.insert(0, r'C:\Projects\KinoliveLines\live\robots')
import kino_work as W
F = []


def chk(name, ok):
    print(("PASS " if ok else "FAIL ") + name)
    if not ok:
        F.append(name)


root = tempfile.mkdtemp()
W.WORLD = root
W.JOBS = os.path.join(root, "jobs")
for p, t in (("home/site/index.html", "<h1>Bakery</h1>\nprice 12 EUR\n"), ("home/site/about.html", "nothing here"),
             ("home/notes.txt", "call back the bakery"), ("home/node_modules/x/index.html", "Bakery"),
             ("jobs/mOTHER/secret.txt", "Bakery secret"), ("jobs/mMINE/brief.txt", "Bakery brief")):
    fp = os.path.join(root, *p.split("/"))
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    open(fp, "w", encoding="utf-8").write(t)
other = lambda p: "mother" if os.path.join("jobs", "mOTHER").lower() in str(p).lower() else ""
r1 = W.files_search(os.path.join(root, "home"), "*.html", "")
chk("by name: both html pages, node_modules skipped", "index.html" in r1 and "about.html" in r1 and "node_modules" not in r1)
r2 = W.files_search(root, "", "bakery", other_job=other)
chk("by text, any case, with line numbers", "notes.txt" in r2 and "  2: price" not in r2 and "  1: <h1>Bakery" in r2)
chk("another person's job folder is never looked in", "secret" not in r2 and "brief.txt" in r2)
r3 = W.files_search(os.path.join(root, "home"), "index", "price")
chk("name without a wildcard matches part of it, text narrows", "index.html" in r3 and "  2: price 12 EUR" in r3 and "about" not in r3)
W.FILES_MAX_S = -1
r4 = W.files_search(root, "", "")
chk("time cap -> stops early and says so", "STOPPED EARLY" in r4)
chk("the action is listed for him", '"action": "run|write|read|files|' in open(W.__file__, encoding="utf-8").read())
print("ALL OK" if not F else "SOME FAILED")

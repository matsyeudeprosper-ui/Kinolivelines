"""test_deliverable.py - 2026-12-07 (owner point 7): deliverables are OPENED before a paid job closes. Offline: a local
HTTP server on 127.0.0.1 serves temp pages; temp files on disk. Also checks kino_missions refuses the close on a broken one."""
import base64, functools, http.server, os, sys, tempfile, threading

ROB = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "robots")
sys.path.insert(0, ROB)
import kino_deliverable as D

OK = [0, 0]


def check(name, cond):
    OK[0 if cond else 1] += 1
    print(("PASS " if cond else "FAIL ") + name)


tmp = tempfile.mkdtemp()
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
TXT = "<p>" + "Atelier Lumen - tresses et coiffures afro, rendez-vous du mardi au samedi. " * 3 + "</p>"
open(os.path.join(tmp, "ok.png"), "wb").write(PNG)
open(os.path.join(tmp, "good.html"), "w", encoding="utf-8").write("<html><head><title>Atelier Lumen</title></head><body>%s<img src='ok.png'></body></html>" % TXT)
open(os.path.join(tmp, "brokenimg.html"), "w", encoding="utf-8").write("<html><head><title>P</title></head><body>%s<img src='missing.jpg'></body></html>" % TXT)
open(os.path.join(tmp, "notitle.html"), "w", encoding="utf-8").write("<html><body>%s</body></html>" % TXT)
open(os.path.join(tmp, "empty.html"), "w", encoding="utf-8").write("<html><head><title>x</title></head><body></body></html>")
open(os.path.join(tmp, "doc.pdf"), "wb").write(b"%PDF-1.4\n1 0 obj << /Type /Page >> endobj\n%%EOF")
open(os.path.join(tmp, "fake.pdf"), "wb").write(b"hello, I am not a pdf")
open(os.path.join(tmp, "zero.txt"), "wb").write(b"")

H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=tmp)
H.log_message = lambda *a: None
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
B = "http://127.0.0.1:%d/" % srv.server_address[1]

check("good page: 200, title, text, image loads", D.check_url(B + "good.html")["ok"])
r = D.check_url(B + "brokenimg.html")
check("page with a broken image fails, says which", not r["ok"] and "missing.jpg" in r["why"])
check("page without a title fails", not D.check_url(B + "notitle.html")["ok"])
check("empty page fails", not D.check_url(B + "empty.html")["ok"])
check("404 fails", not D.check_url(B + "nope.html")["ok"])
check("client name present -> no warning", not D.check_url(B + "good.html", name="Atelier Lumen")["warn"])
check("client name absent -> warning only (still ok)", D.check_url(B + "good.html", name="Maison Orvel")["warn"] and D.check_url(B + "good.html", name="Maison Orvel")["ok"])
check("local PDF opens", D.check_path(os.path.join(tmp, "doc.pdf"))["ok"])
check("fake PDF fails", not D.check_path(os.path.join(tmp, "fake.pdf"))["ok"])
check("empty file fails", not D.check_path(os.path.join(tmp, "zero.txt"))["ok"])
check("missing file fails", not D.check_path(os.path.join(tmp, "nothere.pdf"))["ok"])
check("local HTML with its image next to it ok", D.check_path(os.path.join(tmp, "good.html"))["ok"])
check("local HTML with a missing image fails", not D.check_path(os.path.join(tmp, "brokenimg.html"))["ok"])
check("folder -> its index.html (none -> fails)", not D.check_path(tmp)["ok"])
R = D.check(["verified: I opened %sgood.html and the PDF %s, all fine." % (B, os.path.join(tmp, "doc.pdf"))])
check("check(): finds the link and the path in his words, both pass", R["ok"] and R["artifacts"] == 2)
R = D.check(["verified: the page %sbrokenimg.html looks great" % B])
check("check(): his 'looks great' does not close a page with a broken image", not R["ok"] and "FAILED" in R["summary"])
R = D.check(["verified: I called the plumber, he comes Friday 9am"])
check("check(): nothing to open -> statement only, recorded as such", R["ok"] and R["artifacts"] == 0 and "statement only" in R["summary"])

# the close itself: kino_missions.update refuses "done" on a broken deliverable
import kino_missions as KM
mid = "mtestdeliv"
store = {"missions": [{"id": mid, "uid": "kctest991", "cid": "c_test", "paid": True, "status": "working", "t": 0, "log": [],
                       "what": "test", "name": "kctest991"}]}
KM._load = lambda: store
KM.get = lambda m: next((x for x in store["missions"] if x["id"] == m), None)
KM._mut = lambda fn: fn(store)
try:
    KM._save = lambda d: None
except Exception:
    pass
try:
    out = KM.update(mid, status="done", verified="opened %sbrokenimg.html, all good" % B)
    st = store["missions"][0]["status"]
    check("kino_missions: a paid job does NOT close on a broken deliverable (status %s)" % st, st != "done")
    out = KM.update(mid, status="done", verified="opened %sgood.html, all good" % B)
    st = store["missions"][0]["status"]
    check("kino_missions: it closes once the deliverable opens (status %s)" % st, st == "done")
    check("kino_missions: the check result is kept in the job log",
          any("deliverable check" in str(x.get("text")) for x in store["missions"][0]["log"]))
except Exception as e:
    check("kino_missions update ran (%s)" % str(e)[:150], False)
srv.shutdown()
print("\n%d/%d passed" % (OK[0], OK[0] + OK[1]))
sys.exit(1 if OK[1] else 0)

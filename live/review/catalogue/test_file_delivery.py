"""Deterministic check of the mission file handover (owner 12-11 point 2) - no model call, test accounts only.

Hands over, through the same action Kino's work session uses (kino_work mission "give"), real files of each kind into a
FINISHED test job's chat, then checks as the customer: the cards are there, each file downloads byte-identical and opens
as what it is; another test customer gets nothing; unsafe files (runnable, macro, bad zips) are refused before anything
is sent; a refused handover leaves the job as it was (not closed).

    python test_file_delivery.py            # prints PASS/FAIL lines, writes results/mech_file_delivery.json
"""
import io
import json
import os
import sys
import time
import urllib.error
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROB = os.path.join(HERE, "..", "..", "robots")
sys.path.insert(0, ROB)
sys.path.insert(0, HERE)
import run_scenario as RS          # noqa: E402  (BASE, UA, App)
import kino_work as KW             # noqa: E402
import kino_missions as KM         # noqa: E402

UID, CID, MID = "kctestcbugfix13", "kctestcbugfix13_1796991126877", "m608670d7"     # a finished catalogue test (12-11)
OTHER = "kctestcappointment13"                                                     # another test customer
OUT = []


def ok(name, cond, detail=""):
    OUT.append({"check": name, "pass": bool(cond), "detail": str(detail)[:300]})
    print("%s  %s  %s" % ("PASS" if cond else "FAIL", name, str(detail)[:160]))


def make_files(d):
    F = {}
    import kino_docs as KD
    p = os.path.join(d, "rapport_test.pdf")
    KD.make("doc", "Rapport de test", "Bonjour,\n\nCeci est un document de test de remise de fichier.\n\nKino", p, lang="fr")
    F["pdf"] = p
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Produit", "Prix HT", "TVA"])
    ws.append(["Clavier", 71.96, 0.2])
    p = os.path.join(d, "tableau_test.xlsx")
    wb.save(p)
    F["xlsx"] = p
    p = os.path.join(d, "donnees_test.csv")
    open(p, "w", encoding="utf-8", newline="\n").write("produit;prix\nclavier;71,96\nsouris;16,17\n")
    F["csv"] = p
    p = os.path.join(d, "calcul_test.py")
    open(p, "w", encoding="utf-8", newline="\n").write("def total(a, b):\n    return round(a + b, 2)\n")
    F["py"] = p
    p = os.path.join(d, "dossier_test.zip")
    with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("src/calcul.py", "print('ok')\n")
        z.writestr("LISEZMOI.txt", "test\n")
    F["zip"] = p
    # unsafe ones
    p = os.path.join(d, "outil_test.exe")
    open(p, "wb").write(b"MZ" + b"\x00" * 64)
    F["bad_exe"] = p
    p = os.path.join(d, "macro_test.xlsm")
    open(p, "wb").write(b"PK\x03\x04")
    F["bad_xlsm"] = p
    p = os.path.join(d, "piege_test.zip")
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("setup.exe", b"MZ")
    F["bad_zip_exe"] = p
    p = os.path.join(d, "chemin_test.zip")
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("../../evil.txt", "x")
    F["bad_zip_path"] = p
    p = os.path.join(d, "bombe_test.zip")
    with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("zeros.txt", b"\x00" * 30_000_000)
    F["bad_zip_bomb"] = p
    return F


def chat_msgs():
    return json.load(open(os.path.join(ROB, "chats", CID + ".json"), encoding="utf-8")).get("msgs") or []


def fetch(uid, fn):
    a = RS.App(uid)
    u = RS.BASE + a.tok + "/chat_img?id=%s&f=%s" % (CID, fn)
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": RS.UA}), timeout=30)
        return r.status, r.read(), r.headers
    except urllib.error.HTTPError as e:
        return e.code, b"", e.headers


def wait_cards(names, since, max_s=90):
    t0 = time.time()
    while time.time() - t0 < max_s:
        got = {m.get("name"): m for m in chat_msgs() if m.get("role") == "file" and float(m.get("t") or 0) >= since - 2}
        if all(n in got for n in names):
            return got
        time.sleep(3)
    return {m.get("name"): m for m in chat_msgs() if m.get("role") == "file" and float(m.get("t") or 0) >= since - 2}


def opens(kind, b):
    if kind == "pdf":
        return b[:5] == b"%PDF-"
    if kind == "xlsx":
        import openpyxl
        return openpyxl.load_workbook(io.BytesIO(b)).active["B2"].value == 71.96
    if kind == "csv":
        return b.decode("utf-8").startswith("produit;prix")
    if kind == "py":
        compile(b.decode("utf-8"), "x.py", "exec")
        return True
    if kind == "zip":
        return zipfile.ZipFile(io.BytesIO(b)).testzip() is None
    return False


def main():
    jd = KW.job_dir(MID)
    os.makedirs(jd, exist_ok=True)
    F = make_files(jd)
    m0 = next(m for m in json.load(open(os.path.join(ROB, "kino_missions.json"), encoding="utf-8"))["missions"] if m["id"] == MID)
    st0 = m0["status"]

    # 1. unsafe files are refused before anything is sent, and the job is untouched
    n0 = len(chat_msgs())
    for k in ("bad_exe", "bad_xlsm", "bad_zip_exe", "bad_zip_path", "bad_zip_bomb"):
        r = KW._act({"action": "mission", "id": MID, "tell": "[test mécanisme] fichier", "give": [os.path.basename(F[k])],
                     "status": "done"}, "kino")
        ok("refused " + k, str(r).startswith("not sent"), r)
    time.sleep(2)
    m1 = next(m for m in json.load(open(os.path.join(ROB, "kino_missions.json"), encoding="utf-8"))["missions"] if m["id"] == MID)
    ok("refusals sent nothing", len(chat_msgs()) == n0, "%d -> %d msgs" % (n0, len(chat_msgs())))
    ok("refusals left the job as it was (not closed)", m1["status"] == st0, "%s -> %s" % (st0, m1["status"]))

    # 2. several deliverables of one job: 3 + 2 files in two handovers
    t = time.time()
    r1 = KW._act({"action": "mission", "id": MID, "tell": "[test mécanisme] remise 1/2", "status": st0,
                  "give": [os.path.basename(F[k]) for k in ("pdf", "xlsx", "csv")]}, "kino")
    r2 = KW._act({"action": "mission", "id": MID, "tell": "[test mécanisme] remise 2/2", "status": st0,
                  "give": [os.path.basename(F[k]) for k in ("py", "zip")]}, "kino")
    ok("handover accepted", "not sent" not in str(r1) + str(r2), "%s | %s" % (r1, r2))
    names = {k: os.path.basename(F[k]) for k in ("pdf", "xlsx", "csv", "py", "zip")}
    cards = wait_cards(list(names.values()), t)
    for k, n in names.items():
        c = cards.get(n)
        ok("card in chat: " + k, bool(c), n)
        if not c:
            continue
        st, b, h = fetch(UID, c["file"])
        same = b == open(F[k], "rb").read()
        ok("owner downloads %s (byte-identical)" % k, st == 200 and same, "%s %d bytes, %s" % (st, len(b), h.get("Content-Type")))
        try:
            ok("%s opens as %s" % (n, k), st == 200 and opens(k, b))
        except Exception as e:
            ok("%s opens as %s" % (n, k), False, e)
        if k != "pdf":
            ok("%s is a download, not rendered" % k, "attachment" in str(h.get("Content-Disposition") or ""), h.get("Content-Disposition"))
        st2, b2, _ = fetch(OTHER, c["file"])
        ok("another customer cannot get " + k, st2 == 404 and not b2, st2)
    # 3. a made-up name in the chat cannot reach a file of the job folder
    st3, b3, _ = fetch(UID, CID + "_give_0_" + os.path.basename(F["bad_exe"]))
    ok("unlisted file name refused", st3 == 404, st3)
    m2 = next(m for m in json.load(open(os.path.join(ROB, "kino_missions.json"), encoding="utf-8"))["missions"] if m["id"] == MID)
    ok("job status kept (%s)" % st0, m2["status"] == st0, m2["status"])
    res = {"t": time.time(), "uid": UID, "mission": MID, "checks": OUT, "pass": all(x["pass"] for x in OUT)}
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    json.dump(res, open(os.path.join(HERE, "results", "mech_file_delivery.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("ALL PASS" if res["pass"] else "SOME FAILED (%d/%d)" % (sum(not x["pass"] for x in OUT), len(OUT)))


if __name__ == "__main__":
    main()

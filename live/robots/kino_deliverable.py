"""kino_deliverable.py - 2026-12-07 (owner: "Strengthen quality verification with actual deliverable checks, not just a
verification statement").

A paid job used to close "done" on Kino's own sentence ("verified: I opened the page, it is fine"). Now the machine opens
what he delivered before the job may close:

  a web page (http/https link)   answers 200 within 15 s, is HTML with a <title>, has visible text, and every image it
                                 shows loads (up to 12 checked); the client's name, when known, is looked for in the page
                                 (a warning only - names are written many ways)
  a local file (a path he gives) exists, is not empty, and really opens as what it claims: a PDF starts with %PDF and has
                                 pages, an image decodes, an HTML file has a <title> and its local images exist, a text/doc
                                 file has content
Links and paths are found structurally (URL / path tokens) in his verification and his last reports - no meaning is read
from words. Nothing found -> the result says "statement only" and the job log keeps that (honest: an email sent or a call
made has no file to open); something found and broken -> the close is refused with the exact failure.
"""
import html.parser, io, os, re, time, urllib.parse, urllib.request

URL = re.compile(r"https?://[^\s<>\"'()\[\]{}|]+")
PATH = re.compile(r"(?:[A-Za-z]:\\|\\\\)[^\s<>\"'|*?]+|(?<![\w/])sites\\[^\s<>\"'|*?]+")
WORLD = r"C:\KinoWorld"
MAX_BYTES = 3000000
UA = "Mozilla/5.0 (KinoDeliverableCheck)"


class _Page(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.title, self.imgs, self.text, self._in = "", [], 0, None

    def handle_starttag(self, tag, a):
        a = dict(a)
        if tag == "title":
            self._in = "title"
        elif tag in ("script", "style"):
            self._in = "skip"
        if tag == "img" and a.get("src"):
            self.imgs.append(a["src"])

    def handle_endtag(self, tag):
        if tag in ("title", "script", "style"):
            self._in = None

    def handle_data(self, d):
        if self._in == "title":
            self.title += d
        elif self._in != "skip":
            self.text += len(d.strip())


def _get(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.headers.get("Content-Type", ""), r.read(MAX_BYTES)


def _img_ok(data):
    try:
        from PIL import Image
        Image.open(io.BytesIO(data)).verify()
        return True
    except ImportError:
        return data[:4] in (b"\x89PNG", b"GIF8") or data[:2] == b"\xff\xd8" or data[:4] == b"RIFF" or data.lstrip()[:4] == b"<svg"
    except Exception:
        return data.lstrip()[:4] == b"<svg" or data.lstrip()[:5] == b"<?xml"


def check_url(url, name=None):
    r = {"what": url, "kind": "page", "ok": False, "warn": []}
    try:
        st, ct, body = _get(url)
    except Exception as e:
        r["why"] = "does not open: %s" % str(e)[:120]
        return r
    if st != 200:
        r["why"] = "answers %s" % st
        return r
    if "html" not in ct.lower():
        r["kind"] = "file"
        if "pdf" in ct.lower():
            r["ok"] = body[:4] == b"%PDF"
        elif ct.lower().startswith("image/"):
            r["ok"] = _img_ok(body)
        else:
            r["ok"] = len(body) > 0
        r["why"] = "" if r["ok"] else "%s does not open as %s" % (url, ct)
        return r
    p = _Page()
    try:
        p.feed(body.decode("utf-8", "replace"))
    except Exception:
        pass
    bad = []
    for src in p.imgs[:12]:
        u = urllib.parse.urljoin(url, src)
        if u.startswith("data:"):
            continue
        try:
            s2, c2, b2 = _get(u, 10)
            if s2 != 200 or not _img_ok(b2):
                bad.append(src)
        except Exception:
            bad.append(src)
    if not p.title.strip():
        r["why"] = "the page has no title"
    elif p.text < 80:
        r["why"] = "the page is almost empty (%d characters of text)" % p.text
    elif bad:
        r["why"] = "%d image(s) do not load: %s" % (len(bad), ", ".join(bad[:3]))
    else:
        r["ok"] = True
    if name and str(name).strip() and str(name).strip().lower() not in body.decode("utf-8", "replace").lower():
        r["warn"].append("the client's name does not appear on the page")
    r["title"] = p.title.strip()[:80]
    return r


def check_path(path):
    p = path.rstrip(".,;:)")
    if p.startswith("sites\\"):
        p = os.path.join(WORLD, p)
    r = {"what": p, "kind": "file", "ok": False, "warn": []}
    if os.path.isdir(p):
        idx = os.path.join(p, "index.html")
        if not os.path.exists(idx):
            r["why"] = "folder without index.html"
            return r
        p = idx
    if not os.path.exists(p):
        r["why"] = "file not found"
        return r
    n = os.path.getsize(p)
    if n == 0:
        r["why"] = "empty file"
        return r
    ext = os.path.splitext(p)[1].lower()
    data = open(p, "rb").read(MAX_BYTES)
    if ext == ".pdf":
        ok = data[:4] == b"%PDF" and b"/Page" in data
        r.update(ok=ok, why="" if ok else "not a readable PDF")
    elif ext in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"):
        ok = _img_ok(data)
        r.update(ok=ok, why="" if ok else "image does not decode")
    elif ext in (".html", ".htm"):
        pg = _Page()
        pg.feed(data.decode("utf-8", "replace"))
        missing = [s for s in pg.imgs[:30] if not s.startswith(("http", "data:", "//"))
                   and not os.path.exists(os.path.join(os.path.dirname(p), urllib.parse.unquote(s.split("?")[0]).replace("/", os.sep)))]
        if not pg.title.strip():
            r["why"] = "the page has no title"
        elif missing:
            r["why"] = "%d image(s) missing next to the page: %s" % (len(missing), ", ".join(missing[:3]))
        else:
            r["ok"] = True
    else:
        r["ok"] = bool(data.strip())
        r["why"] = "" if r["ok"] else "no content"
    return r


def find(texts):
    urls, paths = [], []
    for t in texts:
        t = str(t or "")
        for u in URL.findall(t):
            u = u.rstrip(".,;:!?)")
            if u not in urls:
                urls.append(u)
        for p in PATH.findall(t):
            p = p.rstrip(".,;:!?)")
            if p not in paths:
                paths.append(p)
    return urls[:8], paths[:8]


def check(texts, name=None):
    """-> {"ok": bool, "artifacts": n, "results": [...], "summary": "..."}; ok when nothing found (statement only)"""
    urls, paths = find(texts if isinstance(texts, (list, tuple)) else [texts])
    R = [check_url(u, name) for u in urls] + [check_path(p) for p in paths]
    failed = [x for x in R if not x["ok"]]
    if not R:
        summ = "statement only - no link or file to open"
    elif failed:
        summ = "FAILED: " + "; ".join("%s (%s)" % (x["what"][-90:], x.get("why")) for x in failed[:4])
    else:
        summ = "opened %d: " % len(R) + "; ".join("%s ok%s" % (x["what"][-70:], (" - " + ", ".join(x["warn"])) if x["warn"] else "")
                                               for x in R[:4])
    return {"ok": not failed, "artifacts": len(R), "results": R, "summary": summ[:700], "t": int(time.time())}


# ------------------------------------------------------------------------------------------------ rows check (12-11)
# 2026-12-11 (owner + ChatGPT, commercial execution point 5: "numeric jobs should rely on deterministic computation, structured
# validation and independent reconciliation"). A job built from tables the person sent (stock counts, price lists, exports)
# can silently drop rows: a script loops over ONE file and the rows only present in another never reach the result. The machine
# reads every table the person sent for the job, finds the column that joins it to his delivered tables (the one whose codes
# appear most in them - structure only, never meaning), and lists the rows of that table that appear in NONE of his files.
# A row he leaves out on purpose is fine once it is written in a delivered file with the reason (then its code is there).
TAB_EXT = (".csv", ".txt", ".tsv")
_CODE = re.compile(r"^([A-Za-z]{0,6})[-_ ./]?0*(\d{1,9})$")


def _code(s):
    """'EM012', 'em-0012', 'EM 12' -> 'EM12'; a plain word or a price -> None (codes only, no meaning)"""
    s = str(s or "").strip().strip('"')
    if not s or len(s) > 24 or "," in s:
        return None
    m = _CODE.match(s)
    if m and (m.group(1) or len(s) >= 3):
        return m.group(1).upper() + str(int(m.group(2)))
    return None


def _table(path):
    """-> list of rows (lists of cells) when the file is a table, else None"""
    try:
        if os.path.splitext(path)[1].lower() not in TAB_EXT or os.path.getsize(path) > MAX_BYTES:
            return None
        b = open(path, "rb").read()
        try:
            t = b.decode("utf-8-sig")
        except UnicodeDecodeError:
            t = b.decode("cp1252", "replace")
        lines = [l for l in t.splitlines() if l.strip()]
        if len(lines) < 4:
            return None
        import csv
        best = None
        for sep in (";", "\t", ","):
            rows = list(csv.reader(lines, delimiter=sep))
            w = [len(r) for r in rows]
            common = max(set(w), key=w.count)
            if common >= 2 and w.count(common) >= 0.8 * len(rows) and (best is None or common > best[0]):
                best = (common, rows)
        return best[1] if best else None
    except Exception:
        return None


def rows_check(inputs, outputs):
    """inputs: files the person sent; outputs: his delivered files. -> {"ok", "tables": [{file, key_col, rows, missing}],
    "summary"}. ok False when a sent table that joins his result has rows found in none of his files."""
    have = set()
    for p in outputs:
        T = _table(p)
        if T is None:
            try:
                T = [[w] for w in re.split(r"[\s;,|]+", open(p, encoding="utf-8", errors="replace").read(MAX_BYTES))]
            except Exception:
                continue
        for r in T:
            for c in r:
                k = _code(c)
                if k:
                    have.add(k)
    out = {"ok": True, "tables": [], "summary": ""}
    if not have:
        out["summary"] = "no codes in the delivered files"
        return out
    for p in inputs:
        T = _table(p)
        if not T:
            continue
        best, orig = None, {}
        for j in range(max(len(r) for r in T)):
            ks = []
            for r in T[1:]:
                k = _code(r[j]) if j < len(r) else None
                if k:
                    ks.append(k)
                    orig.setdefault((j, k), r[j].strip())
            if len(ks) < 3 or len(set(ks)) < 0.9 * len(ks):
                continue                       # a key column has (almost) one code per row
            hit = sum(k in have for k in set(ks)) / float(len(set(ks)))
            if best is None or hit > best[0]:
                best = (hit, j, sorted(set(ks)))
        if not best or best[0] < 0.3:
            continue                           # this table does not feed his result
        miss = [orig.get((best[1], k), k) for k in best[2] if k not in have]
        out["tables"].append({"file": os.path.basename(p), "key_col": (T[0][best[1]] if best[1] < len(T[0]) else best[1]),
                              "rows": len(best[2]), "missing": miss})
        if miss:
            out["ok"] = False
    bad = [t for t in out["tables"] if t["missing"]]
    if not out["tables"]:
        out["summary"] = "no sent table joins the delivered files"
    elif bad:
        out["summary"] = "; ".join("%s: %d of %d rows (column %s) are in none of your delivered files: %s" % (
            t["file"], len(t["missing"]), t["rows"], t["key_col"], ", ".join(t["missing"][:20])) for t in bad)
    else:
        out["summary"] = "every row of %d sent table(s) is in your delivered files" % len(out["tables"])
    return out


def job_rows_check(m, now=None):
    """the rows check for a job: sent = files of the person's chat folder from 3 days before the job on; delivered = tables
    in C:\KinoWorld\jobs\<id>\ (scripts and pages are not deliverables). None when there is nothing to compare."""
    try:
        uid, mid = str(m.get("uid") or ""), str(m.get("id") or "")
        src = os.path.join(WORLD, "inbox", "chat", uid)
        dst = os.path.join(WORLD, "jobs", mid)
        if not (uid and mid and os.path.isdir(src) and os.path.isdir(dst)):
            return None
        t0 = float(m.get("t") or 0) - 3 * 86400
        ins = [os.path.join(src, f) for f in sorted(os.listdir(src)) if os.path.getmtime(os.path.join(src, f)) >= t0]
        outs = [os.path.join(dst, f) for f in sorted(os.listdir(dst)) if os.path.splitext(f)[1].lower() in TAB_EXT]
        if not ins or not outs:
            return None
        r = rows_check(ins, outs)
        return r if r["tables"] else None
    except Exception:
        return None

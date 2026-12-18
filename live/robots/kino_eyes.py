"""kino_eyes.py (2026-12-08, owner: "he doesn't know how the work he has done looks like? He has no eyes?").

At his desk Kino could crop, retouch, draw and publish - and never look at the result: he told a member "I could not check
it by eye, look yourself". In the chat he sees what people send; here are the same eyes for his own work.

  look(paths=[...], url="", question="", W=None) -> what is really visible, in plain words (or "could not look: why")

- paths: image files in his world (up to 4 in one look - side by side, as a person compares two versions)
- url:   a page, captured the way a person opens it on a phone, top to bottom (cut in screens)
- question: what he wants to know; with none, he simply looks

Field-agnostic: a photo, a logo, a label, a page, a flyer, a chart, a scanned letter. One model call per look (the same
reader the chat uses for images). Nothing is published, sent or changed by looking.
"""
import base64, io, os, subprocess, tempfile, time

import json
HERE = os.path.dirname(os.path.abspath(__file__))
SHOT = os.path.join(os.path.dirname(HERE), "review", "url_shot.mjs")
LOG = os.path.join(HERE, "kino_eyes.log")
MAX_IMAGES = 4
SIDE = 1400                      # longest side sent (enough to judge a face, a crop, a text; small enough to stay cheap)
SCREEN = 844                     # one phone screen, in page pixels at width 390
CAPTURE = None                   # tests may set (url, folder) -> path of a png

SYSTEM = """You are Kino's eyes on his own work. He made or changed what is shown (a photo, a drawing, a label, a page, a
document) and cannot see it himself: he will act on what you say, and the person he works for will see the real thing.
Say what is REALLY visible, the way a careful person looking at it would - never what was intended, never a guess.
First answer his question, plainly. Then name anything the person it is for would notice at once, if there is any:
a face or a person who can be recognised (also in a mirror, a screen, a background), private things lying around, the
subject cut off or too small, blur, too dark or burnt by a flash, colours that look wrong, text that cannot be read or is
misspelt, an empty or broken image, things overlapping or out of place on a page, two pictures that are the same.
If two or more images are shown, say which is which (first, second...) and what differs.
What you cannot tell from the image, say you cannot tell. Short, plain text, in English.
Then end with ONE last line, exactly in this form (it is read by a program):
FOUND {"answered": true|false, "defects": ["each thing that is wrong, a few words each"]}
"answered": could you really answer his question from what is visible. "defects": an empty list when nothing is wrong."""
LAST = __import__("threading").local()       # .found = {"answered", "defects"} of this thread's last look, None when not said


def _found(r):
    """-> (the text without its last machine line, {"answered": bool, "defects": [..]} or None when the eyes did not say)"""
    i = r.rfind("FOUND {")
    if i < 0:
        return r, None
    try:
        j = json.loads(r[i + 6:].strip().split("\n")[0])
        d = [" ".join(str(x).split())[:140] for x in (j.get("defects") or []) if str(x).strip()][:8]
        return r[:i].rstrip(), {"answered": bool(j.get("answered", True)), "defects": d}
    except Exception:
        return r[:i].rstrip(), None


def _log(s):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%m-%d %H:%M:%S"), s))
    except Exception:
        pass


def _b64(im):
    from PIL import Image
    im = im.convert("RGB")
    if max(im.size) > SIDE:
        im.thumbnail((SIDE, SIDE), Image.LANCZOS)
    b = io.BytesIO()
    im.save(b, "JPEG", quality=85)
    return ("image/jpeg", base64.b64encode(b.getvalue()).decode("ascii"))


def from_files(paths):
    """-> ([(media type, base64)], [what could not be opened])"""
    from PIL import Image
    out, bad = [], []
    for p in list(paths or [])[:MAX_IMAGES]:
        if str(p).lower().endswith(".pdf"):    # 2026-12-17 (owner review pt 2: a PDF went to a customer unseen - his eyes could
            try:                               # not open one): its pages, in order, as the reader will see them
                import pypdfium2 as _PD
                _d = _PD.PdfDocument(p)
                _k = min(len(_d), MAX_IMAGES - len(out))
                for _i in range(_k):
                    out.append(_b64(_d[_i].render(scale=1.6).to_pil()))
                if _k < len(_d):
                    bad.append("%s: pages %d-%d not in this look (%d pages in all)" % (
                        os.path.basename(str(p)), _k + 1, len(_d), len(_d)))
            except Exception as e:
                bad.append("%s (%s)" % (os.path.basename(str(p)), str(e)[:60]))
            continue
        try:
            out.append(_b64(Image.open(p)))
        except Exception as e:
            bad.append("%s (%s)" % (os.path.basename(str(p)), str(e)[:60]))
    return out, bad


def _capture(url, folder, width=390):
    if CAPTURE:
        return CAPTURE(url, folder)
    err = ""
    for _try in range(2):                      # a busy server sometimes fails to start the capture browser
        try:
            subprocess.run(["node", SHOT, folder, url + ("&" if "?" in url else "?") + "s=%d" % int(time.time()), str(width), "page"],
                           capture_output=True, timeout=150)
            p = os.path.join(folder, "page.png")
            if os.path.exists(p):
                return p
        except Exception as e:
            err = str(e)[:100]
    raise RuntimeError(err or "no capture")


def from_page(url, local=False):
    """the page as a phone shows it, cut in screens from the top (the first ones in full, the rest of a long page shrunk
    into the last image so nothing below is left unseen)"""
    from PIL import Image
    url = str(url or "").strip()
    if not (url.lower().startswith("https://") or (local and url.startswith("file:///"))):
        raise ValueError("an https address")
    im = Image.open(_capture(url, tempfile.mkdtemp(prefix="keyes_"))).convert("RGB")
    w, h = im.size
    k = w / 390.0                                # the capture may be at a higher pixel density
    step = int(SCREEN * 2 * k)                   # two screens to an image: readable, and a whole page in few images
    cuts = [im.crop((0, y, w, min(h, y + step))) for y in range(0, h, step)]
    if len(cuts) > MAX_IMAGES:
        rest = im.crop((0, step * (MAX_IMAGES - 1), w, h))
        cuts = cuts[:MAX_IMAGES - 1] + [rest]
    return [_b64(c) for c in cuts], h / k


def from_computer(url):
    """the same page on a computer screen: its first two screens (where a layout made for a phone shows its faults)"""
    from PIL import Image
    im = Image.open(_capture(url, tempfile.mkdtemp(prefix="keyes_"), 1280)).convert("RGB")
    return _b64(im.crop((0, 0, im.size[0], min(im.size[1], int(im.size[0] * 1.25)))))


def look(paths=None, url="", question="", W=None, page="", computer=False):
    """page: a .html file of his world, looked at as a phone shows it (a draft, before anyone else can see it)
    computer: for a page, the LAST image is the same page on a computer screen"""
    LAST.found = None
    try:
        note, imgs = "", []
        if page:
            url = os.path.basename(page) + " (a draft on his disk, not online)"
            imgs, tall = from_page("file:///" + os.path.abspath(page).replace("\\", "/"), local=True)
            note = ("This is his draft page %s as a phone shows it, from the top, in %d image(s) in order (about %d phone screens "
                    "tall)." % (os.path.basename(page), len(imgs), max(1, round(tall / SCREEN))))
        elif url:
            imgs, tall = from_page(url)
            if computer:
                imgs = imgs[:MAX_IMAGES - 1] + [from_computer(url)]
            note = ("This is the page %s as a phone shows it, from the top, in %d image(s) in order (the page is about %d "
                    "phone screens tall%s)." % (url, len(imgs), max(1, round(tall / SCREEN)),
                                               "; the last image holds the rest of the page, shrunk" if tall > SCREEN * 2 * MAX_IMAGES and not computer else ""))
            if computer:
                note += " The LAST image is not the phone: it is the top of the same page on a computer screen."
        else:
            imgs, bad = from_files(paths)
            if bad and not imgs:
                return "could not look: " + "; ".join(bad)
            note = "%d image(s), in the order he gave them%s." % (len(imgs), (" (not opened: %s)" % "; ".join(bad)) if bad else "")
        if not imgs:
            return "could not look: nothing to look at (give \"path\" / \"paths\" in your world, or \"url\")"
        W = W or __import__("robot_warm")
        content = [{"type": "image", "source": {"type": "base64", "media_type": mt, "data": b}} for mt, b in imgs] + \
                  [{"type": "text", "text": note + "\nHIS QUESTION: " + (str(question or "").strip()[:600] or "what does it look like?")}]
        r = W.ask_text(SYSTEM, content, model="sonnet", timeout=120, log=LOG, warm=False)
        r, LAST.found = _found(str(r or "").strip())
        if r and LAST.found is not None:
            F_ = LAST.found
            r += "\n\nWHAT THIS LOOK ESTABLISHES: %s; %s." % (
                "your question was answered from what is visible" if F_["answered"] else
                "YOUR QUESTION COULD NOT BE ANSWERED from what is visible - seeing the thing is not yet understanding it",
                ("%d thing(s) wrong: %s" % (len(F_["defects"]), "; ".join(F_["defects"]))) if F_["defects"] else "nothing wrong was found")
        _log("LOOK %s | %d image(s) | %s" % (url or ", ".join(os.path.basename(str(p)) for p in (paths or [])[:MAX_IMAGES]), len(imgs),
                                           "seen" if r else "no answer"))
        return r[:2500] if r else "could not look right now (no answer) - do not say you saw it; try again in a moment"
    except Exception as e:
        _log("LOOK failed: %s" % str(e)[:160])
        return "could not look: %s" % str(e)[:160]


# ------------------------------------------------------------------ 2026-12-18 (owner: "Kino needs to go some extra miles and
# bring in the chat relevant images of a web page or doc he is looking at - not ask the user to do so"; 12-18 01:12 UTC he
# told the owner "I can't see the pictures in it myself, so open it" about a supplier's PDF brochure). snap() saves what a
# page or a PDF shows as image files in a folder of his (a job's folder): he looks at them (look paths) and hands the ones
# that show it to the person (the job's "give"). Nothing is sent by snapping.
SNAP_PAGES = 4                   # PDF pages rendered in one snap (the first ones, or the ones he names)
SNAP_PDF_MAX = 30 * 1024 * 1024  # a bigger PDF is not downloaded
SNAP_UA = "Mozilla/5.0 (compatible; KinoDesk/1.0; +https://kinoverseai.com)"


def _get(url, limit):
    import urllib.request
    rq = urllib.request.Request(url, headers={"User-Agent": SNAP_UA, "Accept": "*/*"})
    with urllib.request.urlopen(rq, timeout=60) as r:
        ct = str(r.headers.get("Content-Type") or "").lower()
        data = r.read(limit + 1)
    if len(data) > limit:
        raise ValueError("the file is too big (over %d MB)" % (limit // 1048576))
    return ct, data


def _is_pdf_url(url):
    return url.lower().split("?")[0].split("#")[0].endswith(".pdf")


def snap(url, folder, name="snap", pages=None, width=390):
    """-> {"ok", "paths": [saved image files], "what": a short line} or {"ok": False, "err"}.
    url: an https page (captured as a phone shows it - width 1280 for a computer screen) or a PDF (its pages)"""
    import re as _re
    from PIL import Image
    url = str(url or "").strip()
    if not url.lower().startswith("https://"):
        return {"ok": False, "err": "an https address"}
    name = _re.sub(r"[^a-z0-9_-]+", "-", str(name or "snap").lower()).strip("-")[:40] or "snap"
    os.makedirs(folder, exist_ok=True)
    out = []
    try:
        pdf = None
        if _is_pdf_url(url):
            ct, pdf = _get(url, SNAP_PDF_MAX)
        if pdf is not None and not pdf[:5] == b"%PDF-":
            return {"ok": False, "err": "that address did not give a PDF (%s)" % (ct or "unknown type")}
        if pdf is not None:
            import pypdfium2 as pdfium
            doc = pdfium.PdfDocument(pdf)
            n = len(doc)
            want = [int(p) for p in (pages or []) if str(p).strip().isdigit() and 1 <= int(p) <= n][:SNAP_PAGES] or \
                list(range(1, min(n, SNAP_PAGES) + 1))
            for p in want:
                pg = doc[p - 1]
                w, h = pg.get_size()
                im = pg.render(scale=min(2.5, SIDE / float(max(w, h) or 1))).to_pil().convert("RGB")
                fp = os.path.join(folder, "%s-p%d.jpg" % (name, p))
                im.save(fp, "JPEG", quality=85)
                out.append(fp)
            what = "PDF of %d page(s): page(s) %s saved" % (n, ", ".join(str(p) for p in want))
        else:
            width = 1280 if int(width or 390) >= 700 else 390
            im = Image.open(_capture(url, tempfile.mkdtemp(prefix="ksnap_"), width)).convert("RGB")
            w, h = im.size
            step = int(w * (1.25 if width >= 700 else 2.16))          # about one computer screen / two phone screens
            for i, y in enumerate(range(0, h, step)):
                if i >= MAX_IMAGES:
                    break
                c = im.crop((0, y, w, min(h, y + step)))
                if max(c.size) > SIDE * 2:
                    c.thumbnail((SIDE * 2, SIDE * 2))
                fp = os.path.join(folder, "%s-%d.jpg" % (name, i + 1))
                c.save(fp, "JPEG", quality=85)
                out.append(fp)
            what = "the page as a %s shows it, from the top, %d image(s)%s" % (
                "computer" if width >= 700 else "phone", len(out), " (the page goes on below)" if h > step * MAX_IMAGES else "")
    except Exception as e:
        _log("SNAP failed %s: %s" % (url[:120], str(e)[:160]))
        return {"ok": False, "err": str(e)[:160]}
    _log("SNAP %s | %d image(s)" % (url[:120], len(out)))
    return {"ok": bool(out), "paths": out, "what": what} if out else {"ok": False, "err": "nothing to save"}

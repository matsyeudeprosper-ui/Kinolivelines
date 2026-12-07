"""kino_draw.py (2026-12-06, owner: "make Kino create images through Claude brain - the image the user asked for").

Claude cannot paint pixels, but it can DRAW: it writes the picture as SVG code, this file cleans that code (no script, no
outside link, no embedded page) and Edge headless renders it to a real PNG in the chat's image folder.

make(subject, cid, lang) -> {"kind": "drawn", "file": "<cid>_draw_<ts>.png", "title", "w", "h"} or {"err": "..."}
An honest limit: it is an illustration (flat / vector style), never a photo of a real person or place.
"""
import os, re, subprocess, tempfile, time, threading

HERE = os.path.dirname(os.path.abspath(__file__))
CHAT_IMG = os.path.join(HERE, "chats", "img")
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
SIZE = 1024
_DAY = {"day": "", "n": 0}
DAY_CAP = 150                                  # a drawing is one long brain call - a cap keeps the plan safe
_LOCK = threading.Lock()

SYSTEM = """You are an illustrator who draws ONLY by writing SVG code.
Draw what is asked as a beautiful, finished illustration: a real composition (foreground, middle, background), depth,
soft gradients, light and shadow, a harmonious palette, clean shapes, care for details. Not clip-art, not a diagram.
Rules:
- Output ONE complete SVG and nothing else: start with <svg and end with </svg>. No markdown fence, no comment outside.
- <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024" width="1024" height="1024">, fill the whole canvas (a background).
- Allowed: shapes, paths, groups, gradients, patterns, filters (blur, drop shadow), clipPath, mask, transforms, <text> only
  when words are asked for. Forbidden: <script>, <foreignObject>, <image>, event attributes, any http link or external font.
- Real people: never a likeness of a real, identifiable person - a stylised, anonymous character instead.
- Keep it under 60 KB of code."""


def _clean(svg):
    """the model's SVG -> safe SVG text, or "" when it is not a usable drawing"""
    s = str(svg or "")
    a, b = s.find("<svg"), s.rfind("</svg>")
    if a < 0 or b < a:
        return ""
    s = s[a:b + 6]
    s = re.sub(r"(?is)<\s*(script|foreignObject|iframe|object|embed|image|use[^>]*href\s*=\s*['\"]?https?)[^>]*>.*?<\s*/\s*\1\s*>", "", s)
    s = re.sub(r"(?is)<\s*(script|foreignObject|iframe|object|embed|image)\b[^>]*/?>", "", s)
    s = re.sub(r"(?is)\son[a-z]+\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)", "", s)
    s = re.sub(r"(?is)(xlink:href|href)\s*=\s*(\"(?!#)[^\"]*\"|'(?!#)[^']*')", "", s)       # only links inside the drawing (#id)
    s = re.sub(r"(?is)url\(\s*['\"]?(?!#)[^)]*\)", "none", s)                             # css url() only to #ids
    s = re.sub(r"(?is)@import[^;]*;", "", s)
    if "<path" not in s and "<rect" not in s and "<circle" not in s and "<ellipse" not in s and "<polygon" not in s:
        return ""
    return s if len(s) < 400000 else ""


def _render(svg, out):
    tmp = tempfile.mkdtemp(prefix="kdraw_")
    html = os.path.join(tmp, "d.html")
    with open(html, "w", encoding="utf-8") as f:
        f.write("<!DOCTYPE html><html><head><meta charset='utf-8'><style>html,body{margin:0;padding:0;background:#fff;"
                "overflow:hidden}svg{display:block;width:%dpx;height:%dpx}</style></head><body>%s</body></html>" % (SIZE, SIZE, svg))
    shot = os.path.join(tmp, "d.png")
    subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--no-first-run", "--hide-scrollbars", "--disable-extensions",
                    "--user-data-dir=" + os.path.join(tmp, "prof"), "--window-size=%d,%d" % (SIZE, SIZE),
                    "--screenshot=" + shot, "file:///" + html.replace("\\", "/")],
                   capture_output=True, timeout=90, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if not os.path.exists(shot) or os.path.getsize(shot) < 2000:
        return False
    try:
        from PIL import Image
        im = Image.open(shot).convert("RGB")
        if im.size != (SIZE, SIZE):
            im = im.crop((0, 0, min(SIZE, im.size[0]), min(SIZE, im.size[1])))
        ex = im.getextrema()                    # a blank page is not a drawing
        if all(hi - lo < 8 for lo, hi in ex):
            return False
        im.save(out, optimize=True)
    except Exception:
        os.replace(shot, out)
    return True


def make(subject, cid, lang="fr", W=None, log=None):
    subject = " ".join(str(subject or "").split())[:600]
    if not subject or not cid:
        return {"err": "nothing to draw"}
    day = time.strftime("%Y-%m-%d")
    with _LOCK:
        if _DAY["day"] != day:
            _DAY.update(day=day, n=0)
        if _DAY["n"] >= DAY_CAP:
            return {"err": "daily drawing cap reached"}
        _DAY["n"] += 1
    if W is None:
        import robot_warm as W
    user = "Draw: %s\n\n(The person asked in %s; any words inside the picture in that language.)" % (subject, "English" if lang == "en" else
                                                                                                        "their language (" + str(lang) + ")")
    svg = ""
    for model in ("opus", "sonnet"):
        try:
            raw = W.ask_text(SYSTEM, user, model=model, timeout=240, log=log, warm=False)
        except Exception:
            raw = None
        svg = _clean(raw)
        if svg:
            break
    if not svg:
        return {"err": "the drawing did not come out"}
    os.makedirs(CHAT_IMG, exist_ok=True)
    name = "%s_draw_%d.png" % (cid, int(time.time() * 1000))
    out = os.path.join(CHAT_IMG, name)
    try:
        ok = _render(svg, out)
    except Exception:
        ok = False
    if not ok:
        return {"err": "the drawing could not be rendered"}
    try:
        with open(out[:-4] + ".svg", "w", encoding="utf-8") as f:     # kept next to it - a change asked later starts from it
            f.write(svg)
    except Exception:
        pass
    return {"kind": "drawn", "file": name, "title": subject[:80], "w": SIZE, "h": SIZE}


if __name__ == "__main__":
    import sys, json
    sys.path.insert(0, HERE)
    print(json.dumps(make(" ".join(sys.argv[2:]) or "a cosy African hair salon at golden hour", sys.argv[1] if len(sys.argv) > 1 else "drawtest"), ensure_ascii=False))

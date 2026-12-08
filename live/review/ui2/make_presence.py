# -*- coding: utf-8 -*-
"""make_presence.py - the approved sphere on every OTHER page and picture (2026-12-08, owner: "the old Kino is still
there everywhere").
  1. kino_presence.js (drawn on every <canvas class="kpres">) is written from presence_template.js with the two painted
     pictures of make_orb.py, and its copies inside the pages are replaced.
  2. the picture files (chat icon, app icon, share card) are repainted from one still frame of that same script, taken
     in the installed Edge - so the pictures and the moving sphere are the same drawing.
The former pictures are kept in static/faces_before_20261208/.
  python -X utf8 review/ui2/make_presence.py
"""
import base64, io, os, shutil, sys

HERE = os.path.dirname(os.path.abspath(__file__))
LIVE = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import make_orb as MO
from PIL import Image, ImageDraw, ImageFont

PAGES = ("kino_panel_inject.html", "owl_atelier_page.html", "owl_kinoday_page.html", "owl_nav_inject.html")
MARK = "/* kino_presence.js (2026-"
BG = (4, 9, 13)


def script():
    ua, _ = MO.uri(MO.layer_a()); ub, _ = MO.uri(MO.layer_b())
    js = io.open(os.path.join(HERE, "presence_template.js"), encoding="utf-8").read().replace("\r\n", "\n").strip()
    return js.replace("%%ORB_A%%", ua).replace("%%ORB_B%%", ub)


def pages(js):
    io.open(os.path.join(LIVE, "kino_presence.js"), "w", encoding="utf-8", newline="\n").write(js + "\n")
    for f in PAGES:
        q = os.path.join(LIVE, f)
        t = io.open(q, encoding="utf-8", newline="").read()
        if t.count(MARK) != 1:
            print("  %s has %d copies - left as is" % (f, t.count(MARK))); continue
        a = t.index(MARK); b = t.index("</script>", a)
        nl = "\r\n" if "\r\n" in t else "\n"
        io.open(q, "w", encoding="utf-8", newline="").write(t[:a] + js.replace("\n", nl) + nl + t[b:])
        print("  %s updated" % f)


def still(js, size=1000):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge")
        pg = b.new_page()
        pg.set_content("<!doctype html><html><body><script>" + js + "</script></body></html>")
        pg.wait_for_function("KinoPresence.ready()", timeout=20000)
        u = pg.evaluate("KinoPresence.still(%d)" % size)
        b.close()
    return Image.open(io.BytesIO(base64.b64decode(u.split(",", 1)[1]))).convert("RGBA")


def font(sz, bold=False):
    for n in (("segoeuib.ttf", "arialbd.ttf") if bold else ("segoeui.ttf", "arial.ttf")):
        try:
            return ImageFont.truetype(n, sz)
        except Exception:
            pass
    return ImageFont.load_default()


def pictures(orb):
    st = os.path.join(LIVE, "static")
    bak = os.path.join(st, "faces_before_20261208")
    names = ("kino_avatar.png", "kinochat_round.png", "kinochat_192.png", "kinochat_og.png")
    if not os.path.isdir(bak):
        os.makedirs(bak)
        for n in names:
            shutil.copyfile(os.path.join(st, n), os.path.join(bak, n))
    # the square face (also the 'maskable' app icon: the sphere stays inside the safe middle)
    sq = Image.new("RGBA", (1000, 1000), BG + (255,))
    sq.alpha_composite(orb.resize((800, 800), Image.LANCZOS), (100, 100))
    sq.convert("RGB").save(os.path.join(st, "kino_avatar.png"), optimize=True)
    # the round one: the sphere alone, nothing around it
    orb.save(os.path.join(st, "kinochat_round.png"), optimize=True)
    orb.resize((192, 192), Image.LANCZOS).save(os.path.join(st, "kinochat_192.png"), optimize=True)
    # the share card, same words and places as before
    og = Image.new("RGBA", (1200, 630), (6, 10, 16, 255))
    og.alpha_composite(orb.resize((430, 430), Image.LANCZOS), (95, 100))
    d = ImageDraw.Draw(og)
    d.text((620, 150), "Kino Chat", font=font(92, True), fill=(255, 255, 255))
    d.text((622, 272), "L'assistant IA qui s'occupe de tout", font=font(32), fill=(214, 226, 236))
    d.text((622, 322), "Your AI that takes care of things", font=font(27), fill=(134, 152, 168))
    d.rounded_rectangle((622, 388, 880, 448), 30, fill=(30, 190, 110))
    d.text((751, 417), "Rejoins-nous", font=font(30, True), fill=(4, 20, 12), anchor="mm")
    og.convert("RGB").save(os.path.join(st, "kinochat_og.png"), optimize=True)
    print("  pictures: %s (former ones in static/faces_before_20261208)" % ", ".join(names))


def main():
    js = script()
    pages(js)
    orb = still(js)
    orb.save(os.path.join(HERE, "orb_still.png"))
    pictures(orb)


if __name__ == "__main__":
    main()

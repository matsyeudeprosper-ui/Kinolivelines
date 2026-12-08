# -*- coding: utf-8 -*-
"""make_orb.py - paints Kino's sphere (green, turquoise, blue energy) as two small pictures that the page turns slowly
in opposite directions. Painted by arithmetic here, once; no outside image, no outside service.
  python -X utf8 review/ui2/make_orb.py   -> writes the two pictures into kino_ui2.css (between the ORB marks) + a preview
"""
import base64, io, os
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
LIVE = os.path.dirname(os.path.dirname(HERE))
N = 320


def field():
    y, x = np.mgrid[0:N, 0:N].astype(np.float64)
    x = (x - N / 2 + .5) / (N / 2); y = (y - N / 2 + .5) / (N / 2)
    return np.hypot(x, y), np.arctan2(y, x)


def inv(r):
    return np.clip(1 - r, 0, 1)


def sm(a, b, v):
    t = np.clip((v - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def mix(c1, c2, t):
    c1 = c1 if c1.ndim == 3 else c1[None, None, :]
    c2 = c2 if c2.ndim == 3 else c2[None, None, :]
    return c1 * (1 - t[..., None]) + c2 * t[..., None]


G = np.array([28, 245, 146.]); C = np.array([24, 214, 226.]); B = np.array([27, 99, 255.]); D = np.array([3, 16, 34.]); W = np.array([220, 255, 245.])


def layer_a():
    """the body: currents that wind toward the centre, green on one side, blue on the other"""
    r, th = field()
    tw = th + 3.1 * inv(r) ** 1.25                                   # the winding
    hue = .5 + .5 * np.sin(tw + .9)                                  # which side is green, which is blue
    col = mix(G, B, sm(.3, .75, hue))
    col = mix(col, C, .6 * (.5 + .5 * np.sin(2 * tw - 1.1)) ** 2)
    arms = (.5 + .5 * np.sin(2 * tw + 4.5 * r + .8 * np.sin(tw))) ** 1.8     # two broad arms, not quite alike
    fine = (.5 + .5 * np.sin(7 * tw + 11 * r + 1.3 + 1.1 * np.sin(2 * tw))) ** 5
    lum = .10 + .78 * arms * sm(.10, .62, r) + .30 * fine * sm(.3, .85, r)
    lum *= .45 + .55 * sm(.0, .85, r)                                # darker heart
    lum += .35 * sm(.78, .97, r) * (.5 + .5 * np.sin(tw + 2.2))      # the rim lights up where the current arrives
    rgb = mix(D, col, np.clip(lum, 0, 1))
    a = 1 - sm(.965, 1.0, r)
    return np.dstack([np.clip(rgb, 0, 255), a * 255]).astype(np.uint8)


def layer_b():
    """a few light threads that turn the other way"""
    r, th = field()
    tw = th - 3.8 * inv(r) ** 1.05
    t1 = (.5 + .5 * np.sin(tw + 8 * r + .9 * np.sin(2 * th))) ** 30
    t2 = (.5 + .5 * np.sin(3 * tw - 10 * r + 2.1 + 1.4 * np.sin(th + 1))) ** 40
    a = (.6 * t1 + .38 * t2) * sm(.2, .5, r) * (1 - sm(.82, .98, r))
    col = mix(W, C, sm(.3, .9, r))
    return np.dstack([col, np.clip(a, 0, 1) * 255]).astype(np.uint8)


def uri(arr):
    b = io.BytesIO()
    Image.fromarray(arr, "RGBA").save(b, "WEBP", quality=78, method=6)
    return "data:image/webp;base64," + base64.b64encode(b.getvalue()).decode(), len(b.getvalue())


def main():
    a, b = layer_a(), layer_b()
    ua, na = uri(a); ub, nb = uri(b)
    p = os.path.join(LIVE, "kino_ui2.css")
    s = io.open(p, encoding="utf-8").read()
    m0, m1 = "/*ORB<*/", "/*>ORB*/"
    blk = m0 + "html.ui2{--orb-a:url(%s);--orb-b:url(%s)}" % (ua, ub) + m1
    if m0 in s:
        s = s[:s.index(m0)] + blk + s[s.index(m1) + len(m1):]
    else:
        s = s.rstrip("\n") + "\n" + blk + "\n"
    io.open(p, "w", encoding="utf-8", newline="\n").write(s)
    pv = Image.new("RGBA", (N, N), (4, 9, 13, 255))
    pv.alpha_composite(Image.fromarray(a, "RGBA")); pv.alpha_composite(Image.fromarray(b, "RGBA"))
    pv.save(os.path.join(HERE, "orb_preview.png"))
    print("orb: %d + %d bytes" % (na, nb))


if __name__ == "__main__":
    main()

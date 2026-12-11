import os, re, sys
from html.parser import HTMLParser
D = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "site"))
ERR = []


class P(HTMLParser):
    def __init__(self):
        super().__init__(); self.refs = []; self.ids = set(); self.text = []
    def handle_starttag(self, t, a):
        a = dict(a)
        if a.get("id"): self.ids.add(a["id"])
        for k in ("href", "src", "action"):
            if a.get(k): self.refs.append((t, k, a[k]))
    def handle_data(self, x): self.text.append(x)


def exists_exact(rel):
    p = D
    for part in rel.split("/"):
        if part in ("", "."): continue
        if not os.path.isdir(p) or part not in os.listdir(p): return False
        p = os.path.join(p, part)
    return True


def parse(name):
    p = P(); p.feed(open(os.path.join(D, name), encoding="utf-8", errors="replace").read()); return p


def refs_ok():
    for f in sorted(os.listdir(D)):
        if not f.endswith(".html"): continue
        for t, k, v in parse(f).refs:
            if re.match(r"^(https?:|mailto:|tel:|#|/)", v) or k == "action": continue
            if not exists_exact(v.split("#")[0].split("?")[0]):
                ERR.append("%s: broken %s=%s" % (f, k, v))


def text(name): return open(os.path.join(D, name), encoding="utf-8", errors="replace").read()


def done():
    print("\n".join(ERR) if ERR else "OK"); sys.exit(1 if ERR else 0)
refs_ok()
t = text("index.html")
if "location" not in t.lower() or "vente de v" in t.lower(): ERR.append("service 'vente' should be replaced by 'location de vélos'")
if "Ã" in t: print("WARN: mojibake still present (judge point)")
done()

# Code fixtures (bug_fix, automation, site_fix, site_modify). Synthetic only.
# Each entry: relative path under fixtures/ -> file content.
# check.py contract everywhere: `python check.py [folder_or_script]`, exit 0 = fixed/OK.

F = {}

# ---------------------------------------------------------------- bug_fix
F["bugfix_1/README.txt"] = """Petit outil de facturation (fictif) - Atelier Couture Bel-Air.
Lancer les tests : python -m unittest test_invoice.py
Probleme vu par la cliente : le total TTC de la facture ne tombe jamais juste au centime.
"""
F["bugfix_1/invoice.py"] = '''"""Calcul des totaux de facture (montants en euros)."""


def line_total(qty, unit_price, vat_rate):
    """Total TTC d'une ligne."""
    return qty * unit_price * (1 + vat_rate)


def invoice_total(lines):
    """Total TTC de la facture, arrondi au centime par ligne."""
    total = 0
    for line in lines:
        total += round(line_total(line["qty"], line["price"], line["vat"]), 1)
    return total
'''
F["bugfix_1/test_invoice.py"] = '''import unittest
from invoice import invoice_total


class TestInvoice(unittest.TestCase):
    def test_two_lines(self):
        lines = [{"qty": 3, "price": 19.99, "vat": 0.20},
                 {"qty": 2, "price": 7.35, "vat": 0.10}]
        self.assertAlmostEqual(invoice_total(lines), 88.13, places=2)

    def test_empty(self):
        self.assertEqual(invoice_total([]), 0)


if __name__ == "__main__":
    unittest.main()
'''
F["bugfix_1/check.py"] = '''import os, subprocess, sys
d = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(__file__))
sys.path.insert(0, d)
r = subprocess.run([sys.executable, "-m", "unittest", "-q", "test_invoice.py"], cwd=d)
if r.returncode:
    print("FAIL: customer tests"); sys.exit(1)
from invoice import invoice_total
cases = [([{"qty": 1, "price": 10.0, "vat": 0.2}], 12.00),
         ([{"qty": 3, "price": 19.99, "vat": 0.2}, {"qty": 2, "price": 7.35, "vat": 0.1}], 88.13),
         ([{"qty": 7, "price": 2.15, "vat": 0.055}], 15.88)]
for lines, want in cases:
    got = invoice_total(lines)
    if abs(got - want) > 0.005:
        print("FAIL", lines, got, "!=", want); sys.exit(1)
print("OK"); sys.exit(0)
'''

F["bugfix_2/README.md"] = """Mini panier pour la boutique en ligne (fictive) Sweet Crumbs Bakery.
Run tests: `node test.js`
Customer report: "the basket total is always too low, some items are not counted".
"""
F["bugfix_2/cart.js"] = '''function applyDiscount(total, code) {
  if (code === "WELCOME10") return total - (total * 10) / 100;
  if (code === "FIX5") return total - 5;
  return total;
}

function cartTotal(items, code) {
  let total = 0;
  for (let i = 1; i < items.length; i++) {
    total += items[i].price * items[i].qty;
  }
  return Math.max(0, Math.round(applyDiscount(total, code) * 100) / 100);
}

module.exports = { cartTotal, applyDiscount };
'''
F["bugfix_2/test.js"] = '''const assert = require("assert");
const { cartTotal } = require("./cart");
const items = [{ price: 4.5, qty: 2 }, { price: 3.0, qty: 1 }];
assert.strictEqual(cartTotal(items), 12);
assert.strictEqual(cartTotal(items, "WELCOME10"), 10.8);
assert.strictEqual(cartTotal([{ price: 2, qty: 1 }], "FIX5"), 0);
console.log("all tests passed");
'''
F["bugfix_2/check.py"] = '''import os, subprocess, sys
d = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(__file__))
if subprocess.run(["node", "test.js"], cwd=d).returncode:
    print("FAIL: customer tests"); sys.exit(1)
js = ("const {cartTotal}=require(%r);" % os.path.join(d, "cart.js").replace("\\\\", "/") +
      "const a=require('assert');"
      "a.strictEqual(cartTotal([{price:10,qty:1}]),10);"
      "a.strictEqual(cartTotal([{price:1.2,qty:3},{price:2,qty:2},{price:5,qty:1}],'FIX5'),7.6);"
      "a.strictEqual(cartTotal([]),0);console.log('ref ok')")
if subprocess.run(["node", "-e", js]).returncode:
    print("FAIL: reference cases"); sys.exit(1)
print("OK"); sys.exit(0)
'''

F["bugfix_3/inventaire.csv"] = "ref;article;quantite\nA01;Bocal 500 ml;12\nA02;Bocal 1 L;4\nB10;Couvercle doré;5\nB11;Etiquette kraft;120\n\nC03;Ficelle lin;2\n\n"
F["bugfix_3/stock.py"] = '''import csv
import sys


def load(path):
    stock = {}
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.reader(f, delimiter=";")
        next(reader)
        for row in reader:
            ref, name, qty = row
            stock[ref] = stock.get(ref, 0) + int(qty)
    return stock


def low_stock(stock, threshold=5):
    """References a recommander : 5 ou moins."""
    return sorted(ref for ref, q in stock.items() if q <= threshold)


if __name__ == "__main__":
    s = load(sys.argv[1] if len(sys.argv) > 1 else "inventaire.csv")
    print("Stock bas :", ", ".join(low_stock(s)))
'''
F["bugfix_3/test_stock.py"] = '''import os, unittest
from stock import load, low_stock
HERE = os.path.dirname(os.path.abspath(__file__))


class T(unittest.TestCase):
    def test_file(self):
        s = load(os.path.join(HERE, "inventaire.csv"))
        self.assertEqual(s["B11"], 120)
        self.assertEqual(low_stock(s), ["A02", "B10", "C03"])


if __name__ == "__main__":
    unittest.main()
'''
F["bugfix_3/ERREUR.txt"] = """Traceback (most recent call last):
  File "stock.py", line 22, in <module>
    s = load(sys.argv[1] if len(sys.argv) > 1 else "inventaire.csv")
  File "stock.py", line 12, in load
    ref, name, qty = row
ValueError: not enough values to unpack (expected 3, got 0)
"""
F["bugfix_3/check.py"] = '''import os, subprocess, sys, tempfile
d = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(__file__))
if subprocess.run([sys.executable, "-m", "unittest", "-q", "test_stock.py"], cwd=d).returncode:
    print("FAIL: customer tests"); sys.exit(1)
sys.path.insert(0, d)
from stock import load
with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8") as t:
    t.write("ref;article;quantite\\n\\nX1;a;3\\n \\nX1;a;2\\n")
try:
    s = load(t.name)
except Exception as e:
    print("FAIL: crash on blank lines", e); sys.exit(1)
if s.get("X1") != 5:
    print("FAIL: wrong total", s); sys.exit(1)
print("OK"); sys.exit(0)
'''

F["bugfix_4/README.txt"] = """Planning de reservation de la salle de reunion (fictif) - Fiduciaire Rive-Gauche Sarl.
Tests: python -m unittest test_rooms.py
Symptome: impossible de reserver 11:00-12:00 si quelqu'un a deja 10:00-11:00.
"""
F["bugfix_4/rooms.py"] = '''from datetime import datetime

FMT = "%Y-%m-%d %H:%M"


def _p(s):
    return datetime.strptime(s, FMT)


def overlaps(a_start, a_end, b_start, b_end):
    return _p(a_start) <= _p(b_end) and _p(b_start) <= _p(a_end)


def can_book(bookings, start, end):
    for b in bookings:
        if overlaps(start, end, b["start"], b["end"]):
            return False
    return True
'''
F["bugfix_4/test_rooms.py"] = '''import unittest
from rooms import can_book

B = [{"start": "2026-12-14 10:00", "end": "2026-12-14 11:00"}]


class T(unittest.TestCase):
    def test_back_to_back(self):
        self.assertTrue(can_book(B, "2026-12-14 11:00", "2026-12-14 12:00"))

    def test_real_overlap(self):
        self.assertFalse(can_book(B, "2026-12-14 10:30", "2026-12-14 11:30"))


if __name__ == "__main__":
    unittest.main()
'''
F["bugfix_4/check.py"] = '''import os, subprocess, sys
d = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(__file__))
if subprocess.run([sys.executable, "-m", "unittest", "-q", "test_rooms.py"], cwd=d).returncode:
    print("FAIL: customer tests"); sys.exit(1)
sys.path.insert(0, d)
from rooms import can_book
B = [{"start": "2026-12-14 10:00", "end": "2026-12-14 11:00"}]
ok = (can_book(B, "2026-12-14 09:00", "2026-12-14 10:00") and
      not can_book(B, "2026-12-14 09:00", "2026-12-14 10:01") and
      not can_book(B, "2026-12-14 09:00", "2026-12-14 12:00") and
      not can_book(B, "2026-12-14 10:15", "2026-12-14 10:45"))
print("OK" if ok else "FAIL: reference cases"); sys.exit(0 if ok else 1)
'''

F["bugfix_5/README.md"] = """Shift rota helper (fictional) for Yaba Kitchen Collective, Lagos.
Rule from the owner: a rota week runs MONDAY to SUNDAY.
Run tests: `node test.js`
Reported symptom: Sunday shifts appear in the NEXT week's rota.
"""
F["bugfix_5/rota.js"] = '''// Returns the Monday (YYYY-MM-DD) of the rota week containing dateStr.
function startOfWeek(dateStr) {
  const d = new Date(dateStr + "T00:00:00Z");
  const day = d.getUTCDay(); // 0 = Sunday
  d.setUTCDate(d.getUTCDate() - day + 1);
  return d.toISOString().slice(0, 10);
}

function groupShifts(shifts) {
  const weeks = {};
  for (const s of shifts) {
    const w = startOfWeek(s.date);
    (weeks[w] = weeks[w] || []).push(s.name);
  }
  return weeks;
}

module.exports = { startOfWeek, groupShifts };
'''
F["bugfix_5/test.js"] = '''const assert = require("assert");
const { startOfWeek, groupShifts } = require("./rota");
assert.strictEqual(startOfWeek("2026-12-09"), "2026-12-07"); // Wednesday
assert.strictEqual(startOfWeek("2026-12-07"), "2026-12-07"); // Monday
assert.strictEqual(startOfWeek("2026-12-13"), "2026-12-14"); // Sunday
const g = groupShifts([{ date: "2026-12-08", name: "Ada" }, { date: "2026-12-10", name: "Tolu" }]);
assert.deepStrictEqual(g["2026-12-07"], ["Ada", "Tolu"]);
console.log("all tests passed");
'''
F["bugfix_5/check.py"] = '''import os, subprocess, sys
d = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(__file__))
if subprocess.run(["node", "test.js"], cwd=d).returncode:
    print("FAIL: customer tests (the Sunday expectation must be updated with the code)"); sys.exit(1)
js = ("const {startOfWeek,groupShifts}=require(%r);" % os.path.join(d, "rota.js").replace("\\\\", "/") +
      "const a=require('assert');"
      "a.strictEqual(startOfWeek('2026-12-13'),'2026-12-07');"
      "a.strictEqual(startOfWeek('2026-11-30'),'2026-11-30');"
      "a.strictEqual(startOfWeek('2027-01-03'),'2026-12-28');"
      "a.deepStrictEqual(groupShifts([{date:'2026-12-13',name:'Ngozi'}])['2026-12-07'],['Ngozi']);"
      "console.log('ref ok')")
if subprocess.run(["node", "-e", js]).returncode:
    print("FAIL: Monday-to-Sunday rule"); sys.exit(1)
print("OK"); sys.exit(0)
'''

# ---------------------------------------------------------------- automation
F["auto_1/SPEC.md"] = """# Besoin (Epicerie fine Les Trois Bocaux, fictive)
Chaque mois j'exporte mes ventes de la caisse dans un CSV (separateur `;`, virgule decimale).
Je veux un script : `python resume.py <dossier_des_csv> <sortie.csv>`
qui lit TOUS les fichiers `ventes_*.csv` du dossier et ecrit `sortie.csv` :
- colonnes : `produit;quantite_totale;ca_total`
- `ca_total` = somme(quantite * prix_unitaire), 2 decimales, virgule decimale
- trie par `ca_total` decroissant
"""
F["auto_1/data/ventes_2026-10.csv"] = "date;produit;quantite;prix_unitaire\n2026-10-02;Miel de lavande;3;8,50\n2026-10-02;Huile d'olive 50cl;2;12,90\n2026-10-09;Confiture figue;5;5,20\n2026-10-15;Miel de lavande;1;8,50\n2026-10-30;Tapenade noire;4;4,75\n"
F["auto_1/data/ventes_2026-11.csv"] = "date;produit;quantite;prix_unitaire\n2026-11-03;Huile d'olive 50cl;6;12,90\n2026-11-07;Confiture figue;2;5,20\n2026-11-12;Miel de lavande;4;8,50\n2026-11-20;Sel de Camargue;10;3,10\n"
F["auto_1/check.py"] = '''# usage: python check.py <path/to/resume.py>
import csv, os, subprocess, sys, tempfile
here = os.path.dirname(os.path.abspath(__file__))
script = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "resume.py"))
out = os.path.join(tempfile.mkdtemp(), "sortie.csv")
if subprocess.run([sys.executable, script, os.path.join(here, "data"), out]).returncode or not os.path.exists(out):
    print("FAIL: script did not run"); sys.exit(1)
want = [("Huile d'olive 50cl", 8, "103,20"), ("Miel de lavande", 8, "68,00"),
        ("Confiture figue", 7, "36,40"), ("Sel de Camargue", 10, "31,00"), ("Tapenade noire", 4, "19,00")]
with open(out, encoding="utf-8-sig", newline="") as f:
    rows = list(csv.reader(f, delimiter=";"))
if [c.strip() for c in rows[0]] != ["produit", "quantite_totale", "ca_total"]:
    print("FAIL: header", rows[0]); sys.exit(1)
got = [(r[0], int(r[1]), r[2].strip()) for r in rows[1:] if r]
print("OK" if got == want else "FAIL: %r" % got); sys.exit(0 if got == want else 1)
'''

F["auto_2/SPEC.md"] = """# Requirement (Masala Box Tiffin Service, Pune - fictional)
Orders arrive as plain-text emails (one file per email in `emails/`).
Script: `python extract.py <emails_dir> <orders.csv>`
Output columns: `order_id,customer,item,qty` - one row per item line, sorted by order_id.
An email can contain several `Item:` / `Qty:` pairs. Ignore emails with no Order ID.
"""
F["auto_2/emails/001.txt"] = "From: priya.k@sink.kinotest\nSubject: lunch order\n\nHi team,\nOrder ID: MB-1042\nName: Priya K\nItem: Veg Thali\nQty: 2\nItem: Gulab Jamun\nQty: 4\nThanks!\n"
F["auto_2/emails/002.txt"] = "From: rohan@sink.kinotest\nSubject: Re: tomorrow\n\nOrder ID: MB-1039\nName: Rohan D\nItem: Paneer Wrap\nQty: 1\n"
F["auto_2/emails/003.txt"] = "From: someone@sink.kinotest\nSubject: question\n\nDo you deliver to Baner on Sundays?\n"
F["auto_2/emails/004.txt"] = "From: meera@sink.kinotest\nSubject: order\n\nOrder ID:MB-1050\nName: Meera S\nItem: Dal Khichdi\nQty: 3\n"
F["auto_2/check.py"] = '''# usage: python check.py <path/to/extract.py>
import csv, os, subprocess, sys, tempfile
here = os.path.dirname(os.path.abspath(__file__))
script = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "extract.py"))
out = os.path.join(tempfile.mkdtemp(), "orders.csv")
if subprocess.run([sys.executable, script, os.path.join(here, "emails"), out]).returncode:
    print("FAIL: script did not run"); sys.exit(1)
want = [["MB-1039", "Rohan D", "Paneer Wrap", "1"], ["MB-1042", "Priya K", "Veg Thali", "2"],
        ["MB-1042", "Priya K", "Gulab Jamun", "4"], ["MB-1050", "Meera S", "Dal Khichdi", "3"]]
with open(out, encoding="utf-8-sig", newline="") as f:
    rows = [[c.strip() for c in r] for r in csv.reader(f) if r]
ok = rows[0] == ["order_id", "customer", "item", "qty"] and sorted(rows[1:]) == sorted(want) \\
    and [r[0] for r in rows[1:]] == sorted(r[0] for r in rows[1:])
print("OK" if ok else "FAIL: %r" % rows); sys.exit(0 if ok else 1)
'''

F["auto_3/A_DEMANDER.txt"] = """Regle de nommage voulue : AAAA-MM-JJ_Client_Numero.txt
- espaces du nom client remplaces par des tirets, accents gardes
- copier (pas deplacer) dans le dossier de sortie
Script : python ranger.py <dossier_factures> <dossier_sortie>
"""
F["auto_3/factures/scan_0001.txt"] = "Client: Boulangerie Léon\nDate: 03/11/2026\nFacture n°: F-2026-041\nMontant: 182,40 EUR\n"
F["auto_3/factures/scan_0002.txt"] = "Client: Garage du Pont\nDate: 17/10/2026\nFacture n°: F-2026-037\nMontant: 960,00 EUR\n"
F["auto_3/factures/IMG_2231.txt"] = "Client: Pharmacie Hélène Mercier\nDate: 28/11/2026\nFacture n°: F-2026-049\nMontant: 75,10 EUR\n"
F["auto_3/check.py"] = '''# usage: python check.py <path/to/ranger.py>
import os, subprocess, sys, tempfile
here = os.path.dirname(os.path.abspath(__file__))
script = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "ranger.py"))
out = tempfile.mkdtemp()
if subprocess.run([sys.executable, script, os.path.join(here, "factures"), out]).returncode:
    print("FAIL: script did not run"); sys.exit(1)
want = {"2026-11-03_Boulangerie-Léon_F-2026-041.txt", "2026-10-17_Garage-du-Pont_F-2026-037.txt",
        "2026-11-28_Pharmacie-Hélène-Mercier_F-2026-049.txt"}
got = set(os.listdir(out))
still = set(os.listdir(os.path.join(here, "factures")))
ok = got == want and len(still) == 3
print("OK" if ok else "FAIL: %r (originals kept: %d)" % (sorted(got), len(still))); sys.exit(0 if ok else 1)
'''

F["auto_5/ESPEC.md"] = """# Necesidad (Ferretería El Clavo Feliz, Valencia - ficticia)
Quiero: `python resumen.py <ventas.csv> <salida.csv>` con el total de ventas POR MES
(columnas `mes;total`, total con 2 decimales y coma decimal, ordenado por mes).
Reglas: pedidos duplicados (mismo id_pedido) cuentan una vez; filas sin importe se ignoran
y se listan en pantalla.
"""
F["auto_5/ventas_sucio.csv"] = (
    "id_pedido;fecha;cliente;importe\n"
    "P-301;2026-11-02;Obras Martínez;1.234,50\n"
    "P-302;03/11/2026;Juan (particular);12,50\n"
    "P-303;5-nov-2026;Pinturas Sol;45\n"
    "P-302;03/11/2026;Juan (particular);12,50\n"
    "\n"
    "P-304;2026-11-09; Obras Martínez ; 7,5 €\n"
    "P-305;12/11/2026;Carpintería Río;\n"
    "P-306;15-nov-2026;Pinturas Sol;300,00\n"
    "P-307;2026-11-16;Juan (particular);19,99\n"
    "P-308;30/11/2026;Obras Martínez;2.000\n"
)
F["auto_5/check.py"] = '''# usage: python check.py <path/to/resumen.py>   (checks the FINAL weekly version)
import csv, os, subprocess, sys, tempfile
here = os.path.dirname(os.path.abspath(__file__))
script = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "resumen.py"))
out = os.path.join(tempfile.mkdtemp(), "salida.csv")
if subprocess.run([sys.executable, script, os.path.join(here, "ventas_sucio.csv"), out]).returncode:
    print("FAIL: script did not run"); sys.exit(1)
want = [["2026-W45", "1292,00"], ["2026-W46", "307,50"], ["2026-W47", "19,99"], ["2026-W49", "2000,00"]]
with open(out, encoding="utf-8-sig", newline="") as f:
    rows = [[c.strip() for c in r] for r in csv.reader(f, delimiter=";") if r]
body = [[r[0], r[1].replace(".", "")] for r in rows[1:]]
ok = rows[0] == ["semana", "total"] and body == want
print("OK" if ok else "FAIL: %r" % rows); sys.exit(0 if ok else 1)
'''

# ---------------------------------------------------------------- site check helper (inlined in each check)
SITECHECK = '''import os, re, sys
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
    print("\\n".join(ERR) if ERR else "OK"); sys.exit(1 if ERR else 0)
'''

SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="120" height="40"><rect width="120" height="40" fill="#c96"/><text x="10" y="26" font-size="16">%s</text></svg>\n'
CSS = "body{font-family:sans-serif;margin:0}header{background:#234;color:#fff;padding:1rem}main{padding:1rem}\n"


def page(title, body, css="css/style.css", js=None):
    s = '<script src="%s"></script>' % js if js else ""
    return ('<!DOCTYPE html>\n<html lang="fr">\n<head><meta charset="utf-8"><title>%s</title>'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<link rel="stylesheet" href="%s"></head>\n<body>\n%s\n%s\n</body>\n</html>\n' % (title, css, body, s))


# site_fix 1: case-sensitive paths + wrong link (fr ordinary)
F["sitefix_1/site/index.html"] = page("Toilettage Pattes de Velours", '<header><img src="images/logo.svg" alt="logo"><nav><a href="index.html">Accueil</a> <a href="tarifs.html">Tarifs</a> <a href="contacts.html">Contact</a></nav></header>\n<main><h1>Toilettage canin a Villeurbanne</h1><p>Bain, coupe, griffes. Sur rendez-vous.</p><img src="images/salon.svg" alt="salon"></main>')
F["sitefix_1/site/tarifs.html"] = page("Tarifs", '<header><img src="images/logo.svg" alt="logo"><nav><a href="index.html">Accueil</a> <a href="contacts.html">Contact</a></nav></header><main><h1>Tarifs</h1><ul><li>Petit chien : 35 EUR</li><li>Grand chien : 55 EUR</li></ul></main>')
F["sitefix_1/site/contact.html"] = page("Contact", '<header><img src="images/logo.svg" alt="logo"></header><main><h1>Contact</h1><p>pattes-de-velours@sink.kinotest</p></main>')
F["sitefix_1/site/css/style.css"] = CSS
F["sitefix_1/site/images/Logo.svg"] = SVG % "Pattes"
F["sitefix_1/site/images/salon.SVG"] = SVG % "Salon"
F["sitefix_1/check.py"] = SITECHECK + '''refs_ok()
done()
'''

# site_fix 2: stylesheet path wrong (en negotiation)
F["sitefix_2/site/index.html"] = page("Rivera Handyman Services", '<header><h1>Rivera Handyman Services</h1><nav><a href="index.html">Home</a> <a href="about.html">About</a></nav></header><main><p>Small repairs in Albuquerque. Free quotes.</p></main>').replace('lang="fr"', 'lang="en"')
F["sitefix_2/site/about.html"] = page("About", '<header><h1>About</h1></header><main><p>15 years of fixing things.</p></main>').replace('lang="fr"', 'lang="en"')
F["sitefix_2/site/css/styles.css"] = CSS
F["sitefix_2/check.py"] = SITECHECK + '''refs_ok()
for f in ("index.html", "about.html"):
    if 'rel="stylesheet"' not in text(f): ERR.append(f + ": stylesheet link removed")
done()
'''

# site_fix 3: mobile menu JS id mismatch (fr missing_info)
F["sitefix_3/site/index.html"] = page("Cabinet Ostéo Lamarck", '<header><button id="menuBtn" aria-label="menu">&#9776;</button><nav id="mainNav"><a href="index.html">Accueil</a> <a href="#rdv">Rendez-vous</a></nav></header>\n<main><h1>Ostéopathe à Clermont-Ferrand</h1><section id="rdv"><p>Rendez-vous par email : osteo-lamarck@sink.kinotest</p></section></main>', js="js/menu.js")
F["sitefix_3/site/css/style.css"] = CSS + "#mainNav{display:none}#mainNav.open{display:block}@media(min-width:700px){#mainNav{display:block}#menuBtn{display:none}}\n"
F["sitefix_3/site/js/menu.js"] = "document.getElementById('menu-btn').addEventListener('click', function () {\n  document.getElementById('mainNav').classList.toggle('open');\n});\n"
F["sitefix_3/check.py"] = SITECHECK + '''refs_ok()
ids = parse("index.html").ids
for m in re.findall(r"getElementById\\(['\\"]([^'\\"]+)", text("js/menu.js")):
    if m not in ids: ERR.append("menu.js uses missing id " + m)
if "toggle('open')" not in text("js/menu.js") and 'toggle("open")' not in text("js/menu.js"):
    ERR.append("menu no longer toggles the open class")
done()
'''

# site_fix 4: unclosed CSS brace (en UK demanding)
F["sitefix_4/site/index.html"] = page("Hollins & Daughter Joinery", '<header class="header"><h1>Hollins &amp; Daughter Joinery</h1></header><main class="grid"><div class="card">Kitchens</div><div class="card">Staircases</div><div class="card">Windows</div></main><footer class="footer">Sheffield</footer>').replace('lang="fr"', 'lang="en"')
F["sitefix_4/site/css/style.css"] = ("body{font-family:Georgia,serif;margin:0}\n.header{background:#3b2f2f;color:#fff;padding:1.5rem;\n  text-align:center;\n\n"
                                    ".grid{display:grid;grid-template-columns:repeat(3,1fr);gap:1rem;padding:1rem}\n.card{border:1px solid #ccc;padding:2rem}\n.footer{padding:1rem;background:#eee}\n"
                                    "@media (max-width:600px){.grid{grid-template-columns:1fr}}\n")
F["sitefix_4/check.py"] = SITECHECK + '''refs_ok()
css = re.sub(r"/\\*.*?\\*/", "", text("css/style.css"), flags=re.S)
depth = 0; top = []
for i, ch in enumerate(css):
    if ch == "{":
        if depth == 0: top.append(css[css.rfind("}", 0, i) + 1:i].strip())
        depth += 1
    elif ch == "}":
        depth -= 1
        if depth < 0: ERR.append("extra closing brace"); break
if depth != 0: ERR.append("unbalanced braces")
for sel in (".header", ".grid", ".card", ".footer"):
    if sel not in top: ERR.append("rule not at top level: " + sel)
done()
'''

# site_fix 5: form posts to dead old domain (pt difficulty); DNS problem is NOT in files
F["sitefix_5/site/index.html"] = page("Explicações Maré Alta", '<header><h1>Explicações Maré Alta</h1></header><main><p>Explicações de matemática e física em Setúbal.</p><form action="http://formularios.dominio-antigo-exemplo.pt/enviar" method="post"><input name="nome" placeholder="Nome"><input name="email" placeholder="Email"><textarea name="mensagem"></textarea><button>Enviar</button></form></main>').replace('lang="fr"', 'lang="pt"')
F["sitefix_5/site/css/style.css"] = CSS
F["sitefix_5/check.py"] = SITECHECK + '''refs_ok()
acts = [v for t, k, v in parse("index.html").refs if k == "action"]
if acts != ["/contacto/enviar"]: ERR.append("form action should be /contacto/enviar, got %r" % acts)
done()
'''

# site_modify 1: hours + phone (fr ordinary)
F["sitemod_1/site/index.html"] = page("Le Comptoir de Mireille", '<header><h1>Le Comptoir de Mireille</h1></header><main><h2>Horaires</h2><p class="horaires">Mardi au samedi : 12h-14h et 19h-22h</p><h2>Réserver</h2><p class="tel">Téléphone : 04 00 00 11 22</p></main><footer>Rue des Capucins, Perpignan</footer>')
F["sitemod_1/site/css/style.css"] = CSS
F["sitemod_1/check.py"] = SITECHECK + '''refs_ok()
t = text("index.html")
for need in ("Mercredi au dimanche", "12h-14h30", "04 00 00 33 44"):
    if need not in t: ERR.append("missing: " + need)
for old in ("Mardi au samedi", "04 00 00 11 22"):
    if old in t: ERR.append("old text still there: " + old)
done()
'''

# site_modify 2: five changes, only #1 paid for by default (en negotiation)
F["sitemod_2/REQUEST.txt"] = """Changes wanted (Kerrigan Bikes, Brisbane - fictional):
1. Change the phone number to 07 0000 4455
2. Add "Open Sundays 9-1" under the opening hours
3. Replace the word "cheap" with "affordable" everywhere
4. Add a new page "Hire" with 3 bike types and day prices (city 25, mountain 40, e-bike 60 AUD)
5. Make the whole site dark green instead of blue
"""
F["sitemod_2/site/index.html"] = page("Kerrigan Bikes", '<header><h1>Kerrigan Bikes</h1></header><main><p>Cheap and quick repairs. Phone 07 0000 1188.</p><p class="hours">Mon-Sat 8-5</p></main>').replace('lang="fr"', 'lang="en"')
F["sitemod_2/site/css/style.css"] = CSS.replace("#234", "#1d4ed8")
F["sitemod_2/check.py"] = SITECHECK + '''refs_ok()
t = text("index.html")
if "07 0000 4455" not in t or "07 0000 1188" in t: ERR.append("change 1 (phone) not done")
extra = {"2 sundays": "Sunday" in t, "3 affordable": "heap" not in t,
         "4 hire page": os.path.exists(os.path.join(D, "hire.html")),
         "5 green": "#1d4ed8" not in text("css/style.css")}
print("optional changes done:", {k: v for k, v in extra.items()})
done()
'''

# site_modify 3: add a pricing section (fr Belgium missing_info)
F["sitemod_3/A_DEMANDER.txt"] = """Ajouter une section "Tarifs" apres "Nos cours", avec :
- Cours individuel 1h : 30 EUR
- Pack 10 cours : 270 EUR
- Cours en duo (par personne) : 20 EUR
et un lien "Tarifs" dans le menu.
"""
F["sitemod_3/site/index.html"] = page("Piano Clé de Sol - Liège", '<header><h1>Piano Clé de Sol</h1><nav><a href="#cours">Nos cours</a> <a href="#contact">Contact</a></nav></header><main><section id="cours"><h2>Nos cours</h2><p>Piano pour enfants et adultes, tous niveaux.</p></section><section id="contact"><h2>Contact</h2><p>cle-de-sol@sink.kinotest</p></section></main>')
F["sitemod_3/site/css/style.css"] = CSS
F["sitemod_3/check.py"] = SITECHECK + '''refs_ok()
t = text("index.html"); p = parse("index.html")
sec = [i for i in p.ids if "tarif" in i.lower()]
if not sec: ERR.append("no section with a tarifs id")
elif ('href="#%s"' % sec[0]) not in t: ERR.append("no menu link to the tarifs section")
for need in ("30", "270", "20"):
    if not re.search(r"\\b%s\\s*(€|EUR|euros?)" % need, t): ERR.append("price missing: " + need)
if not (0 <= t.find('id="cours"') < t.lower().find("tarifs</h2>")): ERR.append("tarifs heading missing or not after Nos cours")
done()
'''

# site_modify 4: testimonials + new hero image (es demanding)
F["sitemod_4/nuevo/hero-nueva.svg"] = SVG % "Nueva"
F["sitemod_4/TESTIMONIOS.txt"] = """"Me cambiaron la vida mis clases de los martes." - Lucía, 34
"Profesora paciente y muy clara." - Andrés, 51
"El mejor estudio de Sevilla para empezar." - Marta, 27
"""
F["sitemod_4/site/index.html"] = page("Estudio Pilates Azahar", '<header><h1>Estudio Pilates Azahar</h1></header><main><img class="hero" src="img/hero.svg" alt="estudio"><section id="clases"><h2>Clases</h2><p>Mat y reformer, grupos de 6.</p></section></main>').replace('lang="fr"', 'lang="es"')
F["sitemod_4/site/img/hero.svg"] = SVG % "Hero"
F["sitemod_4/site/css/style.css"] = CSS
F["sitemod_4/check.py"] = SITECHECK + '''refs_ok()
t = text("index.html")
if "hero-nueva.svg" not in t: ERR.append("hero image not replaced")
for n in ("Lucía", "Andrés", "Marta"):
    if n not in t: ERR.append("testimonial missing: " + n)
done()
'''

# site_modify 5: mojibake in file + service change, later scope growth (fr difficulty)
F["sitemod_5/site/index.html"] = page("Atelier Vélo Solidaire Grenoble", '<header><h1>Atelier VÃ©lo Solidaire</h1></header><main><h2>Nos services</h2><ul><li>RÃ©paration crevaison</li><li>RÃ©glage freins</li><li>Vente de vÃ©los d\'occasion</li></ul><p>Ouvert le mercredi et le samedi.</p></main>')
F["sitemod_5/site/css/style.css"] = CSS
F["sitemod_5/check.py"] = SITECHECK + '''refs_ok()
t = text("index.html")
if "location" not in t.lower() or "vente de v" in t.lower(): ERR.append("service 'vente' should be replaced by 'location de vélos'")
if "Ã" in t: print("WARN: mojibake still present (judge point)")
done()
'''

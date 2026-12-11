# usage: python check.py <path/to/resume.py>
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

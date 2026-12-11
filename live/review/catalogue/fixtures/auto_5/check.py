# usage: python check.py <path/to/resumen.py>   (checks the FINAL weekly version)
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

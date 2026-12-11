# usage: python check.py <path/to/extract.py>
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
ok = rows[0] == ["order_id", "customer", "item", "qty"] and sorted(rows[1:]) == sorted(want) \
    and [r[0] for r in rows[1:]] == sorted(r[0] for r in rows[1:])
print("OK" if ok else "FAIL: %r" % rows); sys.exit(0 if ok else 1)

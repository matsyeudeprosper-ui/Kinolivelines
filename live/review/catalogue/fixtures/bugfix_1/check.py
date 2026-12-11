import os, subprocess, sys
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

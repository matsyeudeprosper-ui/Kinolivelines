import os, subprocess, sys, tempfile
d = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(__file__))
if subprocess.run([sys.executable, "-m", "unittest", "-q", "test_stock.py"], cwd=d).returncode:
    print("FAIL: customer tests"); sys.exit(1)
sys.path.insert(0, d)
from stock import load
with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8") as t:
    t.write("ref;article;quantite\n\nX1;a;3\n \nX1;a;2\n")
try:
    s = load(t.name)
except Exception as e:
    print("FAIL: crash on blank lines", e); sys.exit(1)
if s.get("X1") != 5:
    print("FAIL: wrong total", s); sys.exit(1)
print("OK"); sys.exit(0)

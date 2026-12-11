# usage: python check.py <path/to/ranger.py>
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

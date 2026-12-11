import os, subprocess, sys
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

"""2026-12-17: a NEW demonstration needs a stated reason and a daily room; no auto queue; first emails no longer need one.
Temp store only - never the live prospects."""
import os, sys, json, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "robots"))
import kino_sales as S, kino_team as T
F = 0
tmp = tempfile.mkdtemp()
S.STORE = os.path.join(tmp, "p.json")
now = time.time()
items = [{"id": "a1", "name": "Synthetic Bakery A", "key": "a1", "stage": "checked", "email": "a@example.invalid"},
         {"id": "b1", "name": "Synthetic Garage B", "key": "b1", "stage": "checked", "email": "b@example.invalid",
          "preview": "https://x.invalid/previews/b/"}]
items += [{"id": "d%d" % i, "name": "Done %d" % i, "key": "d%d" % i, "stage": "preview", "preview": "u", "preview_t": now} for i in range(3)]
json.dump({"items": items}, open(S.STORE, "w"))
r = S.preview(None, "Synthetic Bakery A", tmp, why="")
F += "worth its cost" not in r
r = S.preview(None, "Synthetic Bakery A", tmp, why="x" * 60)
F += "3 new demonstrations today" not in r
r = S.preview(None, "Synthetic Garage B", os.path.join(tmp, "nope"))   # existing one: no why asked, goes on to the folder check
F += "worth" in r or "today" in r
F += T.AUTO_OFF is not True or T.auto_previews(None) is not None
print("FAILS", F)

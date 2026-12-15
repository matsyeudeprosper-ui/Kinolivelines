"""2026-12-15 owner: after a rough patch (a backup brain spoke for him) he remembers it and talks about it when it fits.
Synthetic chat, temp store (never the live kino_rough_patch.json)."""
import os, sys, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_rough as R
R.FILE = os.path.join(tempfile.mkdtemp(), "rough.json")
ok = True


def chk(name, cond):
    global ok
    print(("OK  " if cond else "BAD ") + name)
    ok = ok and bool(cond)

now = time.time()
A = "Voilà, tout est fait : la page est en ligne et la photo est retouchée."
chat = {"id": "kctest_rough_synthetic", "msgs": [
    {"role": "user", "text": "tu as fini ?", "t": now - 7200},
    {"role": "ai", "text": A, "t": now - 7100}, {"role": "ai", "text": A, "t": now - 7000}]}
R.note(chat["id"], now - 7100)
R.note(chat["id"], now - 7000)
b = R.block(chat, "fr", now)
chk("one patch from two close turns", len(R._load()[chat["id"]]) == 1)
chk("he sees what the stand-in wrote, copies counted", A[:40] in b and "1 copies" in b)
chk("not offered while still fresh", R.block(chat, "fr", now - 6900) == "")
chk("english version", "ROUGH PATCH" in R.block(chat, "en", now))
R.told(chat["id"])
chk("closed after he talked about it", R.block(chat, "fr", now) == "")
R.note(chat["id"], now - 20 * 86400)
chk("a very old patch is let go", R.block(chat, "fr", now) == "")
print("ALL OK" if ok else "FAILED")

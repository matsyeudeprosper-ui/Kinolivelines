"""12-25: a model answer with '%%s' still yields a clean link (no stray '%'). Fake model + fake link, no mail sent."""
import os, sys, types
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_mail as KM
ok = fail = 0
def check(n, c):
    global ok, fail
    ok += bool(c); fail += not c; print(("ok   " if c else "FAIL ") + n)
sys.modules["kino_chatapp"] = types.SimpleNamespace(invite_link=lambda k: "https://chat.example.invalid/kinochat?k=X")
for ans in ("Or, if easier, write in Kino Chat: %%s", "Or write in Kino Chat: %s"):
    sys.modules["robot_warm"] = types.SimpleNamespace(ask_text=lambda *a, _r=ans, **k: _r)
    out = KM.chat_invite("a@example.invalid", "Hello")
    check("clean link for %r" % ans, out.endswith(": https://chat.example.invalid/kinochat?k=X") and "%" not in out)
print("%d ok, %d fail" % (ok, fail)); sys.exit(1 if fail else 0)

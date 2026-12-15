"""kino_one._repeat_of: a message he already sent (almost word for word) is caught; new words are not (synthetic text only)"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_one as K

A = "Salut, désolé pour le retard d'hier. Voilà les retouches : la photo est prête et le site est en ligne, regarde le lien."
B = "Bonjour ! Pour la galerie, peux-tu me dire quelles images tu veux changer ? Je m'en occupe dès que je les ai."
L = "Je corrige maintenant la page officielle : le nom change là où il apparaît, et je retouche ta photo dans la foulée. " * 3
msgs = [{"role": "ai", "text": A, "t": 1}, {"role": "user", "text": "ok", "t": 2}, {"role": "ai", "text": L + "Fin un.", "t": 3}]
ok = True
def chk(name, got, want):
    global ok
    print(("OK  " if bool(got) == want else "BAD ") + name)
    ok = ok and bool(got) == want
chk("exact copy caught", K._repeat_of(A, msgs), True)
chk("copy with spacing/case changes caught", K._repeat_of("  " + A.upper().replace(" ", "  "), msgs), True)
chk("same opening paragraph caught", K._repeat_of(L + "Une toute autre fin, bien différente de la première.", msgs), True)
chk("new message passes", K._repeat_of(B, msgs), False)
chk("short words never counted", K._repeat_of("ok", [{"role": "ai", "text": "ok", "t": 1}]), False)
chk("their own words are not his", K._repeat_of(A, [{"role": "user", "text": A, "t": 1}]), False)
print("ALL OK" if ok else "FAILED")

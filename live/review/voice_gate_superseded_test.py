"""2026-12-16 ONE KINO point 7: an old job report is let go only when one of HIS newer messages is the same thing.
Synthetic data only, no store touched, 3 embedding calls."""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "robots"))
import kino_voice_gate as V

now = time.time()
old = ("Voici ta fiche Google Business : Fleurs du Coin, fleuriste a [ville], [adresse]. Horaires : [a completer]. "
       "Bouquets de saison, livraison locale. Envoie-moi ton adresse et tes horaires et je la finis.")
full = ("Ta fiche Google Business est prete : Fleurs du Coin, fleuriste, 12 rue des Lilas 33000 Bordeaux. "
        "Ouvert du mardi au samedi 9h-19h, dimanche 9h-13h. Bouquets de saison, livraison locale.")
ig = ("Ta bio Instagram est prete : Fleurs du Coin - fleuriste a Bordeaux. Bouquets de saison, livraison locale. "
      "Lien vers ton site dans la bio, 12 rue des Lilas.")
other = "Bon courage pour ton marche de demain, et dis-moi comment s'est passe le rendez-vous chez le dentiste."
composed = now - 3600
fails = 0


def chk(name, got, want):
    global fails
    ok = got == want
    fails += 0 if ok else 1
    print(("ok  " if ok else "FAIL") + " " + name, got)


M_new = [{"role": "user", "text": "12 rue des Lilas, mardi-samedi 9h-19h", "t": now - 900},
         {"role": "ai", "text": full, "t": now - 600}]
chk("newer full card supersedes the old job card", V._superseded(old, M_new, composed, now), True)
M_other = [{"role": "ai", "text": other, "t": now - 600}]
chk("unrelated newer message does not", V._superseded(old, M_other, composed, now), False)
chk("another deliverable for the same shop does not", V._superseded(old, [{"role": "ai", "text": ig, "t": now - 600}], composed, now), False)
M_before = [{"role": "ai", "text": full, "t": composed - 60}]
chk("a card written BEFORE the job was composed does not", V._superseded(old, M_before, composed, now), False)
chk("no composed time: never", V._superseded(old, M_new, None, now), False)
print("FAILS", fails)
sys.exit(1 if fails else 0)

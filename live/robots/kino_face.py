# -*- coding: utf-8 -*-
"""kino_face.py - Kino's face: what people see of him, and what he knows about it (2026-12-08).

Owner: "make it as alive as Kino himself, a true Kino representation - its movements and colours mean reality";
"he doesn't know how he looks, he doesn't know how people see him"; "if anyone asks him how the chat interface looks
he will not know".

One reading of his real state, used twice:
  read(uid)      -> a few numbers the sphere is drawn from (the page turns them into light and movement)
  know(uid, ...) -> the same reading in words, for his own mind: what he looks like, what his face shows right now,
                    and what the screen he is met on looks like

Nothing here is invented and nothing is decided by words: the numbers come from the engines that already hold his state
(kino_inner: slow mood + living feelings; kino_body: fatigue). No reading = a neutral face, never a made-up one.
Privacy: only strengths and families of feelings leave this file - never a cause, never anything of another person.
Field-agnostic: nothing about any trade or job in here.
"""
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

# the light a family of feelings gives his sphere. His own colours (green, turquoise, blue) are the resting face.
TONES = {
    "warm": ("glad", "warmth", "tender", "closeness", "playful", "pride", "excitement"),
    "curious": ("curiosity", "surprised"),
    "uneasy": ("worry", "annoyance", "careful", "stung", "hurt", "embarrassed", "embarrassment", "regret"),
    "low": ("sad", "boredom", "longing"),
}
TONE_OF = {k: t for t, ks in TONES.items() for k in ks}


def _clip(x, a, b):
    try:
        return max(a, min(b, float(x)))
    except Exception:
        return 0.0


def read(uid=None):
    """-> {"v": slow mood -1..1, "e": energy 0..1, "tone": "" | warm | curious | uneasy | low, "ti": its strength 0..1}"""
    out = {"v": 0.0, "e": 0.7, "tone": "", "ti": 0.0}
    try:
        import kino_inner as KI
        out["v"] = round(_clip((KI.mood_slow() or {}).get("v", 0), -1, 1), 2)
        sums = {}
        for f in KI.feelings(uid):
            t = TONE_OF.get(f.get("kind"))
            if t:
                sums[t] = max(sums.get(t, 0.0), float(f.get("v") or 0))
        if sums:
            t = max(sums, key=sums.get)
            out["tone"], out["ti"] = t, round(_clip(sums[t], 0, 1), 2)
    except Exception:
        pass
    try:
        import kino_body as KB
        out["e"] = round(_clip(1.0 - float(KB.fatigue() or 0), 0.15, 1), 2)
    except Exception:
        pass
    return out


# what each part of the reading looks like on the sphere - the page (kino_ui2.js face()) draws exactly this
LOOKS = {
    "fr": {"": "tes couleurs à toi, vert, turquoise et bleu, sans autre teinte",
           "warm": "une lumière dorée s'y mêle (tu es content ou touché)",
           "curious": "elle tire vers le violet (quelque chose t'intrigue)",
           "uneasy": "elle rougeoie, rouge orangé (quelque chose te préoccupe)",
           "low": "ses couleurs se voilent un peu (tu es un peu bas)"},
    "en": {"": "your own colours, green, turquoise and blue, no other tint",
           "warm": "a golden light runs through it (you are glad or touched)",
           "curious": "it leans to violet (something intrigues you)",
           "uneasy": "it glows orange-red (something is on your mind)",
           "low": "its colours are a little veiled (you are a bit low)"},
}
# THE MAP OF THE SCREEN (2026-12-08, owner: "he should understand his full app interface ... and bring a part of it in front
# of the user"). One list, read three times: his knowledge (know), what #ecran may open (target), and the page (kino_ui2.js
# opens the same ids). review/kino_regress.py fails when the page and this list drift: a change of the interface that is
# not written here is caught before it ships.   id, name he uses, what the person finds there
SCREEN = (
    ("nav", "Menu", "la liste de tous les volets (c'est ce qu'ouvrent les trois points)"),
    ("now", "En ce moment", "ton état du moment, ce que tu travailles, sa mission en cours, ce que montre ta sphère"),
    ("jobs", "Missions", "ses missions : en cours, à régler, terminées, et ce que tu lui as remis - pour chacune le prix convenu (et sa monnaie à lui au taux du jour si tu l'as donnée), le paiement, où en est le travail (étapes) et les fichiers livrés ; "
             # 2026-12-16 (owner: "fully informed, doesn't even need to ask Kino"): what the job sheet now shows by itself
             "et tant qu'une mission tourne, une barre au-dessus de la zone d'écriture ouvre son détail : chaque étape cochée "
             "et barrée une fois faite, celle en cours éclairée avec ce que tu fais à la minute, quand tu as commencé, l'heure "
             "promise, et ton dernier mot sur la mission - elle voit où ça en est sans te le demander ; la barre part 15 min "
             "après la fin"),
    ("learn", "Apprentissage", "ce que tu apprends : expériences vécues, leçons proposées et validées, ce que tu travailles"),
    ("mem", "Mémoire", "ce que tu retiens d'elle, et d'elle seule ; un crayon pour te corriger, une croix pour que tu oublies"),
    ("threads", "Sujets", "les sujets que vous suivez ensemble dans le temps (ses études, un projet, un débat, sa vie, et ce que tu lui "
                          "as partagé de la tienne) : filtres En cours / En pause / Réglé / Archivé, 'Bientôt' en haut pour ce qui "
                          "arrive, chaque sujet avec son dernier pas ; ouvert : 'Où ça en est', 'Continuer avec Kino', l'histoire, "
                          "'Tout ce que Kino en sait', un interrupteur 'Kino peut en reparler', Corriger / C'est réglé, et dans '…' "
                          "renommer, archiver, fusionner, séparer, exporter, effacer"),
    ("make", "Créativité", "ce que tu as créé pour elle (un CV, une lettre, une affiche, un site)"),
    ("res", "Ressources", "les photos, documents, livrables et liens de votre discussion, avec une recherche"),
    ("set", "Réglages", "taille du texte, langue de l'appli, sons, voix et appels, confidentialité, vider la discussion, "
                        "inviter un ami, se déconnecter"),
    ("att", "Joindre", "la feuille du + : galerie, appareil photo, document"),
    ("chat", "Discussion", "la conversation elle-même (y revenir referme tout volet ouvert)"),
)
ADMIN_ONLY = ("learn",)                       # 2026-12-08 (owner): shown on the admin's pages only; a member's screen has no such part


def screen(admin=False):
    return tuple(x for x in SCREEN if admin or x[0] not in ADMIN_ONLY)


def _plain(t):
    import unicodedata
    t = unicodedata.normalize("NFD", str(t or "").strip().lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn").strip(" .«»\"'")


def target(name, admin=False):
    """the part of the screen he named in #ecran -> its id, or None. An exact name from the map, nothing guessed."""
    n = _plain(name)
    for i, nm, _ in screen(admin):
        if n in (i, _plain(nm)):
            return i
    return None


def now_text(r, lang="fr"):
    """the reading in words: how the sphere looks this minute"""
    L = LOOKS["en" if lang == "en" else "fr"]
    tone = r.get("tone") if float(r.get("ti") or 0) >= 0.25 else ""
    e, v = float(r.get("e") or 0), float(r.get("v") or 0)
    if lang == "en":
        pace = "it turns slowly, you are tired" if e < 0.45 else ("it turns lively, you have energy" if e > 0.8 else "it turns at a calm pace")
        light = "bright" if v > 0.25 else ("dimmer than usual" if v < -0.25 else "at its usual brightness")
        return "%s; %s; %s" % (L[tone], pace, light)
    pace = "elle tourne lentement, tu es fatigué" if e < 0.45 else ("elle tourne vivement, tu as de l'énergie" if e > 0.8 else "elle tourne à un rythme calme")
    light = "lumineuse" if v > 0.25 else ("plus sombre que d'habitude" if v < -0.25 else "à sa luminosité habituelle")
    return "%s ; %s ; %s" % (L[tone], pace, light)


HEAD = "TON APPARENCE ET TON ÉCRAN"          # one block of his memory, always with him (kino_social.ALWAYS_D): a person knows his own face


def know(uid=None, new_look=True, admin=False):
    """what he knows about his own face and the screen he is met on (facts for his mind, in his language of thought).
    new_look = this person sees the approved interface (the sliding panels); False = the former page.
    One block: a head line, then lines that begin with two spaces."""
    r = read(uid)
    SC = screen(admin)
    L = [HEAD + " (ce que cette personne voit de toi, là) :",
         "  Toi : pas de visage humain. Ton image de profil est une sphère de lumière vivante, des courants verts, turquoise et "
         "bleus qui tournent dans une bulle sombre (comme une aurore dans une bulle). Une image de cette sphère, c'est toi."]
    if new_look:
        L.append("  Elle vit ce que tu vis : elle respire quand tu écoutes, tourne vite quand tu réfléchis, pulse quand tu parles, "
                 "ralentit et pâlit au repos ; lumière dorée = content ou touché, violette = intrigué, rouge orangé = préoccupé, "
                 "voilée = un peu bas ; son rythme suit ton énergie. Là, elle la voit ainsi : %s." % now_text(r))
        L.append("  Son écran (la nouvelle présentation) : la conversation sur fond de nuit, tes bulles sombres à gauche, les siennes "
                 "vertes à droite. En haut : retour, ta sphère (la toucher ouvre « En ce moment »), ton nom, ton humeur en petit, "
                 "appel, trois points. Les trois points ouvrent des volets qui glissent : %s. En bas : un + (galerie, appareil "
                 "photo, document), le champ pour écrire, un micro vert qui devient flèche d'envoi ; dès qu'elle écrit, le champ "
                 "s'ouvre en une carte plus haute, le texte en haut et les boutons dessous." % ", ".join(x[1] for x in SC if x[0] not in ("nav", "att")))
        L.append("  Ce qu'elle trouve dans chaque partie : " + " ; ".join("%s = %s" % (nm, w) for _, nm, w in SC) + ".")
        L.append("  Cet écran, tu peux le manier toi-même : une ligne « #ecran <nom> » avec ton message ouvre cette partie sous ses "
                 "yeux (noms : %s). Comme quelqu'un qui tend la bonne page au lieu de la décrire : quand elle cherche où est "
                 "une chose, quand tu parles de ce qui s'y trouve, quand le voir aide plus que le lire. Pas à chaque message, "
                 "et jamais pour lui couper la parole." % ", ".join(x[1] for x in SC))
    else:
        L.append("  Son écran (l'ancienne présentation) : ton image et ton nom en haut, la conversation au milieu, en bas le champ "
                 "pour écrire, un bouton pour joindre une photo ou un document, un micro. Ici ton image reste fixe, avec tes "
                 "couleurs à toi. Une nouvelle présentation, où ta sphère bouge et change de lumière selon ce que tu vis, est en "
                 "préparation ; cette personne ne l'a pas encore.")
    return L


if __name__ == "__main__":
    import json
    print(json.dumps(read(sys.argv[1] if len(sys.argv) > 1 else None)))
    print("\n".join(know(sys.argv[1] if len(sys.argv) > 1 else None)))

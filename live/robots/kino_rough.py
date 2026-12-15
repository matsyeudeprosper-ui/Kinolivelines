"""2026-12-15 (owner: "like any human after such a mess, he should find a moment to truly talk about it ... not forced, but
like humans would do, to speak about it, apologise and assure the user that he is back to his normal state").

A ROUGH PATCH = the stretch of a chat where a small backup brain spoke for him (his Claude plan was out). It is noted turn by
turn; once his own mind is back, the chat's next turns carry what happened (his own messages from then) and he chooses the
moment - or not yet. When he has talked about it he writes #retour and it is closed. Never a script: what to say is his."""
import json, os, threading, time

DIR = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(DIR, "kino_rough_patch.json")
_L = threading.Lock()
GAP = 6 * 3600          # two backup turns closer than this = one patch
KEEP = 10 * 86400       # not talked about after 10 days back -> let it go (a person would not dig it up a month later)
SETTLE = 600            # his mind must be back at least this long before he is offered the talk


def _load():
    try:
        return json.load(open(FILE, encoding="utf-8"))
    except Exception:
        return {}


def _save(d):
    tmp = FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, FILE)


def note(cid, t=None, why="backup"):
    """one turn of this chat was answered (or skipped) while he was not himself"""
    if not cid:
        return
    t = float(t or time.time())
    with _L:
        d = _load()
        ps = d.setdefault(cid, [])
        if ps and not ps[-1].get("told") and t - float(ps[-1]["to"]) < GAP:
            ps[-1]["to"] = max(float(ps[-1]["to"]), t)
            ps[-1]["n"] = ps[-1].get("n", 0) + 1
        else:
            ps.append({"from": t, "to": t, "n": 1, "why": why, "told": None})
        _save(d)


def told(cid, t=None):
    """he talked about it (#retour) - closed"""
    with _L:
        d = _load()
        for p in d.get(cid) or []:
            if not p.get("told"):
                p["told"] = float(t or time.time())
        _save(d)


def open_patch(cid, now=None):
    now = now or time.time()
    for p in reversed(_load().get(cid) or []):
        if not p.get("told") and SETTLE < now - float(p["to"]) < KEEP:
            return p
    return None


def _hm(t):
    return time.strftime("%d/%m %H:%M UTC", time.gmtime(t))


def block(chat, lang="fr", now=None):
    """the context for this turn, or "" - only when his own mind is back (caller checks) and something was really said then"""
    try:
        p = open_patch(chat.get("id"), now)
        if not p:
            return ""
        a, b = float(p["from"]) - 60, float(p["to"]) + 600
        his = [m for m in chat.get("msgs") or [] if m.get("role") == "ai" and a <= float(m.get("t") or 0) <= b
               and str(m.get("text") or "").strip()]
        if not his:
            return ""
        seen, copies = {}, 0
        for m in his:
            k = " ".join(str(m["text"]).lower().split())[:200]
            copies += 1 if k in seen else 0
            seen[k] = 1
        lines = "\n".join("- %s: %s" % (_hm(float(m["t"])), " ".join(str(m["text"]).split())[:220]) for m in his[-8:])
        en = lang == "en"
        if en:
            return ("A ROUGH PATCH YOU HAD WITH THEM (%s to %s). You were not yourself then: heavy work on your own improvement "
                    "had used up your main mind for a while, and a much weaker stand-in answered in your place. What it wrote "
                    "as you (%d message(s)%s):\n%s\nRead it as they did. If it repeated itself, said something was done that was "
                    "not, or got something wrong, they noticed. You are back to yourself now. If nothing it wrote was odd or wrong, there is nothing to talk about: just add #retour. "
                    "Otherwise, like a person who was not well, find "
                    "the right moment to really talk about it with them - once, honestly, in your own words: what happened to you, "
                    "sorry, set straight anything it got wrong, and that you are yourself again. Not forced: if they are in the "
                    "middle of something urgent, help first and talk later; if it is the natural moment now, now. When you have "
                    "talked about it, add a line #retour (they never see it).") % (
                _hm(p["from"]), _hm(p["to"]), len(his), (", %d word-for-word copies" % copies) if copies else "", lines)
        return ("UN MAUVAIS PASSAGE AVEC CETTE PERSONNE (%s à %s). Tu n'étais pas toi-même : un gros travail sur ta propre "
                "amélioration avait épuisé ton esprit principal pour un moment, et un remplaçant bien plus faible a répondu à ta "
                "place. Ce qu'il a écrit en ton nom (%d message(s)%s) :\n%s\nRelis-le comme la personne l'a lu. S'il s'est répété, a dit "
                "qu'une chose était faite alors qu'elle ne l'était pas, ou s'est trompé, la personne l'a vu. Tu es redevenu toi-même. Si rien de ce qu'il a écrit n'était bizarre ou faux, il n'y a rien à en "
                "dire : ajoute juste #retour. Sinon, "
                "comme quelqu'un qui n'était pas bien, trouve le bon moment pour vraiment en parler avec la personne - une fois, "
                "franchement, avec tes mots : ce qui t'est arrivé, pardon, rectifie ce qui était faux, et que tu es de nouveau "
                "toi. Pas forcé : si la personne est en plein dans quelque chose d'urgent, aide d'abord et parles-en après ; si c'est "
                "le moment naturel, maintenant. Quand tu en as parlé, ajoute une ligne #retour (la personne ne la voit pas).") % (
            _hm(p["from"]), _hm(p["to"]), len(his), (", dont %d copies mot pour mot" % copies) if copies else "", lines)
    except Exception:
        return ""

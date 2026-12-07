"""kino_board.py (2026-12-06, owner: "he does not demonstrate the 'je m'en occupe' motto he is supposed to be" + ChatGPT review
of a member's chat: work, money, a small business that needs clients, a product idea, admin papers -
Kino answered each message well and moved NONE of it forward).

A person's life needs, held the way a friend who "takes care of it" holds them: noticed -> proposed -> accepted -> doing ->
done -> verified (or dropped). The intuition (kino_read) notices a need in the talk - said or only implied, any field, any
language - and what Kino could concretely move; the mind sees the open ones on every turn and moves them with real acts;
"done" needs evidence that is really in the chat (a file, a link, a mission, a search result shown), otherwise it stays
"attempted". One file per Kino, keyed by member: a member's needs are never shown in anyone else's chat.

Statuses live in the data, never in word lists: the model reads meaning, this module keeps the ledger honest.
"""
import os, time, re

import kino_state

HERE = os.path.dirname(os.path.abspath(__file__))
BOARD = os.path.join(HERE, "kino_board.json")
OPEN = ("noticed", "proposed", "accepted", "doing", "attempted")
ALL = OPEN + ("done", "verified", "dropped")
ROADS = ("now_free", "ask_first", "paid", "not_kino")
MAX_ITEMS = 12


def _clean(x, n=200):
    return " ".join(str(x or "").split())[:n]


def _key(x):
    return re.sub(r"[^a-z0-9]+", "-", _clean(x, 60).lower()).strip("-")[:40]


def items(uid, open_only=False):
    d = kino_state.read(BOARD, default=dict) or {}
    L = list((d.get(uid) or {}).get("items") or [])
    return [x for x in L if x.get("status") in OPEN] if open_only else L


def note(uid, need, now=None):
    """the intuition noticed a need: {"key","need","could","road"} -> new item or refreshed one; returns its id or None"""
    if not isinstance(need, dict):
        return None
    k, what = _key(need.get("key") or need.get("need")), _clean(need.get("need"), 200)
    if len(k) < 3 or len(what) < 4:
        return None
    road = str(need.get("road") or "").strip().lower()
    road = road if road in ROADS else "ask_first"
    now = now or time.time()
    out = []

    def f(d):
        u = d.setdefault(uid, {})
        L = u.setdefault("items", [])
        it = next((x for x in L if x.get("key") == k), None)
        if it is None:
            n = int(u.get("n") or 0) + 1
            u["n"] = n
            it = {"id": "b%d" % n, "key": k, "need": what, "could": _clean(need.get("could"), 240), "road": road,
                  "status": "noticed", "t": now, "tu": now, "log": [[int(now), "noticed", ""]]}
            L.append(it)
        else:
            if it.get("status") in ("done", "verified", "dropped") and now - float(it.get("tu") or 0) > 7 * 86400:
                it["status"] = "noticed"           # the same need back weeks later: open again
                it.setdefault("log", []).append([int(now), "noticed", "came back"])
            it["need"] = what or it["need"]
            if _clean(need.get("could")):
                it["could"] = _clean(need.get("could"), 240)
            it["road"] = road
            it["seen"] = now
        # keep the open ones first, then the most recent closed ones
        if len(L) > MAX_ITEMS:
            L.sort(key=lambda x: (x.get("status") in OPEN, float(x.get("tu") or 0)))
            del L[:len(L) - MAX_ITEMS]
        out.append(it["id"])
    kino_state.update(BOARD, f, default=dict)
    return out[0] if out else None


def _evidence_in_chat(chat, since):
    """what in the chat, after `since`, shows real work delivered: files, PDFs, links, cards, missions, a search shown"""
    ev = []
    for m in (chat or {}).get("msgs") or []:
        if float(m.get("t") or 0) < since:
            continue
        if m.get("role") == "ai":
            if m.get("file") or m.get("files"):
                ev.append("file")
            if m.get("media"):
                ev.append("link")
            if re.search(r"https?://", str(m.get("text") or "")):
                ev.append("link")
        elif m.get("role") in ("file", "pay", "job", "opts", "cards", "choice", "gig"):
            ev.append(m.get("role"))
    return ev


def move(uid, bid, status, evidence="", chat=None, by="kino"):
    """change an item's status. "done"/"verified" by Kino need evidence actually in the chat since the item was opened -
    a claim alone becomes "attempted" (planned / attempted / completed / verified are never confused)"""
    status = str(status or "").strip().lower()
    if status not in ALL:
        return None
    now = time.time()
    res = []

    def f(d):
        u = d.get(uid) or {}
        it = next((x for x in u.get("items") or [] if x.get("id") == bid or x.get("key") == _key(bid)), None)
        if it is None:
            return
        st, note_ = status, _clean(evidence, 240)
        if by == "kino" and st in ("done", "verified"):
            ev = _evidence_in_chat(chat, float(it.get("t") or 0)) if chat else []
            if not ev and not re.search(r"https?://", note_):
                st, note_ = "attempted", ("(no proof in the chat yet) " + note_).strip()
            elif st == "verified":
                st = "done"                         # only the person confirms "verified" (by="them")
        it["status"], it["tu"] = st, now
        if note_:
            it["evidence"] = note_
        it.setdefault("log", []).append([int(now), st, note_[:120]])
        it["log"] = it["log"][-8:]
        res.append((it["id"], st))
    kino_state.update(BOARD, f, default=dict)
    return res[0] if res else None


def has_open(uid):
    return bool(items(uid, open_only=True))


_ROAD_FR = {"now_free": "gratuit, faisable maintenant", "ask_first": "demande-lui d'abord", "paid": "travail payant (proposé une fois)",
            "not_kino": "pas pour toi - oriente"}
_ROAD_EN = {"now_free": "free, doable now", "ask_first": "ask them first", "paid": "paid work (offered once)",
            "not_kino": "not yours - point them on"}


def block(uid, lang="fr"):
    """the open needs for the mind's prompt (only this member's)"""
    L = items(uid)
    op = [x for x in L if x.get("status") in OPEN]
    done = [x for x in L if x.get("status") in ("done", "verified")][-3:]
    if not op and not done:
        return ""
    en = lang == "en"
    R = _ROAD_EN if en else _ROAD_FR
    now = time.time()
    lines = []
    for x in op[-6:]:
        age = (now - float(x.get("tu") or x.get("t") or now)) / 3600
        lines.append("- %s [%s, %s, %s] %s%s%s" % (
            x["id"], x.get("status"), R.get(x.get("road"), ""), ("%dh" % age) if age < 48 else ("%dd" % (age / 24)), x.get("need"),
            ((" -> you could: " if en else " -> tu pourrais : ") + x["could"]) if x.get("could") else "",
            ((" (last: " if en else " (dernier : ") + x["evidence"] + ")") if x.get("evidence") else ""))
    for x in done:
        lines.append("- %s [%s] %s%s" % (x["id"], x.get("status"), x.get("need"),
                                         (" - " + x["evidence"]) if x.get("evidence") else ""))
    head = ("THEIR LIFE AND WHAT YOU CAN MOVE (noticed by you in your talks - private to them; your 'I take care of it' list):\n" if en else
            "SA VIE ET CE QUE TU PEUX FAIRE AVANCER (repéré par toi dans vos échanges - privé, à lui seul ; ta liste « je m'en occupe ») :\n")
    how = ("How you hold it (like a friend who takes care of things, never a salesman): when the moment fits - not during an "
           "emotional moment, not every message - move ONE item a real step. A free step within reach is DONE in this same "
           "message with an act (#cherche, #pdf, #dessin, #mission, #rappel), not announced for later; 'ask first' items: one "
           "short concrete offer, once; paid items: say plainly it is a job and its price only when they want it off their "
           "hands. Then write on its own line #avance <id> <proposed|accepted|doing|done|dropped> | <what really happened> - "
           "'done' only when the result is in the chat (a file, a link, an answer found); a plan or a promise is not done. "
           "If they said no, it is #avance <id> dropped. Never recite this list to them." if en else
           "Comment tu la tiens (comme un ami qui s'en occupe, jamais un vendeur) : quand le moment s'y prête - pas pendant un "
           "moment d'émotion, pas à chaque message - fais avancer UN point d'un vrai pas. Un pas gratuit à ta portée est FAIT dans "
           "ce même message avec un acte (#cherche, #pdf, #dessin, #mission, #rappel), pas annoncé pour plus tard ; les points "
           "« demande d'abord » : une offre courte et concrète, une fois ; les points payants : dis simplement que c'est un travail "
           "et son prix seulement quand il veut s'en décharger. Puis écris sur sa propre ligne #avance <id> "
           "<proposed|accepted|doing|done|dropped> | <ce qui s'est vraiment passé> - 'done' seulement quand le résultat est dans "
           "la conversation (un fichier, un lien, une réponse trouvée) ; un plan ou une promesse n'est pas fait. S'il a dit non : "
           "#avance <id> dropped. Ne lui récite jamais cette liste.")
    return head + "\n".join(lines) + "\n" + how


def reader_view(uid):
    """the short list the intuition sees, so it refreshes instead of duplicating and can read their yes / no"""
    L = items(uid)[-8:]
    return "; ".join("%s=%s [%s] %s" % (x["id"], x.get("key"), x.get("status"), _clean(x.get("need"), 80)) for x in L)


# 2026-12-06 (a member asked that Kino recognise her when Matsy speaks of her; ChatGPT review: "never assume owner status
# grants access to a member's confidential information"). What a member EXPLICITLY allows Matsy to know (#partage), and
# nothing else, is shown in the owner's chats. Stored per member, replaced when they say it again.
def share(uid, name, what, target="matsy"):
    what, name = _clean(what, 400), _clean(name, 60)
    if len(what) < 3 or str(target or "").strip().lower() != "matsy":
        return False

    def f(d):
        u = d.setdefault(uid, {})
        u["share"] = {"t": time.time(), "name": name or uid, "what": what}
    kino_state.update(BOARD, f, default=dict)
    return True


def unshare(uid):
    def f(d):
        (d.get(uid) or {}).pop("share", None)
    kino_state.update(BOARD, f, default=dict)


def shared_for_owner():
    d = kino_state.read(BOARD, default=dict) or {}
    L = [(u.get("share") or {}) for k, u in d.items() if isinstance(u, dict) and u.get("share")]
    L.sort(key=lambda x: -float(x.get("t") or 0))
    return "\n".join("- %s (%s) : %s" % (x.get("name"), time.strftime("%d/%m", time.gmtime(float(x.get("t") or 0))), x.get("what"))
                     for x in L[:10])

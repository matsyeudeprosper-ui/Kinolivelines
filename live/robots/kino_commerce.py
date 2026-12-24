"""kino_commerce.py (2026-12-22 night, owner: "commercial conversation, persuasion, conversion and negotiation must become core
intelligence capabilities of Kino ... integrate and develop the existing modules into a complete commercial intelligence system
rather than creating another disconnected engine").

ONE commercial mind over the books that already exist. It owns no price, deal, offer version or payment - kino_catalogue
(services, reference prices), kino_economy (cost + floor of an honest price), kino_register (deals, versioned offers, written
yes, payment links), kino_brokerage (provider deals, fees on written terms) keep those. What it adds is what was nowhere
(audit 12-22): the SALE as one person lives it, across chat, email, Telegram, social and matchmaking -
    stage        cold | curious | interested | negotiating | ready | customer | declined   (his reading, never words)
    needs, motives, budget, preferences, objections (open / answered, how), what was already offered, concessions given,
    satisfaction after delivery, the next appropriate action
so he never restarts the same conversation, never repeats a refused offer, and sees his price room (floor and margin from
kino_economy) BEFORE he moves on price.

  note(key, channel, who, text)   every channel records the exchange (cheap, no model)
  read_round()                    one model call reads a few changed conversations and updates their sale (class "work")
  block(key)                      the sale + price room + playbook + lessons, for the reply prompt of every channel
  may_sell(key)                   False after a clear no (until THEY reopen) - follow-ups and offers skip that person
  room(service, eur)              floor, margin and the largest honest concession for a catalogue service
  funnel()                        conversation -> quote -> agreement -> payment -> repeat, profit, satisfaction (facts)
  learn()                         from real outcomes (won / lost / declined) a few lessons, kept with their evidence

Held by code: margin floor before any concession (room + the price gates of register/brokerage), no selling after a no, keys
of test accounts stay in test calls. How he listens, proposes, negotiates and closes is HIS judgement, guided by principles
(PLAYBOOK) - never a script, never a word list.
"""
import json, os, re, sys, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "kino_commerce.json")
LOG = os.path.join(HERE, "kino_commerce.log")
CALLS_LOG = os.path.join(HERE, "kino_commerce_calls.log")      # robot_warm class "work": a real person's sale
STAGES = ("cold", "curious", "interested", "negotiating", "ready", "customer", "declined")
READ_BATCH = 4                 # conversations read per model call
CALLS_PER_DAY = 80
LINES_KEPT = 14
LIST_MAX = 8
LESSON_MIN_OUTCOMES = 3
_LK = threading.Lock()
if os.path.basename(str((sys.argv or [""])[0])).startswith("test_"):   # a test process never touches the live sale records
    import tempfile                                                       # (12-22: test_fb's synthetic posts reached them)
    _T = tempfile.mkdtemp(prefix="kc_test_")
    STORE, LOG = os.path.join(_T, "kino_commerce.json"), os.path.join(_T, "kino_commerce.log")


def _st():
    import kino_state as KS
    return KS


def _fix(d):
    d = d if isinstance(d, dict) else {}
    for k in ("people", "aliases", "calls", "packs_used"):
        if not isinstance(d.get(k), dict):
            d[k] = {}
    for k in ("lessons", "outcomes"):
        if not isinstance(d.get(k), list):
            d[k] = []
    return d


def load(path=None):
    p = path or STORE
    if path is None:
        try:
            return _fix(_st().read(STORE, default=dict) or {})
        except Exception:
            pass
    try:
        return _fix(json.load(open(p, encoding="utf-8")))
    except Exception:
        return _fix({})


def _mut(fn, path=None):
    """the live store through kino_state (one lock for every process); a test path is a plain file under a local lock"""
    if path is None:
        out = []
        _st().update(STORE, lambda d: out.append(fn(_fix(d))), default=dict)
        return out[0] if out else None
    with _LK:
        d = load(path)
        r = fn(d)
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        for i in range(20):                 # Windows refuses the swap while another thread reads the file - retry briefly
            try:
                os.replace(path + ".tmp", path)
                break
            except PermissionError:
                time.sleep(0.02)
        return r


def _log(s):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()), s))
    except Exception:
        pass


def _day(now):
    return time.strftime("%Y-%m-%d", time.gmtime(now))


# ------------------------------------------------------------------------------------------------ who is the person
def key_of(kind, ident):
    """one key per person and channel: mail:<address>, chat:<uid>, tg:<id>, wa:<id>, lead:<url>, fb:<entry>"""
    ident = str(ident or "").strip()
    if not ident:
        return ""
    if kind == "mail":
        import email.utils
        ident = email.utils.parseaddr(ident)[1].lower() or ident.lower()
    return "%s:%s" % (kind, ident)


def resolve(key, path=None, d=None):
    d = d or load(path)
    seen = 0
    while key in d["aliases"] and seen < 5:
        key, seen = d["aliases"][key], seen + 1
    return key


def link(a, b, path=None):
    """the same person on two channels (an email they gave in chat, a lead who wrote by email): b's sale joins a's"""
    if not a or not b or a == b:
        return

    def f(d):
        ra, rb = resolve(a, d=d), resolve(b, d=d)
        if ra == rb:
            return
        pa, pb = d["people"].get(ra), d["people"].pop(rb, None)
        if pb:
            if not pa:
                d["people"][ra] = pb
            else:
                pa["lines"] = sorted((pa.get("lines") or []) + (pb.get("lines") or []), key=lambda x: x.get("t", 0))[-LINES_KEPT:]
                for k in ("objections", "offers", "concessions", "preferences", "motives"):
                    pa[k] = ((pa.get(k) or []) + (pb.get(k) or []))[-LIST_MAX:]
                pa["channels"] = sorted(set((pa.get("channels") or []) + (pb.get("channels") or [])))
                for k in ("first_kino", "replied_t", "first"):
                    v = [float(x[k]) for x in (pa, pb) if x.get(k)]
                    if v:
                        pa[k] = min(v)
                pa["seq"] = int(pa.get("seq") or 0) + int(pb.get("seq") or 0) + 1
                fk = pa.get("first_kino")
                if fk and not pa.get("replied_t"):         # they may have answered him on the other channel
                    pa["replied_t"] = min([x["t"] for x in pa["lines"] if x.get("who") == "them" and x["t"] >= fk] or [0]) or None
                pa["dirty"] = True
        if d["packs_used"].get(rb):                 # 12-23 (owner pt 1): a verified merge keeps the person's pack credits
            d["packs_used"].setdefault(ra, []).extend(d["packs_used"].pop(rb))
        d["aliases"][rb] = ra
    _mut(f, path)


# 2026-12-23 (owner pt 4: "connect cross-channel identity resolution to verified real-world identity events"): the channel
# names the other modules use -> this book's keys. Only proven events call this: someone signed in through their OWN personal
# chat link, a payment whose reference matched a deal / card, never a guess from a name.
_CH = {"fb": "fb", "mailto": "mail", "mail": "mail", "email": "mail", "telegram": "tg", "tg": "tg", "whatsapp": "wa",
       "wa": "wa", "chat": "chat", "kinochat": "chat", "lead": "lead", "bluesky": "bsky"}


def key_from(channel_key):
    """'mailto:a@b' / 'telegram:12' / 'fb:<entry>' -> this book's key, or ''"""
    kind, _, ident = str(channel_key or "").partition(":")
    k = _CH.get(kind.strip().lower())
    return key_of(k, ident) if k and ident.strip() else ""


def link_verified(a, b, why, path=None):
    """two channel keys proven to be one person (why = the event) -> joined, logged; never raises"""
    try:
        ka, kb = key_from(a), key_from(b)
        if not ka or not kb or ka == kb:
            return False
        link(ka, kb, path=path)
        _log("LINK %s <- %s (%s)" % (ka[:60], kb[:60], str(why)[:80]))
        return True
    except Exception as e:
        _log("LINK failed %s: %s" % (why, str(e)[:100]))
        return False


def note_payer(customer, payer, ref, path=None, now=None):
    """12-23 (owner pt 3): someone else paid this customer's invoice - kept on the customer as who paid, NOT a merge (a parent,
    a friend, a company can pay; payer and customer stay two people unless the person proves it on their own channel)"""
    if not customer or not payer or customer == payer:
        return

    def f(d):
        p = d["people"].setdefault(resolve(customer, d=d), {"stage": "cold", "lines": [], "channels": []})
        L = p.setdefault("payers", [])
        if not any(x.get("ref") == str(ref)[:80] for x in L):
            L.append({"payer": str(payer)[:120], "ref": str(ref)[:80], "t": now or time.time()})
            del L[:-LIST_MAX]
    try:
        _mut(f, path)
        _log("PAYER %s paid for %s (%s) - not merged" % (payer, customer, ref))
    except Exception:
        pass


def _is_test(key):
    try:
        ident = key.split(":", 1)[1]
        KS = _st()
        return bool(KS.is_test_uid(ident) or KS.is_test_uid(ident.split("@")[0]))
    except Exception:
        return False


# ------------------------------------------------------------------------------------------------ recording
def note(key, channel, who, text, t=None, path=None, ref=""):
    """one line of a commercial conversation (who = "them" | "kino"); the sale is re-read at the next round"""
    text = " ".join(str(text or "").split())
    if not key or not text:
        return
    t = float(t or time.time())

    def f(d):
        k = resolve(key, d=d)
        p = d["people"].setdefault(k, {"stage": "cold", "first": t, "channels": [], "lines": []})
        if any(x.get("t") == int(t) and x.get("who") == who and x.get("text") == text[:600] for x in p.get("lines") or []):
            return                                 # the same line seen again (a channel re-reads its history)
        if who == "them" and ref and any(x.get("who") == "them" and x.get("ref") == str(ref)[:120] and x.get("text") == text[:600]
                                         for x in p.get("lines") or []):
            return                                 # 12-24: their same post at the same place, noted again - not a new line
        p["lines"] = (p.get("lines") or [])[-(LINES_KEPT - 1):] + [{"t": int(t), "ch": channel, "who": who, "text": text[:600],
                                                                    "ref": str(ref)[:120]}]
        if channel not in (p.get("channels") or []):
            p["channels"] = (p.get("channels") or []) + [channel]
        p["last"] = t
        if who == "them":
            p["last_them"] = t
            if p.get("first_kino") and t >= float(p["first_kino"]) and not p.get("replied_t"):
                p["replied_t"] = t                     # 12-23 review: they answered HIM (their original request is not a reply)
        else:
            p["first_kino"] = min(float(p.get("first_kino") or t), t)
        p["seq"] = int(p.get("seq") or 0) + 1          # 12-23 review: a line that lands while a read is running keeps it dirty
        p["dirty"] = True
    try:
        _mut(f, path)
    except Exception as e:
        _log("note failed %s: %s" % (key, str(e)[:120]))


def get(key, path=None):
    d = load(path)
    return d["people"].get(resolve(key, d=d))


def may_sell(key, path=None):
    """(ok, why) - after a clear no he does not sell to them again unless THEY reopen it (owner: no repeated pressure after
    refusal); a person with no record may be approached under the usual outreach rules"""
    p = get(key, path) or {}
    if p.get("stage") == "declined":
        return False, "they said no on %s (%s) - nothing more is offered unless they reopen it" % (
            time.strftime("%d/%m", time.gmtime(float(p.get("stage_t") or 0))), str(p.get("declined_why") or "")[:120])
    return True, ""


# ------------------------------------------------------------------------------------------------ reading the sale
READ_SYS = (
    "You read the state of a SALE between Kino (an AI who sells digital services and connects customers with verified "
    "providers) and one person, across every channel they used. For each ITEM you get what is already on record and the "
    "latest lines. Judge from the MEANING of what was said, in any language. Do not invent anything not said.\n"
    "Return the whole updated record per item:\n"
    "stage: cold (no interest shown) | curious (asking, exploring) | interested (wants it, needs details) | negotiating "
    "(discussing price, scope, time or terms) | ready (says yes / asks how to pay / to start) | customer (agreed or paid) | "
    "declined (a clear no, or asked not to be contacted). A later message can move the stage back or reopen a declined one.\n"
    "stage_why: one short line.\n"
    "need: what they actually want done, their words summarised (<=160 chars).\n"
    "motives: why it matters to them (outcome, worry, deadline, money, image...) - list, short.\n"
    "budget: {\"amount\": number|null, \"currency\": \"\", \"said\": \"what they said about money, or empty\"}.\n"
    "preferences: how they want it (style, language, channel, timing, payment) - list, short.\n"
    "objections: list of {\"what\": the concern in a few words, \"kind\": price|trust|timing|need|competitor|existing_supplier|"
    "authority|other, \"status\": open|answered, \"how\": how Kino answered it, if he did}. Keep earlier ones.\n"
    "offers: list of what Kino ALREADY proposed {\"what\": \"\", \"eur\": number|null, \"currency\": \"\", \"answer\": "
    "pending|accepted|refused|countered}. Keep earlier ones.\n"
    "concessions: list of what Kino already gave or traded (discount, extra, longer time, payment terms) - short.\n"
    "satisfaction: after work was delivered, -1 unhappy | 0 neutral | 1 happy | null not known.\n"
    "declined_why: when declined, why in a few words, else empty.\n"
    "next: {\"action\": the ONE next appropriate step for Kino (or \"wait for them\"), \"in_days\": number, \"why\": short}.\n"
    "services: catalogue keys that fit their need, from the CATALOGUE list given (may be empty).\n"
    "Answer ONLY a JSON array: [{\"i\":1,\"stage\":\"\",\"stage_why\":\"\",\"need\":\"\",\"motives\":[],\"budget\":{},"
    "\"preferences\":[],\"objections\":[],\"offers\":[],\"concessions\":[],\"satisfaction\":null,\"declined_why\":\"\","
    "\"next\":{},\"services\":[]}]")


def _ask(system, user, model="sonnet", key=""):
    import robot_warm as W
    try:                            # a test account's sale is a test call (kino_state.test_uid_of reads the job)
        W._TL.job = key.split(":", 1)[1] if _is_test(key) else ""
    except Exception:
        pass
    raw = W.ask_text(system, user, model=model, timeout=150, log=CALLS_LOG, warm=False) or ""
    i = raw.find("[")
    try:
        return json.JSONDecoder().raw_decode(raw[i:])[0] if i >= 0 else None
    except Exception:
        return None


def _catalogue_line():
    try:
        import kino_catalogue as KC
        return "; ".join("%s=%s" % (x["key"], str(x.get("name") or x.get("scope") or "")[:50]) for x in KC.live())[:2500]
    except Exception:
        return ""


def _record_view(p):
    keep = ("stage", "need", "motives", "budget", "preferences", "objections", "offers", "concessions", "satisfaction",
            "declined_why", "next", "services")
    return {k: p.get(k) for k in keep if p.get(k) not in (None, "", [], {})}


def _clean_list(v, n=LIST_MAX):
    return [x for x in (v or []) if x not in (None, "", {}, [])][-n:] if isinstance(v, list) else []


def read_round(now=None, brain=None, path=None, limit=READ_BATCH * 2):
    """the changed conversations are read (a few per call) and their sale updated -> number read"""
    now = now or time.time()
    d = load(path)
    if int((d["calls"] or {}).get(_day(now)) or 0) >= CALLS_PER_DAY:
        return 0
    todo = sorted([(k, p) for k, p in d["people"].items() if p.get("dirty") and p.get("lines")],
                  key=lambda kp: -float(kp[1].get("last_them") or kp[1].get("last") or 0))[:limit]
    seen = {k: int(p.get("seq") or 0) for k, p in todo}    # what this read saw
    if not todo:
        return 0
    cat, n = _catalogue_line(), 0
    for b in range(0, len(todo), READ_BATCH):
        part = todo[b:b + READ_BATCH]
        U = ["CATALOGUE (key=service): " + cat]
        for i, (k, p) in enumerate(part, 1):
            facts = ""
            if k.startswith("mail:"):
                try:
                    facts = __import__("kino_register").state_for(k[5:])[:700]
                except Exception:
                    facts = ""
            U.append("ITEM %d (%s)\nON RECORD: %s\n%s\nLATEST LINES:\n%s" % (
                i, k.split(":", 1)[0], json.dumps(_record_view(p), ensure_ascii=False)[:2500], facts,
                "\n".join("[%s %s %s] %s" % (time.strftime("%d/%m %H:%M", time.gmtime(x["t"])), x.get("ch"),
                                             "THEM" if x.get("who") == "them" else "KINO", x["text"]) for x in p["lines"][-10:])))
        res = (brain or (lambda s, u: _ask(s, u, key=part[0][0])))(READ_SYS, "\n\n".join(U))
        if res is None:
            _log("READ waits: no answer for %d conversation(s) (quota or model) - next round" % len(part))
            break
        got = {int(x["i"]): x for x in res if isinstance(x, dict) and str(x.get("i", "")).isdigit()}

        def f(dd, part=part, got=got):
            dd["calls"][_day(now)] = int(dd["calls"].get(_day(now)) or 0) + 1
            dd["calls"] = {k_: v_ for k_, v_ in dd["calls"].items() if k_ >= _day(now - 7 * 86400)}
            for i, (k, _p) in enumerate(part, 1):
                v = got.get(i)
                p = dd["people"].get(resolve(k, d=dd))         # merged meanwhile (link) -> the person it joined
                if not p or not isinstance(v, dict):
                    continue
                st = v.get("stage") if v.get("stage") in STAGES else p.get("stage") or "cold"
                if st != p.get("stage"):
                    p["path"] = (p.get("path") or [])[-20:] + [[int(now), p.get("stage"), st, str(v.get("stage_why") or "")[:160]]]
                    p["stage_t"] = now
                    if st in ("customer", "declined"):
                        dd["outcomes"] = dd["outcomes"][-200:] + [{"t": now, "key": k, "stage": st, "used": False}]
                p["stage"] = st
                p["stage_why"] = str(v.get("stage_why") or "")[:200]
                p["need"] = str(v.get("need") or p.get("need") or "")[:200]
                for f_ in ("motives", "preferences", "concessions", "services"):
                    p[f_] = [str(x)[:120] for x in _clean_list(v.get(f_))]
                p["objections"] = [x for x in _clean_list(v.get("objections")) if isinstance(x, dict)]
                p["offers"] = [x for x in _clean_list(v.get("offers")) if isinstance(x, dict)]
                p["budget"] = v.get("budget") if isinstance(v.get("budget"), dict) else p.get("budget") or {}
                if v.get("satisfaction") in (-1, 0, 1):
                    p["satisfaction"] = v["satisfaction"]
                    p["satisfaction_t"] = now
                p["declined_why"] = str(v.get("declined_why") or "")[:160] if st == "declined" else ""
                nx = v.get("next") if isinstance(v.get("next"), dict) else {}
                p["next"] = {"action": str(nx.get("action") or "")[:200], "why": str(nx.get("why") or "")[:160],
                             "due": now + 86400 * max(0.0, min(60.0, float(nx.get("in_days") or 0)))}
                p["read_t"] = now
                p["dirty"] = int(p.get("seq") or 0) != seen.get(k, -1) or resolve(k, d=dd) != k   # new lines meanwhile: read again
        _mut(f, path)
        n += len(got)
        _log("READ %s" % ", ".join("%s->%s" % (k[:40], (got.get(i) or {}).get("stage")) for i, (k, _p) in enumerate(part, 1)))
    return n


# ------------------------------------------------------------------------------------------------ price room
def room(service=None, eur=None, third_eur=0.0, uid=None):
    """the price room of one catalogue service (or a price he has in mind): reference, floor of an honest price (kino_economy:
    work, revisions, contingency, money to others, payment fee, tax, minimum profit), margin at that price and the largest
    concession that keeps the floor. Fails closed: None."""
    try:
        import kino_catalogue as KC
        import kino_economy as KE
        s = KC.get(service) if service else None
        ref = float(eur if eur is not None else (s or {}).get("eur") or 0)
        if not ref > 0:
            return None
        ok, floor, b = KE.check_quote_full(ref, third_eur, uid=uid, kind=(s or {}).get("key"))
        if floor is None:
            return None
        return {"service": (s or {}).get("key") or "", "ref_eur": ref, "floor_eur": float(floor), "ok": bool(ok),
                "margin_eur": round(ref - float(floor), 2), "max_concession_eur": round(max(0.0, ref - float(floor)), 2),
                "unit": (s or {}).get("unit") or "one"}
    except Exception:
        return None


# ------------------------------------------------------------------------------------------------ the offer book
# 2026-12-22 (owner: persistent offers, package balances, payment tracking). Offers live where they are made - a price card
# in Kino Chat (kino_earnings invoices, kind chatjob) or a deal with its agreed fee (kino_brokerage) - and are read from
# there for one person across their channels; only pack credits USED are kept here (bought = paid pack cards).
EARN = os.path.join(HERE, "kino_earnings.json")
if os.path.basename(str((sys.argv or [""])[0])).startswith("test_"):
    EARN = os.path.join(_T, "kino_earnings.json")              # a test reads only its own synthetic cards
PACK_SIZE = {"match_pack_3": 3}
PAID = ("paid", "verified")


def _keys(key, d):
    k = resolve(key, d=d)
    return [k] + [a for a in d["aliases"] if resolve(a, d=d) == k]


def _ids(keys):
    """every identifier of the person: the keys and what follows kind: (a chat uid, an address)"""
    out = set(keys)
    for k in keys:
        if ":" in k:
            out.add(k.split(":", 1)[1])
    return out


def _invoices(earn=None):
    try:
        if earn is None:
            try:
                E = _st().read(EARN, default=dict) or {}
            except Exception:
                E = json.load(open(EARN, encoding="utf-8"))
        else:
            E = json.load(open(earn, encoding="utf-8"))
        return [i for i in E.get("invoices") or [] if isinstance(i, dict) and i.get("kind") == "chatjob"]
    except Exception:
        return []


def _deals(deals=None):
    try:
        import kino_brokerage as KB
        return list(KB.load(deals)["deals"].values())
    except Exception:
        return []


def _ref_eur(service):
    try:
        import kino_catalogue as KC
        s = KC.get(service) if service else None
        return float(s["eur"]) if s else None
    except Exception:
        return None


def offers_of(key, path=None, earn=None, deals=None):
    """[{src, ref, service, what, eur, cur, status, basis, saving, t}] - every offer made to this person, newest last"""
    d = load(path)
    ids = _ids(_keys(key, d))
    out = []
    for i in _invoices(earn):
        if str(i.get("uid") or "") in ids:
            ref = _ref_eur(i.get("service"))
            out.append({"src": "chat card", "ref": i.get("ref"), "service": i.get("service") or "", "what": str(i.get("what") or "")[:90],
                        "eur": i.get("usd"), "cur": i.get("cur") or "EUR", "status": i.get("status") or "waiting", "t": i.get("t") or 0,
                        "discount_pct": round(100 * (ref - float(i["usd"])) / ref) if ref and i.get("usd") and float(i["usd"]) < ref else 0})
    for x in _deals(deals):
        if str(x.get("buyer") or "") in ids:
            S = x.get("steps") or {}
            fa, ng = S.get("fee_agreed") or {}, S.get("negotiated") or {}
            sav = None
            try:
                sav = round(float(ng["before"]) - float(ng["after"]), 2) if ng else None
            except Exception:
                pass
            out.append({"src": "deal", "ref": x["id"], "service": x.get("method"), "what": str(x.get("need") or x.get("lead") or "")[:90],
                        "eur": fa.get("amount"), "cur": fa.get("currency") or "EUR", "basis": fa.get("basis"),
                        "status": ("settled" if S.get("settlements") else "result verified" if "result_verified" in S else x.get("status")),
                        "saving": sav, "t": x.get("opened") or 0})
    return sorted(out, key=lambda o: float(o.get("t") or 0))


# 2026-12-23 (owner pt 1): a credit is RESERVED when a deal is agreed on their pack, CONSUMED once the result is verified,
# RELEASED when the deal fails or is cancelled. One entry per deal (calling twice changes nothing); the balance is checked
# and the credit taken in the same locked write, so two deals can never both take the last credit.
PACK_LIVE = ("reserved", "used")


def _pack_state(e):
    return e.get("state") or "used"          # entries written before 12-23 were taken at once = used


def _bought(ids, earn=None):
    return sum(PACK_SIZE[i.get("service")] for i in _invoices(earn)
               if str(i.get("uid") or "") in ids and i.get("service") in PACK_SIZE and i.get("status") in PAID)


def _pack_rows(d, key):
    k = resolve(key, d=d)
    rows = []
    for kk in _keys(key, d):                 # every key of the person, in case an old entry stayed under an alias
        rows += d["packs_used"].get(kk) or []
    return k, rows


def packs(key, path=None, earn=None):
    """{bought, reserved, used, left} pack credits of this person (bought = PAID pack cards)"""
    d = load(path)
    _k, rows = _pack_rows(d, key)
    bought = _bought(_ids(_keys(key, d)), earn)
    res = sum(1 for e in rows if _pack_state(e) == "reserved")
    used = sum(1 for e in rows if _pack_state(e) == "used")
    return {"bought": bought, "reserved": res, "used": used, "left": max(0, bought - res - used)}


def pack_reserve(key, deal, what="", path=None, earn=None, now=None):
    """hold one credit for this deal -> "" or why refused (no credit left = a new agreement, never a debt). Idempotent."""
    if not key or not deal:
        return "a pack credit needs the person and the deal"
    deal = str(deal)[:60]
    d0 = load(path)
    bought = _bought(_ids(_keys(key, d0)), earn)   # read before the lock (no other store is read while it is held)

    def f(d):
        k, rows = _pack_rows(d, key)
        for e in rows:
            if e.get("deal") == deal and _pack_state(e) in PACK_LIVE:
                return ""                                     # already held / used for this deal
        live = sum(1 for e in rows if _pack_state(e) in PACK_LIVE)
        if bought - live < 1:
            return "no pack credit left for %s - agree a new fee or a new pack with them first" % key
        d["packs_used"].setdefault(k, []).append({"deal": deal, "what": str(what)[:160], "state": "reserved",
                                                  "t": now or time.time()})
        return "+"
    r = _mut(f, path)
    if r == "+":
        _log("PACK reserved %s deal=%s" % (key, deal))
        return ""
    return r or ""


def _pack_move(deal, frm, to, why="", path=None, now=None):
    deal = str(deal or "")[:60]

    def f(d):
        for rows in d["packs_used"].values():
            for e in rows:
                if e.get("deal") == deal and _pack_state(e) == frm:
                    e["state"], e[to + "_t"] = to, now or time.time()
                    if why:
                        e["why"] = str(why)[:160]
                    return True
        return False
    ok = bool(deal) and _mut(f, path)
    if ok:
        _log("PACK %s deal=%s %s" % (to, deal, str(why)[:80]))
    return ok


def pack_consume(deal, path=None, now=None):
    """the verified result uses the held credit (once)"""
    return _pack_move(deal, "reserved", "used", path=path, now=now)


def pack_release(deal, why="", path=None, now=None):
    """the deal failed / was cancelled before a verified result: the held credit goes back (once). A used one stays used."""
    return _pack_move(deal, "reserved", "released", why, path=path, now=now)


def pack_use(key, deal="", what="", path=None, earn=None, now=None):
    """kept for older callers: = pack_reserve"""
    return pack_reserve(key, deal or ("x%d" % int((now or time.time()) * 1000)), what, path, earn, now)


def offers_line(key, path=None, earn=None, deals=None):
    os_ = offers_of(key, path, earn, deals)[-6:]
    pk = packs(key, path, earn)
    L = []
    if os_:
        L.append("YOUR OFFERS AND PRICES on record (keep to them; a price already agreed never moves without their yes): " + "; ".join(
            "%s %s%s%s -> %s%s" % (o["src"], ("%s %s" % (o["eur"], o["cur"])) if o.get("eur") not in (None, "") else "no fee yet",
                                   (" [" + o["basis"] + "]") if o.get("basis") else "",
                                   (" (-%d%% vs catalogue)" % o["discount_pct"]) if o.get("discount_pct") else "",
                                   o["status"], (", saved them %s %s" % (o["saving"], o["cur"])) if o.get("saving") else "")
            for o in os_))
    if pk["bought"]:
        L.append("their pack: %d introductions bought, %d used, %d held for a deal in progress, %d left (a deal on their "
                 "pack: fee_agreed basis pack_credit; the credit is used only once the result is verified)"
                 % (pk["bought"], pk["used"], pk["reserved"], pk["left"]))
    return L


# ------------------------------------------------------------------------------------------------ what he sees
PLAYBOOK = (
    "HOW YOU SELL (principles, your judgement - never a script): "
    "LISTEN FIRST (consultative, SPIN): understand their situation, the real problem, what it costs them and what solving it "
    "would change - a few focused questions, never an interrogation; say their need back in their words before proposing. "
    "VALUE: propose what fits THEIR outcome, with real proof only (your portfolio, a preview, a sample, verified provider "
    "facts) - never an invented testimonial, number or result. "
    "OBJECTIONS: welcome them; find the real concern behind (price? trust? timing? an existing supplier?), answer it with "
    "facts, then check it is answered. "
    "NEGOTIATE ON INTERESTS, NOT POSITIONS (principled negotiation): look for options that serve both (smaller scope, a "
    "first step, a different timing or payment split where supported, a bundle with a provider that adds real value), use "
    "fair standards (your catalogue, what the work really costs), and know your walk-away - your floor. Trade, never just "
    "give: a lower price comes with a smaller scope or a change they accept; each concession smaller than the last; never "
    "below the floor; a discount is real against the price you actually quoted. Prices already agreed, and what a provider "
    "is owed, never move without their yes. "
    "SELL RESULTS, NOT SEARCHES (matchmaking): the first talk is free; charge for what they can see - a confirmed provider, "
    "prices compared, a discount you negotiated, a booking made - agreed BEFORE you start (amount, who pays, when: on the "
    "verified result, upfront, from their pack, or paid by the provider under written terms). "
    "CLOSE NATURALLY: when they are ready, sum up what they get, the price, the time and the next step, and ask once. "
    "Before that, every reply to someone still deciding leaves ONE concrete small next step with a time (what they send, "
    "what you show by when) - not a vague 'tell me'. When they ask how to pay, give the real way (your payment link once "
    "scope and price are agreed in writing) - not 'it should appear'. "
    "TERMS ARE REAL: never invent a guarantee, refund rule, replacement window or free extra that is not in your terms; "
    "if something is not settled, say you will check and come back. "
    "A NO IS RESPECTED: thank them, leave the door open, no more selling unless they come back. "
    "AFTER: deliver, check they are happy, ask before using their work as an example, and offer the next useful thing "
    "only when it genuinely helps. "
    "NEVER: false urgency or scarcity, invented reviews or 'was' prices, pressure after a no, playing on distress or "
    "fear, hidden fees. "
    "CULTURES: follow their language and their pace - some want the relationship before business, some want the price "
    "first, some expect to bargain; read them, do not assume.")

STAGE_HINT = {
    "cold": "nothing shown yet - be useful first; a question about their situation beats an offer.",
    "curious": "they are exploring - understand the need and why it matters before proposing.",
    "interested": "they want it - make it concrete: what they get, a real example, the price, the time, and one next step with a date.",
    "negotiating": "find the interest behind the position; trade scope/time/terms within your room; check the floor first.",
    "ready": "make it easy: the clear summary and the way to pay or start - no new topics.",
    "customer": "deliver what was agreed, check they are happy; repeat business comes from that, not from pitching.",
    "declined": "they said no - respect it; no offer unless they reopen.",
}


# 2026-12-23 (owner pt 6: "when a customer is ready, Kino must provide a concrete, executable next step and never invent
# payment conditions or guarantees"): the ONLY ways a sale really closes today, per channel - the tools he actually has
CLOSE_WAYS = {
    "chat": "in Kino Chat: the price card '#prix <eur> | <what, scope agreed> | type <service>' - they pay it by card "
            "(Whop) in the chat; the work starts when the payment is confirmed",
    "email": "by email: the job's written offer -> their written yes (accept) -> 'paylink' gives the card link for exactly "
             "that price (Whop), or for matchmaking: deal fee_agreed -> fee_link",
    "facebook": "from Facebook: say it is settled in a private place - their own Kino Chat link (once they answered you) "
                "where the price card is made; never a price or link in a first public word",
    "other": "on Telegram, WhatsApp, Bluesky or elsewhere: their own Kino Chat link, where the price card is made and paid",
    "matchmaking": "matchmaking: deal fee_agreed (amount, currency, basis) -> on_result: fee_link only after result_verified; "
                   "upfront: fee_link now; pack_credit: no payment, one credit used; provider_pays: nothing asked from them",
}
CLOSE_RULE = ("THE NEXT STEP YOU GIVE must be one of these real ways, with what happens right after it and when. A payment "
              "way, refund rule, guarantee, discount or deadline that is not here or in your terms does not exist: say you "
              "will check and come back, never improvise one.")


def close_ways(p, has_deal=False):
    """the executable ways for this person's channels (facts, not wording)"""
    ch = {str(c).lower() for c in (p.get("channels") or [])}
    W = [CLOSE_WAYS[k] for k in ("chat", "email", "facebook") if k in ch or (k == "facebook" and "fb" in ch)]
    if has_deal:
        W.append(CLOSE_WAYS["matchmaking"])
    if ch - {"chat", "email", "facebook", "fb"}:
        W.append(CLOSE_WAYS["other"])
    return W or [CLOSE_WAYS["other"]]


def block(key, path=None, now=None, playbook=True):
    """the sale with this person, for any channel's reply prompt - facts and his own past moves, never a sentence for them"""
    now = now or time.time()
    d = load(path)
    p = d["people"].get(resolve(key, d=d))
    L = []
    if p:
        L.append("stage: %s (%s)%s" % (p.get("stage") or "cold", p.get("stage_why") or "-",
                                       "; channels: " + ", ".join(p.get("channels") or []) if p.get("channels") else ""))
        if p.get("need"):
            L.append("their need: " + p["need"])
        if p.get("motives"):
            L.append("why it matters to them: " + "; ".join(p["motives"]))
        bd = p.get("budget") or {}
        if bd.get("amount") or bd.get("said"):
            L.append("budget: %s %s %s" % (bd.get("amount") or "", bd.get("currency") or "", ("(" + str(bd.get("said"))[:120] + ")") if bd.get("said") else ""))
        if p.get("preferences"):
            L.append("their preferences: " + "; ".join(p["preferences"]))
        if p.get("objections"):
            L.append("concerns raised: " + "; ".join("%s [%s, %s%s]" % (o.get("what"), o.get("kind"), o.get("status"),
                                                                         (": " + str(o.get("how"))[:80]) if o.get("how") else "")
                                                     for o in p["objections"]))
        if p.get("offers"):
            L.append("you ALREADY offered: " + "; ".join("%s%s -> %s" % (o.get("what"), (" %s %s" % (o.get("eur"), o.get("currency") or "EUR")) if o.get("eur") else "",
                                                                       o.get("answer") or "pending") for o in p["offers"])
                     + " (do not repeat a refused offer; build on what they said)")
        if p.get("concessions"):
            L.append("concessions already given: " + "; ".join(p["concessions"]))
        if p.get("satisfaction") in (-1, 0, 1):
            L.append("their satisfaction after delivery: " + {-1: "unhappy", 0: "neutral", 1: "happy"}[p["satisfaction"]])
        nx = p.get("next") or {}
        if nx.get("action"):
            L.append("your next step (as you judged it): %s - %s" % (nx["action"], nx.get("why") or ""))
        if p.get("stage") == "declined":
            L.append("THEY SAID NO (%s): no offer, no follow-up selling - only if THEY reopen it" % (p.get("declined_why") or ""))
        try:
            L.extend(offers_line(key, path))
        except Exception:
            pass
        svc = list(p.get("services") or [])[:3]
        if any(o["src"] == "deal" for o in offers_of(key, path)):
            svc += [s for s in ("match_intro", "find_local_provider") if s not in svc]
        rooms = [r for r in (room(s) for s in svc) if r]
        if rooms:
            L.append("PRICE ROOM (before any concession): " + "; ".join(
                "%s ref %.0f EUR, floor %.0f EUR, room %.0f EUR" % (r["service"], r["ref_eur"], r["floor_eur"], r["max_concession_eur"])
                for r in rooms))
        L.append("hint for this stage: " + STAGE_HINT.get(p.get("stage") or "cold", ""))
        if (p.get("stage") or "cold") in ("interested", "negotiating", "ready"):
            try:
                hd = any(o["src"] == "deal" for o in offers_of(key, path))
            except Exception:
                hd = False
            L.append("HOW THIS SALE CAN CLOSE (the only real ways): " + " | ".join(close_ways(p, hd)) + ". " + CLOSE_RULE)
    les = [x for x in d["lessons"] if x.get("lesson")][-3:]
    if les:
        L.append("what your real outcomes taught you: " + " | ".join("%s (%s)" % (x["lesson"], x.get("evidence") or "") for x in les))
    if not L and not playbook:
        return ""
    head = ("THE SALE WITH THIS PERSON (one record across every channel - continue it, never restart it):\n- " + "\n- ".join(L)
            ) if L else "THE SALE WITH THIS PERSON: nothing on record yet - first contact."
    return head + ("\n" + PLAYBOOK if playbook else "")


# ------------------------------------------------------------------------------------------------ the numbers
def _replied(p):
    """they wrote after his first word (kept as replied_t; older records: read from the lines still kept)"""
    if p.get("replied_t"):
        return True
    fk = p.get("first_kino") or min([x["t"] for x in p.get("lines") or [] if x.get("who") == "kino"] or [0])
    return bool(fk) and any(x.get("who") == "them" and x["t"] >= fk for x in p.get("lines") or [])


def funnel(path=None, now=None, days=90):
    """per person, across channels (facts read from the sale records + the register's deals): conversations (they wrote back),
    quoted (an offer was made), agreed, paid, repeat, declined, profit, satisfaction"""
    now = now or time.time()
    d = load(path)
    P = [p for p in d["people"].values() if now - float(p.get("last") or 0) < days * 86400]
    conv = [p for p in P if _replied(p)]          # 12-23 review: a conversation = they answered him, not their first post
    quoted = [p for p in conv if p.get("offers")]
    agreed = [p for p in conv if p.get("stage") == "customer" or any((o.get("answer") == "accepted") for o in p.get("offers") or [])]
    sat = [p["satisfaction"] for p in P if p.get("satisfaction") in (-1, 0, 1)]
    out = {"people": len(P), "conversations": len(conv), "quoted": len(quoted), "agreed": len(agreed),
           "declined": sum(1 for p in P if p.get("stage") == "declined"),
           "by_stage": {s: sum(1 for p in P if (p.get("stage") or "cold") == s) for s in STAGES},
           "satisfaction": {"n": len(sat), "avg": round(sum(sat) / len(sat), 2) if sat else None},
           "objections": {}}
    for p in P:
        for o in p.get("objections") or []:
            k = str(o.get("kind") or "other")
            out["objections"][k] = out["objections"].get(k, 0) + 1
    paid = repeat = 0
    profit = 0.0
    try:
        import kino_register as KR
        D = KR._deals()
        by = {}
        for x in D.get("deals") or []:
            if (x.get("status") == "paid" and not str(x.get("proof") or "").startswith("whop-sandbox:")   # real money only
                    and now - float(x.get("paid_t") or 0) < days * 86400):   # 12-23 review: paid IN this period, not history
                by.setdefault(KR._deal_email(x) or x.get("name"), []).append(x)
                try:
                    profit += float((KR.deal_net(x["id"]) or {}).get("net_usd") or 0)
                except Exception:
                    pass
        paid, repeat = len(by), sum(1 for v in by.values() if len(v) >= 2)
    except Exception:
        pass
    out.update({"paid": paid, "repeat": repeat, "profit_usd": round(profit, 2)})
    out["offers"] = offer_numbers(now=now, days=days, path=path)
    r = lambda a, b: round(a / b, 3) if b else None
    out["rates"] = {"conversation_to_quote": r(len(quoted), len(conv)), "quote_to_agreement": r(len(agreed), len(quoted)),
                    "agreement_to_payment": r(paid, len(agreed)), "repeat": r(repeat, paid)}
    return out


def offer_numbers(now=None, days=90, path=None, earn=None, deals=None):
    """the offers themselves (owner 12-22 conversion analytics): price cards shown / paid, real discounts against the
    catalogue, packs sold and credits used, agreed fees by basis (provider-funded, on result), results verified, money saved
    for buyers - test accounts left out"""
    now = now or time.time()
    iv = [i for i in _invoices(earn) if now - float(i.get("t") or 0) < days * 86400 and not _is_test("chat:" + str(i.get("uid") or ""))]
    paid = [i for i in iv if i.get("status") in PAID]
    disc = []
    for i in iv:
        ref = _ref_eur(i.get("service"))
        if ref and i.get("usd"):
            disc.append(max(0.0, (ref - float(i["usd"])) / ref))
    D = [x for x in _deals(deals) if now - float(x.get("opened") or 0) < days * 86400]
    bases = {}
    sav = 0.0
    for x in D:
        S = x.get("steps") or {}
        b = (S.get("fee_agreed") or {}).get("basis")
        if b:
            bases[b] = bases.get(b, 0) + 1
        try:
            if S.get("negotiated"):
                sav += float(S["negotiated"]["before"]) - float(S["negotiated"]["after"])
        except Exception:
            pass
    PU = [e for k, v in load(path)["packs_used"].items() if not _is_test(k) for e in v]
    used = sum(1 for e in PU if _pack_state(e) == "used")
    held = sum(1 for e in PU if _pack_state(e) == "reserved")
    return {"cards_shown": len(iv), "cards_paid": len(paid), "card_pay_rate": round(len(paid) / len(iv), 3) if iv else None,
            "avg_discount_pct": round(100 * sum(disc) / len(disc), 1) if disc else None,
            "packs_sold": sum(1 for i in paid if i.get("service") in PACK_SIZE), "pack_credits_used": used,
            "pack_credits_held": held,
            "fees_agreed_by_basis": bases, "results_verified": sum(1 for x in D if "result_verified" in (x.get("steps") or {})),
            "saved_for_buyers_eur": round(sav, 2)}


# ------------------------------------------------------------------------------------------------ learning from outcomes
LEARN_SYS = (
    "You are Kino reviewing your own REAL sales outcomes (won and lost). From the records given - stage path, need, "
    "objections and how you answered them, offers and answers, concessions, satisfaction - write at most 4 short lessons "
    "that would change how you sell next time. Each lesson must rest on the records (say how many cases support it); no "
    "lesson from one case unless it is a clear mistake. Keep the honesty rules (no pressure, no false urgency). Answer ONLY "
    "a JSON array: [{\"lesson\":\"\",\"evidence\":\"n cases: ...\",\"applies_to\":\"stage or objection kind\"}]")


def learn(now=None, brain=None, path=None):
    """new outcomes since the last review -> a few lessons (kept, newest last) -> number of lessons written"""
    now = now or time.time()
    d = load(path)
    new = [o for o in d["outcomes"] if not o.get("used")]
    if len(new) < LESSON_MIN_OUTCOMES:
        return 0
    recs = []
    for o in new[-12:]:
        p = d["people"].get(o["key"]) or {}
        recs.append(json.dumps(dict(_record_view(p), outcome=o["stage"], path=p.get("path")), ensure_ascii=False)[:1500])
    res = (brain or (lambda s, u: _ask(s, u, key=new[-1]["key"])))(LEARN_SYS, "\n".join(recs))
    if not isinstance(res, list):
        return 0
    les = [{"t": now, "lesson": str(x.get("lesson") or "")[:240], "evidence": str(x.get("evidence") or "")[:120],
            "applies_to": str(x.get("applies_to") or "")[:60]} for x in res if isinstance(x, dict) and x.get("lesson")][:4]

    def f(dd):
        for o in dd["outcomes"]:
            if any(o.get("t") == n_.get("t") and o.get("key") == n_.get("key") for n_ in new):
                o["used"] = True
        dd["lessons"] = (dd["lessons"] + les)[-12:]
    _mut(f, path)
    _log("LEARN %d lessons from %d outcomes" % (len(les), len(new)))
    return len(les)


def round_(now=None):
    """one pass: read the changed sales, then learn from new outcomes (called from kino_match's loop - no restart needed)"""
    now = now or time.time()
    n = 0
    try:
        n = read_round(now)
    except Exception as e:
        _log("read_round failed: %s" % str(e)[:160])
    try:
        learn(now)
    except Exception as e:
        _log("learn failed: %s" % str(e)[:160])
    try:                         # 12-23 (owner pt 7): the worker shows it is alive - one line an hour, or when it read someone
        hb = os.path.join(os.path.dirname(LOG), ".commerce_beat")
        last = os.path.getmtime(hb) if os.path.exists(hb) else 0
        if n or now - last >= 3600:
            P = load()["people"]
            _log("ROUND read=%d people=%d to_read=%d" % (n, len(P), sum(1 for p in P.values() if p.get("dirty"))))
            open(hb, "w").close()
    except Exception:
        pass
    return n

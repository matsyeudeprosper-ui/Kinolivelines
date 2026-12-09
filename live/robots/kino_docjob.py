"""kino_docjob.py - 2026-12-09 (owner review point 6, "Kino s'en occupe"): a member asks Kino for a DOCUMENT (a letter, a
witness statement, a CV, a form to fill, an email, a summary, a contract to read...) -> Kino delivers it like a professional:

  1. brief      ONE model call reads the whole objective from the conversation: purpose, recipient, document type, every
                version asked (two asked = two), legal / format requirements, facts known, facts missing. Personal data the
                person fills by hand becomes a [placeholder]; only what truly blocks the writing is "blocking".
  2. ask once   blocking facts missing -> ONE consolidated question, once. Never a second round: after their answer the
                rest is written with placeholders.
  3. research   authoritative sources first (the existing reading-only web: kino_web); a model separates what a page really
                states (verified, with its address) from what stays uncertain.
  4. draft      ALL requested versions, each complete and usable on its own (never "copy the paragraph above", never "here is
                how you could do it"); an unverified claim is marked inline as to be checked.
  5. check      an INDEPENDENT model call (it did not write the drafts, it sees only the brief, the sources and the documents)
                lists, per version, the required elements missing and the unverified claims. The machine also checks the
                structure itself: the number of versions, nothing empty, no two versions identical. One redraft with the
                gaps; what is still missing after that is said plainly in the delivery note, never hidden.
  6. deliver    ONE message: a short note (what is verified - with sources -, what to check, what to fill in) + the
                documents, as text in the chat and/or as files (kino_docs PDF), as the brief decided.
  7. correct    a finding after delivery (a look coming back, an inner voice "I forgot...") that really changes a delivered
                document -> ONE corrected complete version, saying what changed, and aware of timing: if they may already have
                used it, it says so plainly and what to do now. Several findings close together become one message.

While a document job is open in a chat, Kino's own follow-ups about it (YOUR LOOK CAME BACK, YOUR PROMISE, INNER VOICE...)
are folded into the job instead of going out as separate fragments (absorb). Meaning is read by models only - no word lists.

Entry points (all fail soft - a broken call never breaks a chat turn):
  consider(uid, cid, text, lang)   a member message / Kino promise that may ask for a document -> starts or extends a job
  start(uid, cid, request, lang)   open (or extend) a document job directly
  review_inline(uid, cid, doc, title, kind, lang)   Kino wrote a document himself in the chat (#pdf): checked against the
                                   brief first; complete -> {"ok": True}; not -> the job redoes it, the flawed file is not made
  absorb(cid, event)               a follow-up event of his own: True = the job took it, do not send it separately
  on_member_turn(cid)              the member wrote: a job waiting for their answer goes on
  owns_mission(mid) / prompt_block(cid, lang)   for the mission desk and the reply prompt
Hooks (set by the server; tests replace them): ASK(role, system, user) -> dict, SEARCH(q) -> [{url,title,text}],
SEND(cid, text, files) -> bool (files = [{"title","kind","text"}]), CHAT(cid) -> chat dict.
"""
import json
import os
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))


def enabled():
    """2026-12-09: kino_economy_config.json "docjob": "on" turns it on (absent/other = off until a real-model test passed)"""
    try:
        return json.load(open(os.path.join(HERE, "kino_economy_config.json"), encoding="utf-8")).get("docjob") == "on"
    except Exception:
        return False
STORE = os.path.join(HERE, "kino_docjobs.json")
LOG = os.path.join(HERE, "kino_docjob.log")
LOCK = None                      # None -> kino_state.xlock("kino_docjobs") on first use; tests give their own
ASK = SEARCH = SEND = CHAT = None
KINDS = ("lettre", "cv", "doc")
OPEN = ("new", "asking", "answered", "working")
FOLLOWUPS = ("YOUR LOOK CAME BACK", "YOUR PROMISE", "INNER VOICE", "YOUR WORK CAME BACK", "YOUR FINDINGS WAITING")
KEEP_DAYS = 14                   # a delivered job can still be corrected this long
MAX_LOOPS = 3                    # new information arriving while drafting: at most this many rounds before delivery
_RUN = set()
_RUN_LK = threading.Lock()


# ---------------------------------------------------------------- store
def _lock():
    global LOCK
    if LOCK is None:
        LOCK = __import__("kino_state").xlock("kino_docjobs")
    return LOCK


def _load():
    try:
        with open(STORE, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) and isinstance(d.get("jobs"), list) else {"jobs": []}
    except Exception:
        return {"jobs": []}


def _save(d):
    tmp = STORE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, STORE)


def _mut(fn):
    with _lock():
        d = _load()
        r = fn(d)
        _save(d)
        return r


def _log(line):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%m-%d %H:%M:%S"), line))
    except Exception:
        pass


def get(jid):
    return next((j for j in _load()["jobs"] if j["id"] == jid), None)


def _set(jid, **kw):
    def f(d):
        j = next((x for x in d["jobs"] if x["id"] == jid), None)
        if j is not None:
            j.update(kw)
            j["updated"] = time.time()
        return j
    return _mut(f)


def _note(jid, kind, text):
    def f(d):
        j = next((x for x in d["jobs"] if x["id"] == jid), None)
        if j is not None:
            j.setdefault("log", []).append({"t": time.time(), "kind": kind, "text": str(text)[:400]})
            j["log"] = j["log"][-60:]
    _mut(f)


def for_chat(cid, delivered=True):
    """the newest job of this chat that is open (or delivered recently, when delivered=True) - one chat, its own jobs only"""
    now = time.time()
    J = [j for j in _load()["jobs"] if j.get("cid") == cid and (
        j.get("status") in OPEN or (delivered and j.get("status") == "delivered"
                                    and now - float(j.get("delivered_t") or 0) < KEEP_DAYS * 86400))]
    return max(J, key=lambda j: float(j.get("t") or 0)) if J else None


def owns_mission(mid):
    """True when this mission's work is a document job here - the desk must not send its own tells about it"""
    return bool(mid) and any(j.get("mid") == mid and j.get("status") != "dropped" for j in _load()["jobs"])


def _claim(jid):
    with _RUN_LK:
        if jid in _RUN:
            return False
        _RUN.add(jid)
        return True


def _release(jid):
    with _RUN_LK:
        _RUN.discard(jid)


# ---------------------------------------------------------------- hooks (defaults = the live tools)
def _ask(role, system, user):
    if ASK is not None:
        return ASK(role, system, user)
    try:
        import robot_warm as W
        models = {"route": ("haiku", "sonnet"), "absorb": ("haiku", "sonnet")}.get(role, ("sonnet", "haiku"))
        return W.ask_json(system, user, models=models, timeout=180, warm=False)
    except Exception as e:
        _log("ASK %s failed %r" % (role, e))
        return None


def _search(q):
    if SEARCH is not None:
        return SEARCH(q) or []
    try:
        import kino_web as KW
        hits = KW.search(q, n=5) or []
        out = []
        for h in hits[:5]:
            out.append({"url": h.get("url", ""), "title": h.get("title", ""), "text": h.get("snippet", "")})
        for h in out[:2]:
            try:
                h["text"] = KW.fetch(h["url"], max_chars=3500) or h["text"]
            except Exception:
                pass
        return out
    except Exception as e:
        _log("SEARCH failed %r" % e)
        return []


def _chat(cid):
    if CHAT is not None:
        return CHAT(cid) or {}
    try:
        with open(os.path.join(HERE, "chats", cid + ".json"), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _send(cid, text, files=None):
    if SEND is None:
        _log("SEND missing - nothing delivered for %s" % cid)
        return False
    try:
        return SEND(cid, text, files or []) is not False
    except Exception as e:
        _log("SEND failed %s %r" % (cid, e))
        return False


def _convo(cid, n=30, since=0.0):
    """the recent conversation as plain lines (who: text) - files shown by name only"""
    out = []
    for m in (_chat(cid).get("msgs") or [])[-n:]:
        if float(m.get("t") or 0) < since:
            continue
        r = m.get("role")
        if r in ("user", "ai") and str(m.get("text") or "").strip():
            out.append("%s: %s" % ("THEM" if r == "user" else "KINO", " ".join(str(m["text"]).split())[:900]))
        elif r == "file":
            out.append("KINO: [sent a file: %s]" % m.get("name", ""))
    return "\n".join(out)[-9000:]


def _j(x):
    return json.dumps(x, ensure_ascii=False)


# ---------------------------------------------------------------- model prompts
ROUTE_SYS = (
    "You read the end of a conversation between Kino and a person. Decide whether the person wants Kino to PRODUCE a written "
    "document for them now or soon: a letter, a statement or attestation, a CV, a filled form, an email, a contract to read "
    "and explain, a summary, a plan on paper - something they will use outside the chat. Advice or a chat answer alone is not "
    "a document. If an OPEN DOCUMENT JOB is shown, say whether this is the same document (a change, another version, an "
    "addition) - same_job true - or a different one. Answer only JSON: {\"document\": true|false, \"same_job\": true|false, "
    "\"what\": \"the document wanted, short, in their language\"}")

BRIEF_SYS = (
    "You prepare the brief for a document Kino will write for a person. Read the WHOLE objective from the conversation, not "
    "only the last message. Answer only JSON:\n"
    "{\"title\": \"short name of the document, their language\", \"doc_type\": \"...\", \"purpose\": \"what it is for\", "
    "\"recipient\": \"who will read it\", \"language\": \"language code of the document\", "
    "\"variants\": [{\"name\": \"each version they asked for - two asked = two entries; one if they asked one\", \"why\": \"...\"}], "
    "\"requirements\": [{\"text\": \"an element the document must contain or a form it must take\", \"from\": \"asked|law|format|usage\"}], "
    "\"facts\": [\"facts given by them, faithful\"], "
    "\"missing\": [{\"what\": \"...\", \"blocking\": true|false, \"placeholder\": \"[...] in the document's language\"}], "
    "\"question\": \"ONE question in their language that gathers every BLOCKING missing item at once, empty if none\", "
    "\"research\": [\"at most 3 web searches aimed at OFFICIAL / authoritative sources for the rules this document must follow, "
    "empty if none are needed\"], \"format\": \"chat|file|both\", \"file_kind\": \"lettre|cv|doc\", "
    "\"dropped\": true only if they clearly gave up on the document}\n"
    "Rules: blocking = the document cannot be written at all without it (who it is about, what happened). Personal data the "
    "person can write in by hand (birth date, address, ID number, the date) is NOT blocking - it is a placeholder. A printable "
    "or official document: format both. Never invent facts.")

RESEARCH_SYS = (
    "You read web pages found for a document's rules. Keep only what a page REALLY states, with its address; prefer official "
    "sources (government, law, the institution concerned) over blogs. What the pages do not settle stays uncertain - say so. "
    "Answer only JSON: {\"rules\": [{\"text\": \"a requirement for this document\", \"url\": \"the page stating it\", "
    "\"official\": true|false}], \"uncertain\": [\"what remains unconfirmed\"]}")

DRAFT_SYS = (
    "You write a document for a person, as a professional would deliver it. Write EVERY version listed in the brief, each "
    "COMPLETE and usable on its own: never refer to another version (\"copy the paragraph above\"), never explain how they could "
    "write it instead of writing it. Use only the facts given; missing personal data = the placeholder given. Include every "
    "requirement of the brief and of the verified rules. A claim you could not verify is marked inline, in the document's "
    "language, as to be checked. Plain text; a heading line may start with '# ' (title) or '## ' (section). If GAPS FROM THE "
    "CHECK are given, fix every one of them. Answer only JSON: {\"docs\": [{\"variant\": \"the version's name from the brief\", "
    "\"title\": \"...\", \"text\": \"the full document\"}], \"intro\": \"one or two warm, plain sentences in the person's language "
    "handing it over (no promise of more)\", \"verified\": [\"what is backed by a source, with its address\"], \"to_check\": "
    "[\"what they should confirm, e.g. whether the office wants the official form\"], \"fill_in\": [\"placeholders they must "
    "complete\"], \"labels\": {\"verified\": \"heading, their language\", \"to_check\": \"...\", \"fill_in\": \"...\"}}")

CHECK_SYS = (
    "You are an independent checker. You did not write these documents and you owe their writer nothing. You get the brief "
    "(what the person asked, the required elements), the rules found in sources, and the documents. For EACH version in the "
    "brief, check its document: is every required element there, is it complete and usable on its own (not a pointer to "
    "another text, not instructions), is any claim stated as certain without support? Answer only JSON: {\"docs\": "
    "[{\"variant\": \"...\", \"complete\": true|false, \"missing\": [\"required element missing or wrong\"], \"unverified\": "
    "[\"claim stated as fact without support\"]}]}")

ABSORB_SYS = (
    "Kino is preparing (or has delivered) a document for a person. A follow-up of his own just came up: a search result coming "
    "back, a promise reminder, a thought. Decide: is it about THIS document? does it bring new information for it? does it show "
    "the delivered document is wrong or incomplete in a way that matters? Answer only JSON: {\"about_job\": true|false, "
    "\"new_info\": true|false, \"delivered_wrong\": true|false, \"finding\": \"the new information in one sentence, empty if none\"}")

FIX_SYS = (
    "Kino delivered a document to a person; afterwards new findings came. Decide whether they REALLY change the delivered "
    "document (a missing required mention, a wrong fact) - a detail of style does not. Read the conversation since the "
    "delivery: did the person say they already sent / used it? Answer only JSON: {\"changes\": true|false, \"what_changed\": "
    "\"plain, their language\", \"affected\": [\"names of the versions that change\"], \"already_used\": \"yes|no|unknown\", "
    "\"message\": \"ONE short message in their language: what was wrong, that here is the corrected complete version; if "
    "already_used is yes, say plainly what to do now (e.g. send the corrected copy or a short complement, and whether it is "
    "serious); if unknown, ask plainly whether it was already sent and say what to do in that case. No excuses beyond one "
    "short sorry, no new promise.\"}")


# ---------------------------------------------------------------- the pipeline
def _brief(j):
    asked = j.get("question") or ""
    u = ("REQUESTS FOR THIS DOCUMENT (in order): %s\n\nCONVERSATION:\n%s\n\n%s%s" % (
        _j(j.get("requests") or []), _convo(j["cid"]),
        ("THE ONE QUESTION ALREADY ASKED (do not ask again; what is still missing becomes a placeholder): %s\n" % asked) if asked else "",
        ("NEW INFORMATION FOUND MEANWHILE: %s\n" % _j(j.get("inbox_done") or [])) if j.get("inbox_done") else ""))
    b = _ask("brief", BRIEF_SYS, u)
    if not isinstance(b, dict) or not isinstance(b.get("variants"), list) or not b["variants"]:
        return None
    b["variants"] = [v for v in b["variants"] if isinstance(v, dict) and str(v.get("name") or "").strip()][:6] or [{"name": "document"}]
    b["requirements"] = [r for r in (b.get("requirements") or []) if isinstance(r, dict) and r.get("text")][:20]
    b["missing"] = [m for m in (b.get("missing") or []) if isinstance(m, dict) and m.get("what")][:12]
    b["research"] = [str(q) for q in (b.get("research") or []) if str(q).strip()][:3]
    if b.get("format") not in ("chat", "file", "both"):
        b["format"] = "both"
    if b.get("file_kind") not in KINDS:
        b["file_kind"] = "doc"
    return b


def _research(b):
    pages, seen = [], set()
    for q in b.get("research") or []:
        for h in _search(q)[:4]:
            u = str(h.get("url") or "")
            if u and u not in seen:
                seen.add(u)
                pages.append({"url": u, "title": str(h.get("title") or "")[:160], "text": str(h.get("text") or "")[:3500]})
    if not pages:
        return {"rules": [], "uncertain": ["no source could be read for: %s" % "; ".join(b.get("research") or [])] if b.get("research") else []}
    r = _ask("research", RESEARCH_SYS, "DOCUMENT: %s (%s), for %s\n\nPAGES:\n%s" % (
        b.get("title"), b.get("purpose"), b.get("recipient"), "\n\n".join("PAGE %s (%s):\n%s" % (p["url"], p["title"], p["text"]) for p in pages[:8])))
    if not isinstance(r, dict):
        return {"rules": [], "uncertain": ["the sources could not be read just now"]}
    urls = {p["url"] for p in pages}
    rules = [x for x in (r.get("rules") or []) if isinstance(x, dict) and x.get("text") and str(x.get("url") or "") in urls]
    return {"rules": rules[:15], "uncertain": [str(x) for x in (r.get("uncertain") or [])][:8]}


def _draft(j, b, R, gaps=None, prior=None):
    u = "BRIEF:\n%s\n\nVERIFIED RULES (from sources):\n%s\n\nUNCERTAIN:\n%s\n" % (
        _j({k: b.get(k) for k in ("title", "doc_type", "purpose", "recipient", "language", "variants", "requirements", "facts", "missing")}),
        _j(R.get("rules") or []), _j(R.get("uncertain") or []))
    if prior:
        u += "\nKINO'S EARLIER TEXT (reuse what is right, complete what is not):\n%s\n" % str(prior)[:6000]
    if gaps:
        u += "\nGAPS FROM THE CHECK (fix every one):\n%s\n" % _j(gaps)
    d = _ask("draft", DRAFT_SYS, u)
    if not isinstance(d, dict) or not isinstance(d.get("docs"), list):
        return None
    d["docs"] = [x for x in d["docs"] if isinstance(x, dict) and str(x.get("text") or "").strip()]
    return d


def _structure_gaps(b, d):
    """what the machine itself can see, whatever any model says: one complete document per version asked, none empty,
    no two versions the same text"""
    names = [str(v.get("name")) for v in b["variants"]]
    docs = (d or {}).get("docs") or []
    gaps = []
    if len(docs) < len(names):
        gaps.append({"variant": "*", "missing": ["%d versions asked (%s), %d written - write every version complete" % (
            len(names), ", ".join(names), len(docs))]})
    texts = [" ".join(str(x.get("text") or "").split()) for x in docs]
    for i, t in enumerate(texts):
        if len(t) < 40:
            gaps.append({"variant": str(docs[i].get("variant") or i + 1), "missing": ["the document is empty or a stub"]})
        if t and t in texts[:i]:
            gaps.append({"variant": str(docs[i].get("variant") or i + 1), "missing": ["identical to another version - each version must be its own complete document"]})
    return gaps


def _check(b, R, d):
    """the independent look -> (gaps, verdicts). No verdict for a version = not checked = a gap (fail closed)."""
    gaps = _structure_gaps(b, d)
    r = _ask("check", CHECK_SYS, "BRIEF:\n%s\n\nRULES FROM SOURCES:\n%s\n\nDOCUMENTS:\n%s" % (
        _j({k: b.get(k) for k in ("title", "purpose", "recipient", "variants", "requirements")}), _j(R.get("rules") or []),
        "\n\n".join("=== %s ===\n%s" % (x.get("variant"), x.get("text")) for x in d.get("docs") or [])))
    V = [v for v in ((r or {}).get("docs") or []) if isinstance(v, dict)] if isinstance(r, dict) else []
    if not V:
        gaps.append({"variant": "*", "missing": ["the independent check did not answer - not verified"], "unchecked": True})
        return gaps, []
    for v in V:
        if v.get("complete") is not True or v.get("missing"):
            gaps.append({"variant": str(v.get("variant")), "missing": [str(x) for x in (v.get("missing") or ["not complete"])][:8]})
    return gaps, V


def _produce(j, b, R, prior=None):
    """draft -> independent check -> one redraft with the gaps -> check again. -> (draft, gaps, verdicts) or (None, ...)"""
    d = _draft(j, b, R, prior=prior)
    if not d:
        return None, [{"variant": "*", "missing": ["no draft"]}], []
    gaps, V = _check(b, R, d)
    _note(j["id"], "check", "first check: %s" % (_j(gaps)[:300] if gaps else "complete"))
    if gaps and not all(g.get("unchecked") for g in gaps):
        d2 = _draft(j, b, R, gaps=gaps, prior="\n\n".join(x.get("text", "") for x in d["docs"]))
        if d2:
            g2, V2 = _check(b, R, d2)
            _note(j["id"], "check", "after redraft: %s" % (_j(g2)[:300] if g2 else "complete"))
            if len(_structure_gaps(b, d2)) <= len(_structure_gaps(b, d)):
                d, gaps, V = d2, g2, V2
    if _structure_gaps(b, d):
        return None, gaps, V                          # never deliver fewer versions than asked, or an empty one
    return d, gaps, V


def _compose(b, R, d, gaps, V):
    lab = d.get("labels") if isinstance(d.get("labels"), dict) else {}
    fr = str(b.get("language") or "fr").lower().startswith("fr")
    L = {"verified": lab.get("verified") or ("Vérifié" if fr else "Verified"),
         "to_check": lab.get("to_check") or ("À vérifier" if fr else "To check"),
         "fill_in": lab.get("fill_in") or ("À compléter" if fr else "To fill in")}
    to_check = [str(x) for x in d.get("to_check") or []]
    for v in V:                                       # what the independent check still found unsupported is said, not hidden
        to_check += [str(x) for x in v.get("unverified") or []]
    for g in gaps:
        if not g.get("unchecked"):
            to_check += ["%s: %s" % (g.get("variant"), x) for x in g.get("missing") or []]
    if any(g.get("unchecked") for g in gaps):
        to_check.append("relecture indépendante pas faite" if fr else "independent review could not run")
    verified = [str(x) for x in d.get("verified") or []] or ["%s (%s)" % (r["text"], r["url"]) for r in R.get("rules") or []][:5]
    parts = [str(d.get("intro") or "").strip()]
    if b["format"] != "file":
        for x in d["docs"]:
            parts.append("— %s —\n%s" % (x.get("variant") or x.get("title"), x["text"].strip()))
    for k, items in (("verified", verified), ("to_check", to_check), ("fill_in", d.get("fill_in") or [])):
        seen, uniq = set(), []
        for it in items:
            if it and it not in seen:
                seen.add(it)
                uniq.append(it)
        if uniq:
            parts.append("%s :\n%s" % (L[k], "\n".join("▸ " + it for it in uniq[:8])) if fr else
                         "%s:\n%s" % (L[k], "\n".join("▸ " + it for it in uniq[:8])))
    files = [] if b["format"] == "chat" else [
        {"title": str(x.get("title") or x.get("variant") or b.get("title") or "Document")[:80], "kind": b["file_kind"], "text": x["text"]}
        for x in d["docs"]]
    return "\n\n".join(p for p in parts if p), files


def _take_inbox(jid):
    def f(d):
        j = next((x for x in d["jobs"] if x["id"] == jid), None)
        if j is None:
            return []
        new = j.get("inbox") or []
        j["inbox"] = []
        j["inbox_done"] = (j.get("inbox_done") or []) + new
        return new
    return _mut(f)


def advance(jid):
    """run the job as far as it can go now: brief -> (one question) -> research -> draft + check -> ONE delivery.
    One runner per job; what arrives meanwhile waits in its inbox and is read before the delivery."""
    if not _claim(jid):
        return {"status": "busy"}
    try:
        for _ in range(MAX_LOOPS):
            j = get(jid)
            if not j or j.get("status") not in ("new", "answered", "working"):
                return {"status": (j or {}).get("status")}
            _take_inbox(jid)
            j = get(jid)
            b = _brief(j)
            if not b:
                _set(jid, status="working", stuck="brief unavailable")
                _note(jid, "stuck", "brief: no model answer")
                return {"status": "stuck"}
            if b.get("dropped"):
                _set(jid, status="dropped", brief=b)
                return {"status": "dropped"}
            blocking = [m for m in b["missing"] if m.get("blocking")]
            if blocking and not j.get("question") and str(b.get("question") or "").strip():
                q = str(b["question"]).strip()
                _set(jid, status="asking", brief=b, question=q, asked_t=time.time())
                _note(jid, "ask", q)
                _send(j["cid"], q)
                return {"status": "asking", "question": q}
            _set(jid, status="working", brief=b)
            R = j.get("research") or _research(b)
            _set(jid, research=R)
            d, gaps, V = _produce(j, b, R, prior=j.get("inline"))
            if (get(jid) or {}).get("inbox"):
                _note(jid, "loop", "new information arrived while drafting - one more round before delivering")
                continue
            if not d:
                _set(jid, status="working", stuck="could not produce every version complete", gaps=gaps)
                _note(jid, "stuck", _j(gaps)[:300])
                return {"status": "stuck", "gaps": gaps}
            text, files = _compose(b, R, d, gaps, V)
            ok = _send(j["cid"], text, files)
            ver = {"t": time.time(), "docs": d["docs"], "gaps": gaps, "text": text, "files": [f["title"] for f in files]}
            _set(jid, status="delivered" if ok else "working", delivered_t=time.time() if ok else None,
                 versions=(j.get("versions") or []) + [ver], gaps=gaps)
            _note(jid, "delivered" if ok else "send_failed", "%d docs, %d gaps" % (len(d["docs"]), len(gaps)))
            return {"status": "delivered" if ok else "send_failed", "text": text, "files": files, "gaps": gaps}
        return {"status": "working"}
    finally:
        _release(jid)


def _new_job(uid, cid, request, lang, mid="", inline=None):
    jid = "d%x" % int(time.time() * 1000)

    def f(d):
        d["jobs"].append({"id": jid, "uid": uid, "cid": cid, "mid": mid, "lang": lang, "t": time.time(), "status": "new",
                          "requests": [str(request)[:1500]], "inbox": [], "log": [], **({"inline": str(inline)[:8000]} if inline else {})})
        d["jobs"] = d["jobs"][-400:]
    _mut(f)
    _log("NEW %s %s %s" % (jid, cid, str(request)[:120]))
    return jid


def _run(jid, sync):
    if sync:
        return advance(jid)
    threading.Thread(target=advance, args=(jid,), daemon=True).start()
    return {"status": "started"}


def start(uid, cid, request, lang="fr", mid="", sync=False, inline=None):
    """open a document job, or add this request to the open one of the chat (another version, a change) -> {"jid", ...}"""
    j = for_chat(cid, delivered=False)
    if j:
        def f(d):
            x = next((y for y in d["jobs"] if y["id"] == j["id"]), None)
            if x is not None:
                x.setdefault("requests", []).append(str(request)[:1500])
                if x.get("status") == "asking":
                    x["status"] = "answered"
        _mut(f)
        r = _run(j["id"], sync)
        return dict(r, jid=j["id"], joined=True)
    jid = _new_job(uid, cid, request, lang, mid, inline)
    return dict(_run(jid, sync), jid=jid)


def consider(uid, cid, text, lang="fr", sync=False):
    """a member message (or a promise Kino made) that may ask for a document -> starts / extends a job when a model says it
    is one. -> {"jid"...} or None. Call it only where a request is plausible (the read says 'act', a promise of work)."""
    if not enabled() and not globals().get("_TEST_ON"):
        return None
    j = for_chat(cid)
    r = _ask("route", ROUTE_SYS, "OPEN DOCUMENT JOB: %s\n\nCONVERSATION:\n%s\n\nLATEST: %s" % (
        _j({"title": (j.get("brief") or {}).get("title"), "requests": j.get("requests"), "status": j.get("status")}) if j else "none",
        _convo(cid, n=14), str(text)[:1500]))
    if not isinstance(r, dict) or r.get("document") is not True:
        return None
    if j and j.get("status") == "delivered" and r.get("same_job") is True:
        return reopen(j["id"], text, sync=sync)
    return start(uid, cid, r.get("what") or text, lang, sync=sync)


def reopen(jid, request, sync=False):
    """a delivered document, and they ask for more of it (another version, a change): the job runs again with every request
    and the delivered text as its starting point - the new delivery is the whole set, complete"""
    def f(d):
        x = next((y for y in d["jobs"] if y["id"] == jid), None)
        if x is None:
            return False
        last = (x.get("versions") or [{}])[-1]
        x.setdefault("requests", []).append(str(request)[:1500])
        x["inline"] = "\n\n".join("=== %s ===\n%s" % (y.get("variant"), y.get("text")) for y in last.get("docs") or [])[:8000]
        x["status"], x["question"] = "working", x.get("question") or "asked before"
        return True
    if not _mut(f):
        return None
    return dict(_run(jid, sync), jid=jid, reopened=True)


def review_inline(uid, cid, doc, title="", kind="doc", lang="fr", sync=True):
    """Kino wrote a document himself in the chat (#pdf). Before its file is made: brief + independent check. Complete ->
    {"ok": True} (the normal PDF goes). Not complete -> a job takes it over with his text as the first draft; the caller does
    NOT make the flawed file - the job delivers the complete version(s) in one message."""
    if not enabled() and not globals().get("_TEST_ON"):
        return {"ok": None, "why": "off"}
    tmp = {"id": "inline", "cid": cid, "requests": [title or "document"]}
    b = _brief(tmp)
    if not b:
        return {"ok": True, "why": "no brief - not blocked"}
    d = {"docs": [{"variant": str(b["variants"][0].get("name")), "title": title, "text": str(doc)}]}
    if len(b["variants"]) > 1:
        gaps = _structure_gaps(b, d)
    else:
        gaps, _ = _check(b, {"rules": [], "uncertain": []}, d)
        gaps = [g for g in gaps if not g.get("unchecked")]
    if not gaps:
        return {"ok": True}
    _log("INLINE_GAPS %s %s" % (cid, _j(gaps)[:300]))
    r = start(uid, cid, "%s (Kino's own draft was incomplete: %s)" % (title or "document", _j(gaps)[:400]), lang, sync=sync, inline=doc)
    return dict(r, ok=False, gaps=gaps)


def absorb(cid, event):
    """one of his own follow-ups (a look back, a promise reminder, an inner voice). While a document job is open in this chat
    and the follow-up is about it, the job takes it: True = do not send it as its own message. A follow-up that shows a
    DELIVERED document is wrong becomes one corrected version. Anything else -> False (the turn goes as usual)."""
    if not enabled() and not globals().get("_TEST_ON"):
        return False
    ev = str(event or "")
    if not ev.startswith(FOLLOWUPS):
        return False
    j = for_chat(cid)
    if not j:
        return False
    r = _ask("absorb", ABSORB_SYS, "DOCUMENT: %s\nSTATUS: %s\nREQUESTS: %s\n\nTHE FOLLOW-UP:\n%s" % (
        (j.get("brief") or {}).get("title") or "", j.get("status"), _j(j.get("requests") or []), ev[:5000]))
    if not isinstance(r, dict) or r.get("about_job") is not True:
        return False
    finding = str(r.get("finding") or "").strip()
    if j["status"] == "delivered":
        if r.get("delivered_wrong") is True or (r.get("new_info") is True and finding):
            correct(j["id"], [{"t": time.time(), "text": finding or ev[:600]}])
        _log("ABSORB %s %s delivered -> %s" % (cid, j["id"], "correction" if finding else "nothing new"))
        return True                                    # a reminder of a promise already kept: nothing goes out
    if r.get("new_info") is True and finding:
        _mut(lambda d: [x.setdefault("inbox", []).append({"t": time.time(), "text": finding}) for x in d["jobs"] if x["id"] == j["id"]])
    _log("ABSORB %s %s %s" % (cid, j["id"], finding[:120] or "no new info"))
    if j["status"] in ("new", "working", "answered"):
        _run(j["id"], sync=False)
    return True                                        # asking: they owe the answer - no nudge from his side either


def on_member_turn(cid, sync=False):
    """the member wrote. A job waiting for their answer goes on (their reply is read in the next brief; what is still missing
    becomes a placeholder - the question is never asked twice)."""
    if not enabled() and not globals().get("_TEST_ON"):
        return None
    j = for_chat(cid, delivered=False)
    if not j or j.get("status") != "asking":
        return None
    last_user = max([float(m.get("t") or 0) for m in (_chat(cid).get("msgs") or []) if m.get("role") == "user"] or [0])
    if last_user <= float(j.get("asked_t") or 0):
        return None
    _set(j["id"], status="answered")
    return _run(j["id"], sync)


def correct(jid, findings, sync=False):
    """after delivery: findings that really change a delivered document -> ONE corrected complete version, aware they may
    already have used it. Findings arriving while it is prepared join the same message."""
    _mut(lambda d: [x.setdefault("fixes", []).extend(findings) for x in d["jobs"] if x["id"] == jid])
    if not sync:
        threading.Thread(target=_correct, args=(jid,), daemon=True).start()
        return {"status": "correcting", "jid": jid}
    return dict(_correct(jid), jid=jid)


def _correct(jid):
    if not _claim(jid):
        return {"status": "busy"}                      # the runner re-reads 'fixes' before it sends
    try:
        for _ in range(MAX_LOOPS):
            j = get(jid)
            fx = list(j.get("fixes") or []) if j else []
            if not fx:
                return {"status": "nothing"}
            last = (j.get("versions") or [{}])[-1]
            b = j.get("brief") or {}
            r = _ask("fix", FIX_SYS, "DELIVERED (%s):\n%s\n\nFINDINGS:\n%s\n\nCONVERSATION SINCE THE DELIVERY:\n%s" % (
                time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(float(j.get("delivered_t") or 0))),
                "\n\n".join("=== %s ===\n%s" % (x.get("variant"), x.get("text")) for x in last.get("docs") or []),
                _j([f.get("text") for f in fx]), _convo(j["cid"], since=float(j.get("delivered_t") or 0)) or "(nothing yet)"))
            if not isinstance(r, dict):
                return {"status": "stuck"}
            if r.get("changes") is not True:
                _set(jid, fixes=[], fixes_done=(j.get("fixes_done") or []) + fx)
                _note(jid, "fix", "findings do not change the document")
                return {"status": "unchanged"}
            b2 = dict(b, requirements=(b.get("requirements") or []) + [{"text": f.get("text"), "from": "correction"} for f in fx])
            d, gaps, V = _produce(j, b2, j.get("research") or {}, prior="\n\n".join(
                "=== %s ===\n%s" % (x.get("variant"), x.get("text")) for x in last.get("docs") or []))
            if len((get(jid) or {}).get("fixes") or []) > len(fx):
                continue                               # another finding came meanwhile: one message for all of them
            if not d:
                _note(jid, "stuck", "correction could not be produced: %s" % _j(gaps)[:200])
                return {"status": "stuck", "gaps": gaps}
            _txt, files = _compose(b2, j.get("research") or {}, d, gaps, V)
            body = [str(r.get("message") or "").strip()]
            if b2.get("format") != "file":
                body += ["— %s —\n%s" % (x.get("variant"), x["text"].strip()) for x in d["docs"]]
            text = "\n\n".join(p for p in body if p)
            ok = _send(j["cid"], text, files)
            _set(jid, fixes=[], fixes_done=(j.get("fixes_done") or []) + fx, already_used=r.get("already_used"),
                 versions=(j.get("versions") or []) + [{"t": time.time(), "docs": d["docs"], "gaps": gaps, "text": text,
                                                       "fix": r.get("what_changed"), "files": [f["title"] for f in files]}])
            _note(jid, "corrected" if ok else "send_failed", str(r.get("what_changed") or "")[:200])
            return {"status": "corrected" if ok else "send_failed", "text": text, "files": files, "already_used": r.get("already_used")}
        return {"status": "busy"}
    finally:
        _release(jid)


def prompt_block(cid, lang="fr"):
    """for the reply prompt: what document is in the works in this chat, so his chat turns do not send pieces of it"""
    j = for_chat(cid)
    if not j:
        return ""
    t = (j.get("brief") or {}).get("title") or (j.get("requests") or [""])[0][:80]
    st = {"asking": "waiting for their answer to your one question", "delivered": "delivered (corrections come as ONE corrected version)"}.get(
        j.get("status"), "being prepared - it comes complete in one delivery")
    return ("DOCUMENT JOB: \"%s\" - %s. Do not send pieces, research or corrections about it in your own words; it is handled "
            "as a whole." % (t, st))

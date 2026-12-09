"""kino_docjob.py - 2026-12-09 (owner review point 6, "Kino s'en occupe"): a member asks Kino for a DOCUMENT (a letter, a
witness statement, a CV, a form to fill, an email, a summary, a contract to read...) -> Kino delivers it like a professional:

  1. brief      ONE model call reads the whole objective from the conversation: purpose, recipient, document type, its
                stakes (legal / administrative / financial / personal / other), every version asked (two asked = two),
                legal / format requirements, facts known, facts missing. Personal data the person fills by hand becomes a
                [placeholder]; only what truly blocks the writing is "blocking"; what the document cannot serve its purpose
                without (and the person cannot simply write in by hand) is "essential".
  2. ask once   blocking facts missing -> ONE consolidated question, once. Never a second round: after their answer the
                rest is written with placeholders.
  3. research   authoritative sources first (the existing reading-only web: kino_web); a model separates what a page really
                states (verified, with its address) from what stays uncertain.
  4. draft      ALL requested versions, each complete and usable on its own (never "copy the paragraph above", never "here is
                how you could do it"); an unverified claim is marked inline as to be checked.
  5. check      an INDEPENDENT model call (it did not write the drafts, it sees only the brief, the sources and the documents)
                lists, per version, the required elements missing - each judged essential or not - and the unverified
                claims. The machine also checks the structure itself: the number of versions, nothing empty, no two versions
                identical. One redraft with the gaps; what is still missing after that is said plainly, never hidden.
  6. assess     the job's STATE (owner fix 1, 2026-12-09) - see the ladder below.
  7. deliver    (owner fix 2) every file is made FIRST and each is verified to exist and be non-empty (one retry); only then
                ONE message goes: a short note (what is verified - with sources -, what to check, what to fill in) + the
                documents. A file that cannot be made -> no success announcement, one honest message, the job is stuck and
                retried later.
  8. correct    a finding after delivery (a look coming back, an inner voice "I forgot...") that really changes a delivered
                document -> ONE corrected complete version, saying what changed, and aware of timing: if they may already have
                used it, it says so plainly and what to do now. Several findings close together become one message.

STATE LADDER (job["status"]):
  new / answered / working   being understood / researched
  asked                      the one question is out, waiting for their answer
  draft                      documents written but not verified enough: an ESSENTIAL gap remains, or (legal / administrative
                             / financial) an essential requirement is unresolved or the independent check could not run
  partially_verified         every version written and checked, only non-essential points remain (or, for an ordinary
                             document, the independent check could not run)
  complete                   every requested version exists AND the independent check found no essential gap (nor any other)
  delivered                  a COMPLETE set was posted. Only reachable from complete.
  stuck                      could not go on (no brief, fewer versions than asked, files not made, send failed) - resumed later
  dropped                    they gave up
A draft / partially_verified set may still be SENT, honestly ("here is a draft, X is missing"): the message and the file
titles say draft, never "done", and the job keeps its state (sent_t set, step "done") - it is never "delivered".

RESTART SAFETY (owner fix 3): job["step"] is persisted after each step (brief -> research -> draft -> check -> [redraft ->
check] -> assess -> files -> post -> done) with what that step produced, so a restart re-runs only the unfinished step. The
delivery package (job["pending"]) carries a delivery KEY: file names derive from it (an existing non-empty file is reused,
files are written to a temp name then renamed), and a message already carrying the key in the chat is never posted again.
resume() (at boot and every few minutes: start_resumer()) picks up every interrupted job.

While a document job is open in a chat, Kino's own follow-ups about it (YOUR LOOK CAME BACK, YOUR PROMISE, INNER VOICE...)
are folded into the job instead of going out as separate fragments (absorb). Meaning is read by models only - no word lists.

Entry points (all fail soft - a broken call never breaks a chat turn):
  consider(uid, cid, text, lang)   a member message / Kino promise that may ask for a document -> starts or extends a job
  start(uid, cid, request, lang)   open (or extend) a document job directly
  review_inline(uid, cid, doc, title, kind, lang)   Kino wrote a document himself in the chat (#pdf): checked against the
                                   brief first; no essential gap -> {"ok": True}; else the job redoes it, the flawed file is not made
  absorb(cid, event)               a follow-up event of his own: True = the job took it, do not send it separately
  on_member_turn(cid)              the member wrote: a job waiting for their answer goes on
  resume() / start_resumer()       interrupted jobs go on (boot + periodic)
  owns_mission(mid) / prompt_block(cid, lang)   for the mission desk and the reply prompt
Hooks (set by the server; tests replace them): ASK(role, system, user) -> dict, SEARCH(q) -> [{url,title,text}],
SEND(cid, text, files, key) -> bool (files = [{"title","kind","file","size"}], already made and verified; the server posts
text + files in ONE chat write and never twice for one key), CHAT(cid) -> chat dict, MAKE(f, out_path, lang) makes one file
(default kino_docs.make), FILES_DIR = where the files go (default robots/chats/img, the server's CHAT_IMG).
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


def _on():
    return enabled() or bool(globals().get("_TEST_ON"))


STORE = os.path.join(HERE, "kino_docjobs.json")
LOG = os.path.join(HERE, "kino_docjob.log")
LOCK = None                      # None -> kino_state.xlock("kino_docjobs") on first use; tests give their own
ASK = SEARCH = SEND = CHAT = MAKE = None
FILES_DIR = None                 # None -> robots/chats/img (= the server's CHAT_IMG)
KINDS = ("lettre", "cv", "doc")
ACTIVE = ("new", "asked", "answered", "working", "draft", "partially_verified", "complete", "stuck")
REGULATED = ("legal", "administrative", "financial")
FOLLOWUPS = ("YOUR LOOK CAME BACK", "YOUR PROMISE", "INNER VOICE", "YOUR WORK CAME BACK", "YOUR FINDINGS WAITING")
KEEP_DAYS = 14                   # a delivered job can still be corrected this long
MAX_LOOPS = 3                    # new information arriving while drafting: at most this many rounds before delivery
MAX_RESUMES = 6                  # a job resumed this many times without finishing is left stuck (a poison job never loops)
RESUME_EVERY = 300               # seconds between periodic resume passes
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


def _is_open(j):
    """still being worked on (not yet sent / delivered)"""
    return bool(j) and j.get("status") in ACTIVE and j.get("step") != "done"


def _is_finished(j):
    """a set was sent: delivered (complete) or an honest draft"""
    return bool(j) and j.get("step") == "done" and j.get("status") != "dropped"


def for_chat(cid, delivered=True):
    """the newest job of this chat that is open (or sent recently, when delivered=True) - one chat, its own jobs only"""
    now = time.time()
    J = [j for j in _load()["jobs"] if j.get("cid") == cid and (
        (_is_open(j) and now - float(j.get("updated") or j.get("t") or 0) < KEEP_DAYS * 86400)
        or (delivered and _is_finished(j) and now - float(j.get("sent_t") or 0) < KEEP_DAYS * 86400))]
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


def _send(cid, text, files=None, key=""):
    if SEND is None:
        _log("SEND missing - nothing delivered for %s" % cid)
        return False
    try:
        return SEND(cid, text, files or [], key) is not False
    except Exception as e:
        _log("SEND failed %s %r" % (cid, e))
        return False


def _files_dir():
    return FILES_DIR or os.path.join(HERE, "chats", "img")


def _make(f, out_path, lang):
    if MAKE is not None:
        return MAKE(f, out_path, lang)
    import kino_docs as KD
    return KD.make(f.get("kind") or "doc", f.get("title") or "Document", f.get("text") or "", out_path, lang=lang)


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
    "addition, the missing information for it) - same_job true - or a different one. Answer only JSON: {\"document\": "
    "true|false, \"same_job\": true|false, \"what\": \"the document wanted, short, in their language\"}")

BRIEF_SYS = (
    "You prepare the brief for a document Kino will write for a person. Read the WHOLE objective from the conversation, not "
    "only the last message. Answer only JSON:\n"
    "{\"title\": \"short name of the document, their language\", \"doc_type\": \"...\", \"purpose\": \"what it is for\", "
    "\"recipient\": \"who will read it\", \"language\": \"language code of the document\", "
    "\"stakes\": \"legal|administrative|financial|personal|other - legal: used before a court, police, a lawyer, a contract; "
    "administrative: for an office, an authority, an employer's formal procedure; financial: money owed, invoices, banks\", "
    "\"variants\": [{\"name\": \"each version they asked for - two asked = two entries; one if they asked one\", \"why\": \"...\"}], "
    "\"requirements\": [{\"text\": \"an element the document must contain or a form it must take\", \"from\": \"asked|law|format|usage\"}], "
    "\"facts\": [\"facts given by them, faithful\"], "
    "\"missing\": [{\"what\": \"...\", \"blocking\": true|false, \"essential\": true|false, \"placeholder\": \"[...] in the document's language\"}], "
    "\"question\": \"ONE question in their language that gathers every BLOCKING missing item at once, empty if none\", "
    "\"research\": [\"at most 3 web searches aimed at OFFICIAL / authoritative sources for the rules this document must follow, "
    "empty if none are needed\"], \"format\": \"chat|file|both\", \"file_kind\": \"lettre|cv|doc\", "
    "\"dropped\": true only if they clearly gave up on the document}\n"
    "Rules: blocking = the document cannot be written at all without it (who it is about, what happened). essential = the "
    "document would fail its purpose (refused, invalid, misleading) without it AND only they can supply it to Kino - not a "
    "field they simply write in by hand on the page. Personal data the person can write in by hand (birth date, address, ID "
    "number, the date) is neither blocking nor essential - it is a placeholder. A printable or official document: format "
    "both. Never invent facts.")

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
    "(what the person asked, the stakes, the required elements, what is still missing), the rules found in sources, and the "
    "documents. For EACH version in the brief, check its document: is every required element there, is it complete and "
    "usable on its own (not a pointer to another text, not instructions), is any claim stated as certain without support? "
    "Judge each missing element: essential = without it the document fails its purpose (it would be refused, be invalid, "
    "or mislead its reader); a nicety, a style point or a placeholder the person fills by hand is not essential. Answer only "
    "JSON: {\"docs\": [{\"variant\": \"...\", \"complete\": true|false, \"missing\": [{\"text\": \"required element missing "
    "or wrong\", \"essential\": true|false}], \"unverified\": [\"claim stated as fact without support\"]}]}")

NOTE_SYS = (
    "Kino is handing a person documents that are NOT finished. Write the hand-over note in the person's language. Say plainly "
    "that this is a draft (state draft) or that a few points could not be verified (state partially_verified), name what is "
    "missing or unverified in plain words, and what is needed to finish it (from them, or what they should confirm). Never "
    "say or suggest it is done, final or ready to send. Warm, short, no excuses, no promise of a time. Answer only JSON: "
    "{\"intro\": \"two or three sentences\", \"draft_word\": \"the word 'draft' in the document's language, one word\"}")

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


# ---------------------------------------------------------------- understand / prepare / execute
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


# ---------------------------------------------------------------- verify (the document strategy's checks)
def _structure_gaps(b, d):
    """what the machine itself can see, whatever any model says: one complete document per version asked, none empty,
    no two versions the same text. Every structure gap is essential."""
    names = [str(v.get("name")) for v in b["variants"]]
    docs = (d or {}).get("docs") or []
    gaps = []
    if len(docs) < len(names):
        gaps.append({"variant": "*", "essential": True, "structure": True, "missing": [
            "%d versions asked (%s), %d written - write every version complete" % (len(names), ", ".join(names), len(docs))]})
    texts = [" ".join(str(x.get("text") or "").split()) for x in docs]
    for i, t in enumerate(texts):
        if len(t) < 40:
            gaps.append({"variant": str(docs[i].get("variant") or i + 1), "essential": True, "structure": True,
                         "missing": ["the document is empty or a stub"]})
        if t and t in texts[:i]:
            gaps.append({"variant": str(docs[i].get("variant") or i + 1), "essential": True, "structure": True,
                         "missing": ["identical to another version - each version must be its own complete document"]})
    return gaps


def _check(b, R, d):
    """the independent look -> (gaps, verdicts). Each gap = {variant, missing:[one text], essential}. No verdict for a version
    = not checked = a gap (fail closed); a missing element the checker did not grade counts as essential (fail closed)."""
    gaps = _structure_gaps(b, d)
    r = _ask("check", CHECK_SYS, "BRIEF:\n%s\n\nRULES FROM SOURCES:\n%s\n\nDOCUMENTS:\n%s" % (
        _j({k: b.get(k) for k in ("title", "purpose", "recipient", "stakes", "variants", "requirements", "missing")}),
        _j(R.get("rules") or []), "\n\n".join("=== %s ===\n%s" % (x.get("variant"), x.get("text")) for x in d.get("docs") or [])))
    V = [v for v in ((r or {}).get("docs") or []) if isinstance(v, dict)] if isinstance(r, dict) else []
    if not V:
        gaps.append({"variant": "*", "missing": ["the independent check did not answer - not verified"], "unchecked": True})
        return gaps, []
    seen = set()
    for v in V:
        name = str(v.get("variant"))
        seen.add(name)
        items = v.get("missing") or []
        if v.get("complete") is not True and not items:
            items = [{"text": "not complete", "essential": True}]
        for it in items[:8]:
            if isinstance(it, dict):
                gaps.append({"variant": name, "missing": [str(it.get("text") or it.get("what") or "")],
                             "essential": it.get("essential") is not False})
            else:
                gaps.append({"variant": name, "missing": [str(it)], "essential": True})
    for v in b.get("variants") or []:                 # a version the checker never spoke of was not verified
        if str(v.get("name")) not in seen and len(b.get("variants") or []) > 1:
            gaps.append({"variant": str(v.get("name")), "missing": ["the independent check did not look at this version"],
                         "unchecked": True})
    return gaps, V


def _regulated(b):
    return str((b or {}).get("stakes") or "").lower() in REGULATED


def _unresolved_essentials(b):
    """missing facts the brief judged essential (only the person can supply them) - still missing after the one question"""
    return [m for m in (b or {}).get("missing") or [] if m.get("essential") is True]


def _assess_state(b, gaps, V):
    """owner fix 1: the job's state from the verification. complete ONLY when every version exists and the independent check
    found no essential gap; legal / administrative / financial: an unresolved essential requirement or an unrun check -> draft"""
    if any(g.get("structure") for g in gaps):
        return "draft"
    unchecked = any(g.get("unchecked") for g in gaps)
    essential = [g for g in gaps if not g.get("unchecked") and g.get("essential")]
    reg = _regulated(b)
    unresolved = _unresolved_essentials(b)
    if essential or (reg and unresolved) or (reg and unchecked):
        return "draft"
    minor = [g for g in gaps if not g.get("unchecked") and not g.get("essential")]
    unverified = [x for v in V for x in (v.get("unverified") or [])]
    if unchecked or unresolved or minor or unverified:
        return "partially_verified"
    return "complete"


def _gap_lines(gaps, V):
    out = []
    for g in gaps:
        if not g.get("unchecked"):
            out += ["%s: %s" % (g.get("variant"), x) for x in g.get("missing") or []]
    for v in V:
        out += [str(x) for x in v.get("unverified") or []]
    return out


def _draft_note(b, state, gaps, V):
    """not complete -> the hand-over note says draft / not verified, in their language (a model writes it; plain fallback)"""
    fr = str(b.get("language") or "fr").lower().startswith("fr")
    issues = ["%s (%s)" % (m.get("what"), "missing") for m in _unresolved_essentials(b)] + _gap_lines(gaps, V)
    if any(g.get("unchecked") for g in gaps):
        issues.append("independent review could not run")
    r = _ask("note", NOTE_SYS, "STATE: %s\nDOCUMENT: %s (%s), language %s\nWHAT IS MISSING OR UNVERIFIED:\n%s" % (
        state, b.get("title"), b.get("doc_type"), b.get("language"), _j(issues[:12])))
    if isinstance(r, dict) and str(r.get("intro") or "").strip():
        return {"intro": str(r["intro"]).strip(), "draft_word": str(r.get("draft_word") or "").strip()[:20]
                or ("Brouillon" if fr else "Draft")}
    if state == "draft":
        intro = ("Voici un brouillon, pas encore la version finale : il manque encore des éléments essentiels (liste ci-dessous)."
                 if fr else "Here is a draft, not the final version yet: some essential points are still missing (listed below).")
    else:
        intro = ("Voici les documents, mais quelques points n'ont pas pu être vérifiés : à confirmer avant de les utiliser (liste ci-dessous)."
                 if fr else "Here are the documents, but a few points could not be verified: please confirm them before use (listed below).")
    return {"intro": intro, "draft_word": "Brouillon" if fr else "Draft"}


def _produce(j, b, R, prior=None):
    """(used by corrections) draft -> independent check -> one redraft with the gaps -> check again.
    -> (draft, gaps, verdicts) or (None, ...)"""
    d = _draft(j, b, R, prior=prior)
    if not d:
        return None, [{"variant": "*", "missing": ["no draft"], "essential": True, "structure": True}], []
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


def _compose(b, R, d, gaps, V, state="complete", intro=None):
    """-> (message text, files to make). Not complete: the intro is the draft note and draft files say so in their title."""
    lab = d.get("labels") if isinstance(d.get("labels"), dict) else {}
    fr = str(b.get("language") or "fr").lower().startswith("fr")
    L = {"verified": lab.get("verified") or ("Vérifié" if fr else "Verified"),
         "to_check": lab.get("to_check") or ("À vérifier" if fr else "To check"),
         "fill_in": lab.get("fill_in") or ("À compléter" if fr else "To fill in")}
    note = None if state == "complete" else _draft_note(b, state, gaps, V)
    to_check = [str(x) for x in d.get("to_check") or []]
    to_check += ["%s (%s)" % (m.get("what"), m.get("placeholder") or "?") for m in _unresolved_essentials(b)]
    to_check += _gap_lines(gaps, V)                   # what the independent check still found is said, not hidden
    if any(g.get("unchecked") for g in gaps):
        to_check.append("relecture indépendante pas faite" if fr else "independent review could not run")
    verified = [str(x) for x in d.get("verified") or []] or ["%s (%s)" % (r["text"], r["url"]) for r in R.get("rules") or []][:5]
    parts = [str(intro or "").strip()] if intro else []
    parts.append(note["intro"] if note else str(d.get("intro") or "").strip())
    mark = ("%s - " % note["draft_word"]) if note and state == "draft" else ""
    if b["format"] != "file":
        for x in d["docs"]:
            parts.append("— %s%s —\n%s" % (mark, x.get("variant") or x.get("title"), x["text"].strip()))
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
        {"title": (mark + str(x.get("title") or x.get("variant") or b.get("title") or "Document"))[:80], "kind": b["file_kind"], "text": x["text"]}
        for x in d["docs"]]
    return "\n\n".join(p for p in parts if p), files


# ---------------------------------------------------------------- deliver (files first, one message, once)
def _posted(cid, key):
    """a message carrying this delivery key is already in the chat (a restart after posting)"""
    return bool(key) and any(m.get("docjob_key") == key for m in (_chat(cid).get("msgs") or []))


def _post_once(cid, text, files, key):
    if _posted(cid, key):
        _log("POST %s %s already in the chat - not posted again" % (cid, key))
        return True
    return _send(cid, text, files, key)


def _file_ok(path):
    try:
        return os.path.isfile(path) and os.path.getsize(path) > 0
    except Exception:
        return False


def _make_files(jid, cid, key, files, lang):
    """owner fix 2: every file made and verified (exists, non-empty) BEFORE any message; a file already made under this
    delivery key is reused (restart); each file written to a temp name then renamed (a crash never leaves a half file).
    One retry per file. -> (made [{"title","kind","file","size"}], failed [titles])"""
    folder = _files_dir()
    os.makedirs(folder, exist_ok=True)
    safe = "".join(ch if ch.isalnum() else "_" for ch in str(key))[:60]
    made, failed = [], []
    for i, f in enumerate(files or []):
        fn = "%s_dj_%s_%d.pdf" % (cid, safe, i + 1)
        path = os.path.join(folder, fn)
        for attempt in (1, 2):
            if _file_ok(path):
                break
            part = path[:-4] + ".part.pdf"
            try:
                _make(f, part, lang)
                if _file_ok(part):
                    os.replace(part, path)
            except Exception as e:
                _log("MAKE %s %s try %d failed %r" % (jid, fn, attempt, e))
        if _file_ok(path):
            made.append({"title": str(f.get("title") or "Document")[:80], "kind": f.get("kind") or "doc", "file": fn,
                         "size": os.path.getsize(path)})
        else:
            failed.append(str(f.get("title") or fn))
    return made, failed


def _fail_text(lang):
    fr = str(lang or "fr").lower().startswith("fr")
    return ("Je n'ai pas réussi à fabriquer les fichiers de ton document pour l'instant. Je ne te l'envoie pas à moitié : "
            "je réessaie et je te le donne complet dès qu'il est prêt." if fr else
            "I couldn't make the files for your document just now. I won't send it half done: I'm retrying and will give it "
            "to you complete as soon as it is ready.")


def _deliver(jid):
    """the job's delivery package (job["pending"]): files first, verified; then ONE message, once (its key). -> result dict"""
    j = get(jid)
    p = (j or {}).get("pending")
    if not p:
        return {"status": (j or {}).get("status")}
    cid, key = j["cid"], p["key"]
    _set(jid, step="files")
    made, failed = _make_files(jid, cid, key, p.get("files") or [], p.get("lang"))
    if failed:
        tries = int(p.get("file_tries") or 0) + 1
        _set(jid, status="stuck", stuck="files not made: %s" % ", ".join(failed)[:200], pending=dict(p, file_tries=tries))
        _note(jid, "files_failed", "%s (try %d)" % (", ".join(failed)[:200], tries))
        _post_once(cid, _fail_text(p.get("lang")), [], key + ".fail")   # honest, once per delivery key - never a success note
        return {"status": "files_failed", "failed": failed}
    _set(jid, step="post")
    if not _post_once(cid, p["text"], made, key):
        _set(jid, status="stuck", stuck="send failed")
        _note(jid, "send_failed", key)
        return {"status": "send_failed"}
    j = get(jid)
    state = p.get("state") or "draft"
    final = "delivered" if state == "complete" else state            # delivered ONLY from complete
    now = time.time()
    ver = {"t": now, "key": key, "state": state, "docs": p.get("docs") or [], "gaps": p.get("gaps") or [], "text": p["text"],
           "files": [f["title"] for f in made], **({"fix": p["fix"]} if p.get("fix") else {})}
    kw = {"status": final, "step": "done", "pending": None, "sent_t": now, "stuck": None, "resumes": 0,
          "versions": (j.get("versions") or []) + [ver], "gaps": p.get("gaps") or []}
    if final == "delivered":
        kw["delivered_t"] = now
    if p.get("already_used"):
        kw["already_used"] = p["already_used"]
    _set(jid, **kw)
    _note(jid, "delivered" if final == "delivered" else "sent_" + state, "%s: %d docs, %d gaps" % (key, len(ver["docs"]), len(ver["gaps"])))
    return {"status": final, "sent": True, "state": state, "text": p["text"], "files": made, "gaps": p.get("gaps") or [],
            "already_used": p.get("already_used")}


def _package(jid, b, R, d, gaps, V, intro=None, extra=None):
    """everything the delivery needs, persisted with its key before any file is made"""
    j = get(jid)
    state = _assess_state(b, gaps, V)
    text, files = _compose(b, R, d, gaps, V, state=state, intro=intro)
    key = "%s.v%d" % (jid, len(j.get("versions") or []) + 1)
    p = dict({"key": key, "state": state, "text": text, "files": files, "docs": d["docs"], "gaps": gaps,
              "lang": b.get("language") or j.get("lang") or "fr"}, **(extra or {}))
    _set(jid, pending=p, status=state, step="files")
    _note(jid, "assess", "%s -> %s" % (key, state))
    return p


def _post_question(jid):
    j = get(jid)
    a = (j or {}).get("ask_pending")
    if not a:
        return {"status": (j or {}).get("status")}
    if _post_once(j["cid"], a["text"], [], a["key"]):
        _set(jid, status="asked", ask_pending=None, step="brief")
        _note(jid, "ask", a["text"])
        return {"status": "asked", "question": a["text"]}
    _set(jid, status="stuck", stuck="question not sent")
    return {"status": "send_failed"}


# ---------------------------------------------------------------- the pipeline (one persisted step at a time)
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


def _step_brief(jid):
    j = get(jid)
    b = _brief(j)
    if not b:
        _set(jid, status="stuck", step="brief", stuck="brief unavailable")
        _note(jid, "stuck", "brief: no model answer")
        return {"status": "stuck"}
    if b.get("dropped"):
        _set(jid, status="dropped", brief=b, step="done")
        return {"status": "dropped"}
    blocking = [m for m in b["missing"] if m.get("blocking")]
    if blocking and not j.get("question") and str(b.get("question") or "").strip():
        q = str(b["question"]).strip()
        _set(jid, brief=b, question=q, asked_t=time.time(), ask_pending={"key": jid + ".ask", "text": q})
        return _post_question(jid)
    _set(jid, status="working", brief=b, step="research", stuck=None)
    return None


def _step_research(jid):
    j = get(jid)
    R = j.get("research") or _research(j["brief"])
    _set(jid, research=R, step="draft")


def _step_draft(jid):
    j = get(jid)
    d = _draft(j, j["brief"], j.get("research") or {}, prior=j.get("inline"))
    if not d:
        _set(jid, status="stuck", step="draft", stuck="no draft")
        return {"status": "stuck"}
    _set(jid, draft=d, status="draft", step="check", round=0, first=None)
    return None


def _step_check(jid):
    j = get(jid)
    b, R, d = j["brief"], j.get("research") or {}, j["draft"]
    gaps, V = _check(b, R, d)
    rnd = int(j.get("round") or 0)
    _note(jid, "check", "%s: %s" % ("first check" if rnd == 0 else "after redraft", _j(gaps)[:300] if gaps else "no gap"))
    if rnd == 0 and gaps and not all(g.get("unchecked") for g in gaps):
        _set(jid, first={"draft": d, "gaps": gaps, "V": V}, step="redraft")
        return
    first = j.get("first")
    if rnd == 1 and first and len(_structure_gaps(b, d)) > len(_structure_gaps(b, first["draft"])):
        d, gaps, V = first["draft"], first["gaps"], first["V"]          # the redraft was worse: keep the first
    _set(jid, draft=d, check={"gaps": gaps, "V": V}, step="assess")


def _step_redraft(jid):
    j = get(jid)
    first = j["first"]
    d2 = _draft(j, j["brief"], j.get("research") or {}, gaps=first["gaps"],
                prior="\n\n".join(x.get("text", "") for x in first["draft"]["docs"]))
    if d2:
        _set(jid, draft=d2, round=1, step="check")
    else:
        _set(jid, draft=first["draft"], check={"gaps": first["gaps"], "V": first["V"]}, step="assess")


def _step_assess(jid):
    j = get(jid)
    b, d, ck = j["brief"], j["draft"], j.get("check") or {}
    gaps, V = ck.get("gaps") or [], ck.get("V") or []
    if _structure_gaps(b, d):                          # never send fewer versions than asked, or an empty one
        _set(jid, status="stuck", step="held", stuck="could not produce every version complete", gaps=gaps)
        _note(jid, "stuck", _j(gaps)[:300])
        return {"status": "stuck", "gaps": gaps}
    _package(jid, b, j.get("research") or {}, d, gaps, V)
    return None


STEPS = {"brief": _step_brief, "research": _step_research, "draft": _step_draft, "check": _step_check,
         "redraft": _step_redraft, "assess": _step_assess}


def advance(jid):
    """run the job as far as it can go now, one persisted step at a time: brief -> (one question) -> research -> draft ->
    check -> (redraft -> check) -> assess -> files -> ONE post. One runner per job; what arrives meanwhile waits in its
    inbox and is read before the delivery. Safe to call again after a crash at any point (resume)."""
    if not _claim(jid):
        return {"status": "busy"}
    try:
        restarts = 0
        for _ in range(40):
            j = get(jid)
            if not j:
                return {"status": None}
            if j.get("pending"):                       # a delivery package waits: deliver it (resume after a crash)
                r = _deliver(jid)
                j = get(jid)
                if r.get("sent") and j.get("rerun"):  # a request joined during the delivery: the whole set again
                    _reopen_fields(jid)
                    continue
                return r
            if j.get("ask_pending"):
                return _post_question(jid)
            if not _is_open(j) or j.get("status") == "asked":
                return {"status": j.get("status")}
            step = j.get("step") or "brief"
            if step == "held":                         # stuck on its content: only a new request moves it (no blind re-spend)
                return {"status": "stuck", "held": True}
            if step in ("files", "post", "done"):     # nothing pending yet the step says delivery: start over cleanly
                step = "brief"
            if step == "assess" and j.get("inbox") and restarts < MAX_LOOPS:
                restarts += 1
                _note(jid, "loop", "new information arrived while drafting - one more round before delivering")
                _take_inbox(jid)
                _set(jid, step="brief")
                continue
            if step == "brief":
                _take_inbox(jid)
            r = STEPS[step](jid)
            if r is not None:
                return r
        return {"status": "working"}
    finally:
        _release(jid)


def _new_job(uid, cid, request, lang, mid="", inline=None):
    jid = "d%x" % int(time.time() * 1000)

    def f(d):
        d["jobs"].append({"id": jid, "uid": uid, "cid": cid, "mid": mid, "lang": lang, "t": time.time(), "updated": time.time(),
                          "status": "new", "step": "brief", "requests": [str(request)[:1500]], "inbox": [], "log": [],
                          **({"inline": str(inline)[:8000]} if inline else {})})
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
                if x.get("pending"):
                    x["rerun"] = True                  # being delivered: the whole set again right after
                else:
                    x["step"] = "brief"
                    if x.get("status") in ("asked", "stuck"):
                        x["status"] = "answered"
                x["updated"] = time.time()
        _mut(f)
        r = _run(j["id"], sync)
        return dict(r, jid=j["id"], joined=True)
    jid = _new_job(uid, cid, request, lang, mid, inline)
    return dict(_run(jid, sync), jid=jid)


def consider(uid, cid, text, lang="fr", sync=False):
    """a member message (or a promise Kino made) that may ask for a document -> starts / extends a job when a model says it
    is one. -> {"jid"...} or None. Call it only where a request is plausible (the read says 'act', a promise of work)."""
    if not _on():
        return None
    j = for_chat(cid)
    r = _ask("route", ROUTE_SYS, "OPEN DOCUMENT JOB: %s\n\nCONVERSATION:\n%s\n\nLATEST: %s" % (
        _j({"title": (j.get("brief") or {}).get("title"), "requests": j.get("requests"), "status": j.get("status")}) if j else "none",
        _convo(cid, n=14), str(text)[:1500]))
    if not isinstance(r, dict) or r.get("document") is not True:
        return None
    if j and _is_finished(j) and r.get("same_job") is True:
        return reopen(j["id"], text, sync=sync)
    return start(uid, cid, r.get("what") or text, lang, sync=sync)


def _reopen_fields(jid):
    def f(d):
        x = next((y for y in d["jobs"] if y["id"] == jid), None)
        if x is None:
            return False
        last = (x.get("versions") or [{}])[-1]
        x["inline"] = "\n\n".join("=== %s ===\n%s" % (y.get("variant"), y.get("text")) for y in last.get("docs") or [])[:8000]
        x["status"], x["step"], x["rerun"] = "working", "brief", False
        x["question"] = x.get("question") or "asked before"
        x["updated"] = time.time()
        return True
    return _mut(f)


def reopen(jid, request, sync=False):
    """a sent document, and they ask for more of it (another version, a change, the missing information): the job runs again
    with every request and the sent text as its starting point - the new delivery is the whole set, complete"""
    def f(d):
        x = next((y for y in d["jobs"] if y["id"] == jid), None)
        if x is None:
            return False
        x.setdefault("requests", []).append(str(request)[:1500])
        return True
    if not _mut(f) or not _reopen_fields(jid):
        return None
    return dict(_run(jid, sync), jid=jid, reopened=True)


def _inline_ok(b, gaps):
    """Kino's own inline document may become its file: no essential gap (an unrun check does not block his own #pdf), and
    for a legal / administrative / financial document no unresolved essential requirement"""
    if any(g.get("essential") and not g.get("unchecked") for g in gaps):
        return False
    return not (_regulated(b) and _unresolved_essentials(b))


def review_inline(uid, cid, doc, title="", kind="doc", lang="fr", sync=True):
    """Kino wrote a document himself in the chat (#pdf). Before its file is made: brief + independent check. No essential
    gap -> {"ok": True} (the normal PDF goes). Otherwise a job takes it over with his text as the first draft; the caller
    does NOT make the flawed file - the job delivers the version(s) in one message."""
    if not _on():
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
    if _inline_ok(b, gaps):
        return {"ok": True}
    gaps = [g for g in gaps if not g.get("unchecked")]
    _log("INLINE_GAPS %s %s" % (cid, _j(gaps)[:300]))
    r = start(uid, cid, "%s (Kino's own draft was incomplete: %s)" % (title or "document", _j(gaps)[:400]), lang, sync=sync, inline=doc)
    return dict(r, ok=False, gaps=gaps)


def absorb(cid, event):
    """one of his own follow-ups (a look back, a promise reminder, an inner voice). While a document job is open in this chat
    and the follow-up is about it, the job takes it: True = do not send it as its own message. A follow-up that shows a
    SENT document is wrong becomes one corrected version. Anything else -> False (the turn goes as usual)."""
    if not _on():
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
    if _is_finished(j):
        if r.get("delivered_wrong") is True or (r.get("new_info") is True and finding):
            correct(j["id"], [{"t": time.time(), "text": finding or ev[:600]}])
        _log("ABSORB %s %s sent -> %s" % (cid, j["id"], "correction" if finding else "nothing new"))
        return True                                    # a reminder of a promise already kept: nothing goes out
    if r.get("new_info") is True and finding:
        _mut(lambda d: [x.setdefault("inbox", []).append({"t": time.time(), "text": finding}) for x in d["jobs"] if x["id"] == j["id"]])
    _log("ABSORB %s %s %s" % (cid, j["id"], finding[:120] or "no new info"))
    if j["status"] not in ("asked",):
        _run(j["id"], sync=False)
    return True                                        # asked: they owe the answer - no nudge from his side either


def on_member_turn(cid, sync=False):
    """the member wrote. A job waiting for their answer goes on (their reply is read in the next brief; what is still missing
    becomes a placeholder - the question is never asked twice)."""
    if not _on():
        return None
    j = for_chat(cid, delivered=False)
    if not j or j.get("status") != "asked":
        return None
    last_user = max([float(m.get("t") or 0) for m in (_chat(cid).get("msgs") or []) if m.get("role") == "user"] or [0])
    if last_user <= float(j.get("asked_t") or 0):
        return None
    _set(j["id"], status="answered", step="brief")
    return _run(j["id"], sync)


def correct(jid, findings, sync=False):
    """after delivery: findings that really change a sent document -> ONE corrected complete version, aware they may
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
            if j and j.get("pending"):                 # a corrected version was packaged before a restart: deliver it
                r = _deliver(jid)
                return dict(r, status="corrected" if r.get("sent") else r.get("status"))
            fx = list(j.get("fixes") or []) if j else []
            if not fx:
                return {"status": "nothing"}
            last = (j.get("versions") or [{}])[-1]
            b = j.get("brief") or {}
            r = _ask("fix", FIX_SYS, "DELIVERED (%s):\n%s\n\nFINDINGS:\n%s\n\nCONVERSATION SINCE THE DELIVERY:\n%s" % (
                time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(float(j.get("sent_t") or 0))),
                "\n\n".join("=== %s ===\n%s" % (x.get("variant"), x.get("text")) for x in last.get("docs") or []),
                _j([f.get("text") for f in fx]), _convo(j["cid"], since=float(j.get("sent_t") or 0)) or "(nothing yet)"))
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
            _set(jid, fixes=[], fixes_done=(j.get("fixes_done") or []) + fx, brief=b2)
            _package(jid, b2, j.get("research") or {}, d, gaps, V, intro=str(r.get("message") or "").strip(),
                     extra={"fix": r.get("what_changed"), "already_used": r.get("already_used")})
            res = _deliver(jid)
            return dict(res, status="corrected" if res.get("sent") else res.get("status"))
        return {"status": "busy"}
    finally:
        _release(jid)


# ---------------------------------------------------------------- resume (owner fix 3)
def _needs_resume(j, now):
    if now - float(j.get("t") or 0) > KEEP_DAYS * 86400:
        return False
    if j.get("pending") or j.get("ask_pending"):
        return True
    if _is_finished(j):
        return bool(j.get("fixes"))
    return _is_open(j) and j.get("status") != "asked" and j.get("step") != "held"


def resume(min_idle=0.0):
    """every interrupted job goes on from its persisted step (boot: min_idle=0; periodic: jobs idle for min_idle seconds).
    A job resumed MAX_RESUMES times without finishing is left stuck. -> [(jid, result status)]"""
    if not _on():
        return []
    now, out = time.time(), []
    for j in list(_load()["jobs"]):
        jid = j["id"]
        if not _needs_resume(j, now) or now - float(j.get("updated") or 0) < min_idle:
            continue
        with _RUN_LK:
            if jid in _RUN:
                continue                               # running in this process right now
        n = int(j.get("resumes") or 0)
        if n >= MAX_RESUMES:
            if j.get("stuck") != "gave up after %d resumes" % n:
                _set(jid, status="stuck", stuck="gave up after %d resumes" % n)
                _log("RESUME %s gave up after %d" % (jid, n))
            continue
        _set(jid, resumes=n + 1)
        try:
            if _is_finished(j) and j.get("fixes") and not j.get("pending"):
                r = _correct(jid)
            else:
                r = advance(jid)
        except Exception as e:
            r = {"status": "error %r" % e}
        _log("RESUME %s step=%s -> %s" % (jid, j.get("step"), (r or {}).get("status")))
        out.append((jid, (r or {}).get("status")))
    return out


_RESUMER = {"on": False}


def start_resumer(every=RESUME_EVERY, first_delay=20):
    """at server boot (after SEND is set): one pass soon after boot, then every few minutes. Does nothing while switched off."""
    if _RESUMER["on"]:
        return False
    _RESUMER["on"] = True

    def loop():
        time.sleep(first_delay)
        idle = 0.0
        while True:
            try:
                if _on():
                    resume(min_idle=idle)
            except Exception as e:
                _log("RESUMER %r" % e)
            idle = 120.0                               # after the boot pass: only jobs nobody touched for 2 minutes
            time.sleep(every)
    threading.Thread(target=loop, daemon=True, name="docjob-resumer").start()
    return True


def prompt_block(cid, lang="fr"):
    """for the reply prompt: what document is in the works in this chat, so his chat turns do not send pieces of it"""
    j = for_chat(cid)
    if not j:
        return ""
    t = (j.get("brief") or {}).get("title") or (j.get("requests") or [""])[0][:80]
    if _is_finished(j):
        st = ("delivered (corrections come as ONE corrected version)" if j.get("status") == "delivered" else
              "sent as a DRAFT, not finished (what is missing was said; the rest comes as ONE complete version)")
    else:
        st = {"asked": "waiting for their answer to your one question"}.get(
            j.get("status"), "being prepared - it comes complete in one delivery")
    return ("DOCUMENT JOB: \"%s\" - %s. Do not send pieces, research or corrections about it in your own words; it is handled "
            "as a whole." % (t, st))

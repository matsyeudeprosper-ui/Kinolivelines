"""kino_mail.py (2026-11-01, owner: "we get him an email address") - Kino's own mailbox, kino@kinoverseai.com (read in the kinoverse26 Gmail box).

Like a person with an email address: new mail arrives in his inbox (a copy goes to C:\\KinoWorld\\inbox so his hands can read
it), it reaches him as a reason to talk or to act, and he can write. Writing to someone he has already been allowed to write to
goes out at once; writing to anyone new becomes a request the owner approves (kino_hands.request, kind "email") - then it goes.
The login (an app password) is in C:\\ProgramData\\kino_secret\\gmail.json, readable by administrators only - never by the kino
user, never in the repo or a log.

Store robots/kino_mail.json (git-ignored): seen ids, approved contacts, sent copies. Log robots/kino_mail.log.
"""
import email, email.header, email.utils, functools, imaplib, json, os, re, smtplib, threading, time
from email.mime.text import MIMEText

HERE = os.path.dirname(os.path.abspath(__file__))
SECRET = r"C:\ProgramData\kino_secret\gmail.json"
WORLD = r"C:\KinoWorld"
STORE = os.path.join(HERE, "kino_mail.json")
LOG = os.path.join(HERE, "kino_mail.log")
_LK = __import__("kino_state").xlock("kino_mail")
OWNER_EMAIL = "matsyeudeprosper@gmail.com"     # the owner: always allowed
_OWNER_NAME_RE = re.compile(r"(?i)\bmatsy\w*")   # 12-17: the owner's own name, never to outsiders
# 2026-11-12 (owner: "update all places where we have Gmail to point to the @kinoverse one"): Kino's public address is on his
# own domain. Mail to it (and to any *@kinoverseai.com) is forwarded by Cloudflare Email Routing into the Gmail box, which IMAP
# still reads. Sending goes through Resend SMTP (domain verified, DKIM/SPF), Gmail SMTP only as a fallback.
PUBLIC = "kino@kinoverseai.com"
RESEND = os.path.join(os.path.dirname(SECRET), "resend.json")


def _log(line):
    try:
        open(LOG, "a", encoding="utf-8").write(time.strftime("%m-%d %H:%M:%S ") + line + "\n")
    except Exception:
        pass


def _load():
    try:
        return json.load(open(STORE, encoding="utf-8"))
    except Exception:
        return {}


def _mut(fn):
    with _LK:
        d = _load()
        r = fn(d)
        tmp = STORE + ".tmp"
        open(tmp, "w", encoding="utf-8").write(json.dumps(d, ensure_ascii=False, indent=1))
        for _i in range(20):                   # 12-18 (one voice test): Windows refuses the swap while a reader has it open
            try:
                os.replace(tmp, STORE)
                break
            except PermissionError:
                if _i == 19:
                    raise
                time.sleep(0.05)
        return r


def _cred():
    return json.load(open(SECRET, encoding="utf-8"))


def address():
    return PUBLIC


def _dec(s):
    try:
        return str(email.header.make_header(email.header.decode_header(s or "")))
    except Exception:
        return str(s or "")


def _text(msg):
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain" and "attachment" not in str(part.get("Content-Disposition") or ""):
                try:
                    return part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", "replace")
                except Exception:
                    continue
        for part in msg.walk():
            if part.get_content_type() == "text/html":
                try:
                    h = part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", "replace")
                    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h))
                except Exception:
                    continue
        return ""
    try:
        t = msg.get_payload(decode=True).decode(msg.get_content_charset() or "utf-8", "replace")
        return _strip_html(t) if msg.get_content_type() == "text/html" else t   # 12-10: an HTML-only mail was kept as raw markup
    except Exception:
        return str(msg.get_payload())


def _strip_html(h):
    h = re.sub(r"(?is)<(style|script|head)[^>]*>.*?</\1>", " ", str(h or ""))
    h = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>", "\n", h)
    h = re.sub(r"<[^>]+>", " ", h)
    for a, b in (("&nbsp;", " "), ("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"), ("&#39;", "'"), ("&quot;", '"')):
        h = h.replace(a, b)
    h = re.sub(r"[\u200b-\u200f\u2060\ufeff\u034f]+", "", h)
    return re.sub(r"[ \t]+", " ", re.sub(r"\n\s*\n+", "\n", h)).strip()


KEY_DIR = r"C:\ProgramData\kino_secret"


def _owner_key(item, mid):
    """2026-12-07 (owner: "can I give you the key via email?"). A mail FROM the owner's Gmail (Gmail's own DMARC verdict
    must pass - a forged From is ignored) whose subject is exactly "KEY <name>" carries a service key: its first line is
    saved to C:\ProgramData\kino_secret\<name>.txt (administrators only), the mail is moved to the Gmail bin, and nothing
    of it goes to his inbox folder, his stores or his log (only "KEY saved <name>"). True when handled."""
    subj = str(item.get("subject") or "").strip()
    if email.utils.parseaddr(item["from"])[1].lower() != OWNER_EMAIL:
        return False
    val = next((ln.strip() for ln in str(item.get("text_lines") or "").splitlines() if ln.strip()), "")
    # 12-07: the owner wrote just "Tavily" - a one-word subject whose first line looks like a key counts too
    keylike = bool(re.fullmatch(r"[A-Za-z0-9_\-:.]{20,300}", val)) and bool(re.search(r"\d", val))
    if subj.upper().startswith("KEY "):
        name = re.sub(r"[^a-z0-9_]", "", subj[4:].strip().lower())[:40]
    elif len(subj.split()) == 1 and keylike:
        name = re.sub(r"[^a-z0-9_]", "", subj.lower())[:40]
    else:
        return False
    # an explicit "KEY <name>" may carry a password too (any characters, no spaces); a one-word subject needs a key shape
    if not item.get("auth_gmail") or not name or not (re.fullmatch(r"\S{8,300}", val) if subj.upper().startswith("KEY ") else keylike):
        _log("KEY mail refused (%s)" % ("not verified" if not item.get("auth_gmail") else "bad name or value"))
    else:
        open(os.path.join(KEY_DIR, name + ".txt"), "w", encoding="utf-8").write(val)
        _log("KEY saved %s" % name)
    try:                                           # out of the mailbox too
        c = _cred()
        M2 = imaplib.IMAP4_SSL("imap.gmail.com", 993, timeout=40)
        M2.login(c["address"], c["app_password"])
        M2.select("INBOX")
        for i in M2.search(None, "HEADER", "Message-ID", mid)[1][0].split():
            M2.store(i, "+X-GM-LABELS", "\\Trash")
        M2.logout()
    except Exception as e:
        _log("KEY mail bin error %s" % type(e).__name__)
    return True


def check(first_run_quiet=True):
    """new mail since last time -> list of {id, from, subject, text, t}; copies saved in his inbox folder"""
    c = _cred()
    M = imaplib.IMAP4_SSL("imap.gmail.com", 993, timeout=40)
    M.login(c["address"], c["app_password"])
    M.select("INBOX", readonly=True)
    ids = M.search(None, "ALL")[1][0].split()
    d = _load()
    seen = set(d.get("seen") or [])
    baseline = not d.get("seen") and first_run_quiet           # the first look: what is there already is not "new"
    new = []
    for i in ids[-30:]:
        typ, data = M.fetch(i, "(BODY.PEEK[])")
        if typ != "OK" or not data or not isinstance(data[0], tuple):
            continue
        msg = email.message_from_bytes(data[0][1])
        mid = str(msg.get("Message-ID") or i.decode())
        if mid in seen:
            continue
        seen.add(mid)
        item = {"id": mid[-60:], "from": _dec(msg.get("From")), "subject": _dec(msg.get("Subject")), "date": str(msg.get("Date") or ""),
                "text": " ".join(_text(msg).split())[:4000], "t": time.time()}
        # 2026-11-28 (KINO V7, approval by email reply): Gmail PREPENDS its own Authentication-Results, so the first one is
        # Gmail's verdict (a sender can add fake ones below it). DMARC pass for gmail.com = the From really is that Gmail box.
        _ar = (msg.get_all("Authentication-Results") or [""])[0]
        item["auth_gmail"] = bool(str(_ar).strip().startswith("mx.google.com") and "dmarc=pass" in _ar and "header.from=gmail.com" in _ar)
        item["text_lines"] = _text(msg)[:6000]
        item["auth"] = str(_ar)[:900]              # 2026-12-09 trial: kino_paynotice authenticates provider mail (DKIM / DMARC)
        if _owner_key(item, mid):                  # 2026-12-07: a key from the owner never reaches his inbox, files or mind
            continue
        try:
            fn = os.path.join(WORLD, "inbox", "%s_%s.txt" % (time.strftime("%Y%m%d_%H%M%S"), re.sub(r"\W+", "", mid)[-12:]))
            open(fn, "w", encoding="utf-8").write("From: %s\nDate: %s\nSubject: %s\n\n%s\n" % (item["from"], item["date"], item["subject"], item["text"]))
            _save_atts(msg, fn)                    # 2026-12-10: attachments kept (a tender's notice was never readable)
        except Exception:
            pass
        if not baseline:
            new.append(item)
    M.logout()

    def f(dd):
        dd["seen"] = sorted(seen)[-2000:]
        dd.setdefault("received", []).extend(new)
        dd["received"] = dd["received"][-100:]
        dd["checked_t"] = time.time()
    _mut(f)
    try:                                           # 2026-12-09: a stop question that could not be answered is read again
        import kino_sales as KSLh
        KSLh.recheck_held()
    except Exception:
        pass
    try:                                           # 2026-12-09: a client's Whop card payment (confirmed by Whop) closes its deal
        import kino_register as KRGh
        KRGh.sync_jobs()
        KRGh.sync_payments()
    except Exception:
        pass
    try:                                           # 2026-12-09 (trial): a genuine payment notice -> matched to its deal, or a check
        import kino_paynotice as KPNh
        for x in new:
            KPNh.on_mail(x)
        KPNh.process()
    except Exception as e:
        _log("paynotice error %s" % str(e)[:120])
    for x in new:
        _log("IN from %s | %s" % (x["from"], x["subject"][:120]))
        # 2026-11-01 (owner: clients write to him): who writes to him can be answered, and the mail waits for his answer
        a = email.utils.parseaddr(x["from"])[1].lower()
        try:                                       # 2026-11-05 (Kinoverse sales): STOP is honoured at once; a prospect's answer counts
            import kino_sales as KSL
            KSL.on_mail(a, x["subject"], x["text"])
        except Exception:
            pass
        try:                                       # 2026-11-13: an operator he recruited answers -> his bench + an urge
            import kino_market as KMKm
            KMKm.on_mail(a, x["subject"], x["text"])
        except Exception:
            pass
        if a == OWNER_EMAIL and "évolution #" in str(x.get("subject") or ""):   # 2026-11-28 (KINO V7): his yes/no by reply
            try:
                import kino_evolve as KEv
                KEv.on_owner_reply(x["subject"], x.get("text_lines") or x["text"], x.get("auth_gmail"))
            except Exception as e:
                _log("evolve reply error %s" % e)
        if a == OWNER_EMAIL:                       # 2026-11-07: "payé H3" - Matsy paid a helper
            try:
                import kino_helpers as KHL
                KHL.on_owner_mail(x["subject"], x["text"])
            except Exception:
                pass
        # 2026-11-07: a service's welcome/billing mail ("accounts@dynadot.com", an HTML newsletter) is not a person waiting for him
        _auto = (re.match(r"(accounts?|billing|support|info|news|newsletter|hello|team|mailer|postmaster|bounce|alerts?|security|"
                          r"donotreply|do-not-reply|verify|verification|invoice|receipts?|statements?|notify|notifications?|dmarc\w*)[@.+-]", a)
                 or re.search(r"dmarc|report-id:", a + " " + str(x.get("subject") or ""), re.I)   # 14/11: DMARC reports are robots
                 or re.search(r"@(x\.com|twitter\.com|stripe\.com|paypal\.com|google\.com|merci-facteur[\w.-]*|dynadot\.com|github\.com|"
                              r"cloudflare\.com|amazonses\.com)$", a)
                 or str(x.get("text") or "").lstrip().startswith("<"))
        if a and a != OWNER_EMAIL and not _auto and "noreply" not in a and "no-reply" not in a and "notification" not in a:
            allow(a)
            try:
                import kino_online as KON
                KON.note(a, "email", "%s - %s" % (x["subject"], x["text"][:300]), "in", "mail:" + x["id"], kind="reply",
                         at=KON.when(x.get("date")))
            except Exception:
                pass
    return new


def contacts():
    return sorted(set(_load().get("contacts") or []) | {OWNER_EMAIL})


def allow(addr):
    a = email.utils.parseaddr(addr)[1].lower()
    if a:
        _mut(lambda d: d.__setitem__("contacts", sorted(set(d.get("contacts") or []) | {a})))
    return a


def _html(body, link, img_cid):
    """the same words as the text version, with the picture of their new site where the link is"""
    import html as _h
    paras = []
    for block in str(body).split("\n\n"):
        t = _h.escape(block).replace("\n", "<br>")
        if link and link in block:
            t = t.replace(_h.escape(link), '<a href="%s">%s</a>' % (link, _h.escape(link)))
            paras.append('<p style="margin:0 0 14px">%s</p><p style="margin:0 0 18px"><a href="%s"><img src="cid:%s" alt="Aperçu de votre nouveau site" '
                         'width="560" style="max-width:100%%;height:auto;border-radius:10px;border:1px solid #ddd"></a></p>' % (t, link, img_cid))
        else:
            paras.append('<p style="margin:0 0 14px">%s</p>' % t)
    return ('<div style="font-family:Arial,Helvetica,sans-serif;font-size:15px;line-height:1.55;color:#222;max-width:600px">%s</div>'
            % "".join(paras))


def _sent_copy(c, raw):
    """2026-12-09 owner: a copy of every email Kino sends lands in his Gmail Sent folder (Resend keeps none; Gmail sends are saved by Gmail itself)"""
    try:
        import imaplib
        I = imaplib.IMAP4_SSL("imap.gmail.com", 993, timeout=40)
        I.login(c["address"], c["app_password"])
        box = next((b.decode().split(' "/" ')[-1].strip() for b in I.list()[1] if rb"\Sent" in b), None)
        if box:
            I.append(box, r"\Seen", imaplib.Time2Internaldate(time.time()), raw)
        I.logout()
    except Exception as e:
        _log("SENT COPY FAILED (%s)" % str(e)[:120])


class MailUncertain(Exception):
    """the letter was being handed over when the connection broke: it may or may not have gone"""


def outside_guard(to, subject="", body=""):
    """2026-12-17 (owner review pt 4: "all paths must respect the same privacy, bounce, spam complaint safeguards"): the
    checks every email to someone other than the owner passes, wherever it is sent from (approved cards, cold outreach,
    helper recruiting, help asks, gigs - they all end in send_now). -> "" when it may go, else why not (NOT SENT ...)."""
    a = email.utils.parseaddr(str(to or ""))[1].lower()
    if not a or a == OWNER_EMAIL:
        return ""
    try:
        import kino_mailevents as _KME
        _bl = _KME.blocked(a)
    except Exception:
        _bl = ""
    if _bl:
        return "NOT SENT - %s" % _bl
    try:                                           # 12-22 night (owner): every matchmaking email passes the same eligibility
        import kino_match as _KMt                  # check at the moment it leaves (offer standing, both sides eligible)
        _mb = _KMt.send_block(addr=a)
    except Exception:
        _mb = ""
    if _mb:
        return "NOT SENT - matchmaking: %s. Check the request again before writing." % _mb
    if _OWNER_NAME_RE.search("%s\n%s" % (subject or "", body or "")):
        try:
            _mem = member_uid(a)
        except Exception:
            _mem = ""
        if not _mem:
            return ("NOT SENT - this email names the owner (Matsy). He is never named to businesses, prospects or anyone outside "
                    "the app. Speak for yourself and Kinoverse (you are Kinoverse's AI; Kinoverse is a small studio).")
    return ""


class MailBlocked(Exception):
    """a safeguard stopped it before anything left: confirmed NOT sent"""


class MailDeferred(Exception):
    """not sent, on purpose: another letter to the same person was going out at that very moment (nothing was handed over)"""


def send_now(to, subject, body, image=None, link=None, files=None):
    """every letter leaves here. 2026-12-18 (owner, one voice): one letter at a time per person - a short dispatch claim, only
    around the hand-over; send() already holds it for its own letter (same thread)"""
    a = email.utils.parseaddr(str(to or ""))[1].lower()
    if not a or a == OWNER_EMAIL or getattr(_CO, "held", "") == a:
        return _send_now_raw(to, subject, body, image=image, link=link, files=files)
    tok = "x:%d:%d:%s" % (os.getpid(), threading.get_ident(), __import__("uuid").uuid4().hex[:6])
    if not _dispatch_take(a, tok, wait=30):
        raise MailDeferred("another message to %s was going out at the same moment - not sent, try again shortly" % a)
    try:
        return _send_now_raw(to, subject, body, image=image, link=link, files=files)
    finally:
        _dispatch_free(a, tok)


def _send_now_raw(to, subject, body, image=None, link=None, files=None):
    """2026-11-07 (owner: "include an image preview of their new site in the email - some people are afraid of links"): with
    image (a file) the email is text + HTML, the picture inline next to the link, clickable"""
    _g = outside_guard(to, subject, body)      # 12-17: one gate for every path that sends
    if _g:
        _log("BLOCKED %s: %s" % (email.utils.parseaddr(str(to or ""))[1], _g[:160]))
        raise MailBlocked(_g)
    # 2026-12-18 (watch): chat markdown reached a business - "**WordPress**" arrived with its stars in a plain-text email.
    # An email is plain text: the bold marks go, the words stay.
    body = re.sub(r"\*\*(\S(?:.*?\S)?)\*\*", r"\1", str(body or ""))
    c = _cred()
    if image and os.path.isfile(image):
        from email.mime.multipart import MIMEMultipart
        from email.mime.image import MIMEImage
        cid = "preview%d" % int(time.time())
        m = MIMEMultipart("related")
        alt = MIMEMultipart("alternative")
        alt.attach(MIMEText(str(body), "plain", "utf-8"))
        alt.attach(MIMEText(_html(body, link, cid), "html", "utf-8"))
        m.attach(alt)
        im = MIMEImage(open(image, "rb").read())
        im.add_header("Content-ID", "<%s>" % cid)
        im.add_header("Content-Disposition", "inline", filename="apercu.jpg")
        m.attach(im)
    else:
        m = MIMEText(str(body), "plain", "utf-8")
    files = [f for f in (files or []) if f and os.path.isfile(f[0] if isinstance(f, (list, tuple)) else f)][:5]
    if files:                                       # 2026-11-08 (owner): a client's CV / letter goes WITH the application
        from email.mime.multipart import MIMEMultipart
        from email.mime.application import MIMEApplication
        outer = MIMEMultipart("mixed")
        outer.attach(m)
        for f in files:
            path, name = (f[0], f[1]) if isinstance(f, (list, tuple)) else (f, os.path.basename(f))
            part = MIMEApplication(open(path, "rb").read(), _subtype="pdf" if path.lower().endswith(".pdf") else "octet-stream")
            part.add_header("Content-Disposition", "attachment", filename=("utf-8", "", name))
            outer.attach(part)
        m = outer
    m["To"] = to
    m["Subject"] = str(subject)[:200]
    m["Reply-To"] = PUBLIC
    rcpt = [email.utils.parseaddr(to)[1]]
    # 12-11 (owner point 4, external-action accounting): a failure BEFORE the letter is handed over (connect, login) may try
    # Gmail; a failure WHILE it is handed over (a timeout after DATA) is UNCERTAIN - it may have gone, so no second copy is
    # sent and the caller's ledger records "uncertain"; an explicit refusal by the server is a confirmed failure
    # 12-18 (owner: "a simulated real conversation by email"): a sandbox address (a fictional person or organisation of the
    # tests) gets the WHOLE path - every check, the one-voice layer, the ledger, the sent copy - and only the hand-over to the
    # mail service is replaced by the sandbox capture. Nothing leaves the machine.
    try:
        import kino_state as _KSk
        _sink = _KSk.all_sink(to)
    except Exception:
        _sink = False
    if _sink:
        _KSk.sink_record("mail", {"to": to, "subject": str(subject or ""), "body": str(body or ""), "path": "full",
                                  "files": [str(f[0] if isinstance(f, (list, tuple)) else f) for f in (files or [])]})
    else:
        _refused = (smtplib.SMTPRecipientsRefused, smtplib.SMTPSenderRefused, smtplib.SMTPDataError)
        stage = ["connect"]
        try:
            rk = json.load(open(RESEND, encoding="utf-8"))
            rk = rk.get("send_key") or rk.get("api_key")
            m["From"] = "Kino <%s>" % PUBLIC
            S = smtplib.SMTP_SSL("smtp.resend.com", 465, timeout=40)
            S.login("resend", rk)
            stage[0] = "sending"
            S.sendmail(PUBLIC, rcpt, m.as_string())
            stage[0] = "sent"
            try:
                S.quit()
            except Exception:
                pass
            threading.Thread(target=_sent_copy, args=(c, m.as_bytes()), daemon=True).start()
        except Exception as e:
            if stage[0] == "sending" and not isinstance(e, _refused):
                _log("RESEND BROKE OFF WHILE SENDING (%s) - not resent through Gmail (it may have gone)" % str(e)[:120])
                raise MailUncertain("the mail service broke off while taking the letter (%s) - it may have gone" % str(e)[:120])
            _log("RESEND FAILED (%s) - via Gmail" % str(e)[:120])
            del m["From"]
            m["From"] = "Kino <%s>" % c["address"]
            stage[0] = "connect"
            try:
                S = smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=40)
                S.login(c["address"], c["app_password"])
                stage[0] = "sending"
                S.sendmail(c["address"], rcpt, m.as_string())
                stage[0] = "sent"
                try:
                    S.quit()
                except Exception:
                    pass
            except Exception as e2:
                if stage[0] == "sending" and not isinstance(e2, _refused):
                    raise MailUncertain("Gmail broke off while taking the letter (%s) - it may have gone" % str(e2)[:120])
                raise
    item = {"t": time.time(), "to": to, "subject": str(subject)[:200], "text": str(body)[:4000],
            "files": [(f[1] if isinstance(f, (list, tuple)) else os.path.basename(f)) for f in files]}
    try:                                            # 2026-12-09 (review #5): which process sent it (Kino's own, or a person)
        import kino_trial as _KTp
        _pv = _KTp.provenance()
        item.update(proc=_pv["proc"], lane=_pv["lane"], user=_pv["user"], by=_pv["by"][:200])
        _KTp.stamp("email", "to %s: %s" % (to, str(subject)[:120]), where=os.path.dirname(STORE))
    except Exception:
        pass
    _mut(lambda d: d.setdefault("sent", []).append(item))
    try:                                            # 12-11 (conversion audit): an owed answer to a customer is now given
        import kino_sales as _KSo
        for _a in str(to or "").split(","):
            _KSo.reply_sent(email.utils.parseaddr(_a)[1])
    except Exception:
        pass
    try:
        open(os.path.join(WORLD, "outbox", "%s_sent.txt" % time.strftime("%Y%m%d_%H%M%S")), "w", encoding="utf-8").write(
            "To: %s\nSubject: %s\n\n%s\n" % (to, subject, body))
    except Exception:
        pass
    _log("OUT to %s | %s%s" % (to, str(subject)[:120], " [sandbox - not delivered]" if _sink else ""))
    return True


def _invited_before(addr):
    """True when one of his earlier mails to this address already carried the Kino Chat invitation"""
    try:
        return any(addr in str(x.get("to") or "").lower() and "/kinochat" in str(x.get("text") or "") for x in _copies("outbox"))
    except Exception:
        return False


def chat_invite(addr, body):
    """2026-12-09 owner: the Kino Chat link as a clear sentence in the email (not small print) - their own link, the same
    conversation goes on there; written in the email's own language by the model (no word lists). '' if it cannot be made."""
    try:
        import kino_chatapp as KCA
        line = ("For an answer straight away, write to me in the free Kino Chat app - I reply there within seconds, day or night "
                "(phone or computer, a written chat), and you can ask me anything or change things whenever you like: %s")
        try:
            import robot_warm as _Wm
            # 12-18 (owner, GPT pt 5: keep the invitation, adapted to the relationship and the professional context - in a
            # web studio's business letter "ask me anything, day or night" read as consumer promotion)
            _o = (_Wm.ask_text("Write ONE invitation sentence for the end of the EMAIL below. Facts you may use (pick only what "
                               "fits): Kino Chat is a free chat app (phone or computer); the same conversation goes on there; "
                               "answers come within seconds, any hour; they can ask or change things there. Same language as "
                               "the email and the same register - match the relationship it shows: a business exchange about "
                               "work -> short (under 25 words), plain, professional, one useful reason; a personal or friendly "
                               "exchange -> warm. It comes right after the email's last line: if that line already asks them to reply, do not "
                               "ask again - offer the chat only as the other way (e.g. 'Or, if easier, ...'), never repeat "
                               "the offer or the reply request (12-24: two reply requests in a row). No hype, no exclamation "
                               "marks, no emojis. End with the %s placeholder exactly "
                               "once, keep the name 'Kino Chat'. Answer with the sentence only.\n\nOLD WORDING, for meaning only: " + line,
                               "EMAIL:\n" + str(body)[:1200], model="haiku", timeout=40, warm=False) or "").strip()
            # 12-25 (watch: '%https://chat...' in a Vietnamese mail): the prompt once showed '%%s' (not %-formatted), the
            # model copied it and only '%s' was replaced - a doubled placeholder is folded back before the check
            while "%%s" in _o:
                _o = _o.replace("%%s", "%s")
            if _o.count("%s") == 1 and len(_o) < 320:
                line = _o
        except Exception:
            pass
        return line.replace("%s", KCA.invite_link("mailto:" + str(addr).lower()))
    except Exception:
        return ""


def _verdict(j):
    if not isinstance(j, dict):
        return False, "the check gave no answer"
    return bool(j.get("ok")), str(j.get("why") or "")[:300]


def _check(text):
    """2026-12-10 (watch: the owner asked in his chat for a read-only PowerShell line by email - the second mind ran in the
    desk lane, the day's desk room was used up, it "gave no answer" and the mail was blocked): a mail Kino sends someone
    is checked from here - the spend guard books it in the jobs lane (like sales replies). Same prompt as kino_post.check;
    still fail-closed. The guard names the lane by the function that calls the model, so each lane has its own function."""
    import kino_post as KP, robot_warm as W
    try:
        return _verdict(W.ask_json(KP.CHECK, "TEXT:\n" + str(text)[:12000], models=("sonnet",), timeout=120, warm=False))
    except Exception as e:
        return False, "the check could not run (%s)" % str(e)[:100]


def _check_asked(text):
    """the person asked for this mail in their conversation: its check is part of answering them (talk lane)"""
    import kino_post as KP, robot_warm as W
    try:
        return _verdict(W.ask_json(KP.CHECK, "TEXT:\n" + str(text)[:12000], models=("sonnet",), timeout=120, warm=False))
    except Exception as e:
        return False, "the check could not run (%s)" % str(e)[:100]


SENT_KEY_S = 86400


def sent_key(to, subject, body):
    import hashlib
    return hashlib.sha1(("%s|%s|%s" % (str(to).lower().strip(), " ".join(str(subject or "").split()),
                                       " ".join(str(body or "").split()))).encode("utf-8")).hexdigest()[:20]


def claim_send(k, now=None):
    """-> 0 when this letter may go (and it is now marked as going), else the time it already went"""
    now = now or time.time()

    def f(d):
        K = {x: t for x, t in (d.get("sent_keys") or {}).items() if now - float(t) < SENT_KEY_S}
        if k in K:
            d["sent_keys"] = K
            return float(K[k])
        K[k] = now
        d["sent_keys"] = K
        return 0
    try:
        return _mut(f)
    except Exception:
        return 0


def unclaim_send(k):
    try:
        _mut(lambda d: (d.get("sent_keys") or {}).pop(k, None))
    except Exception:
        pass


GATES = os.path.join(HERE, "kino_outreach_gates.json")
REVIEW = os.path.join(HERE, "kino_mail_review.jsonl")


def mail_free():
    """2026-12-19 (owner: "Kino can send emails without my approval going forward ... Claude review his emails for some days"):
    the owner's switch mail_without_card in kino_outreach_gates.json - on: a letter to someone new goes out after the same
    checks as to a known contact (second mind, owner-name guard, spacing, blocked addresses) instead of waiting on a card"""
    try:
        return json.load(open(GATES, encoding="utf-8")).get("mail_without_card") is True
    except Exception:
        return False


def review_note(to, subject, body, why=""):
    try:
        with open(REVIEW, "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": time.time(), "to": to, "subject": str(subject or "")[:200], "body": str(body or "")[:6000],
                                "why": str(why or "")[:200]}, ensure_ascii=False) + "\n")
    except Exception:
        pass


def approved_digest(to, subject, body):
    """the fingerprint of one exact approved letter: recipient, subject and final body"""
    import hashlib
    a = email.utils.parseaddr(str(to or ""))[1].lower()
    return hashlib.sha256(("%s\n%s\n%s" % (a, str(subject or ""), str(body or ""))).encode("utf-8")).hexdigest()


def _send_one(to, subject, body, why="", files=None, checked="", seen_thread=True, owner_asked_t=0.0, verbatim=False):
    """he writes: to an allowed contact it goes now; to someone new it waits for the owner's yes"""
    a = email.utils.parseaddr(to)[1].lower()
    if not a or "@" not in a:
        return {"ok": False, "why": "no valid address"}
    try:                                            # 12-22 night (owner pt 4): whoever asked not to be written to is never written to
        import kino_sales as _KSop
        if a != OWNER_EMAIL and _KSop.opted_out(a):
            return {"ok": False, "why": "NOT SENT - %s asked not to be written to again (or that answer is still being read). "
                                        "Leave them be." % a}
    except Exception:
        pass
    if not seen_thread and a != OWNER_EMAIL:
        # 2026-12-15 (owner: "he doesn't know what was previously sent out as emails"): a person he has written to before
        # gets nothing new until he has read what he already told them - a human rereads the thread before answering
        try:
            th = thread_with(a)
        except Exception:
            th = ""
        if th:
            return {"ok": False, "why": "NOT SENT YET - you have written to %s before. Read your thread first:\n%s\n\nIf what you "
                                        "say now (a price, a date, what is included, a promise) differs from what you told them, "
                                        "say so openly and why; if nothing differs, say nothing about it (no 'this changes "
                                        "nothing' line). Then send it again with \"seen\": true." % (a, _keep_newest(th))}
    try:                                           # 2026-12-11 (catalogue certification): the sandbox's own addresses
        import kino_state as _KSs
        if _KSs.is_sink_address(a) and a not in contacts():   # 12-18: one who wrote to him takes the full path (sandbox hand-over)
            _KSs.sink_record("mail", {"to": a, "subject": str(subject or ""), "body": str(body or ""), "why": why,
                                      "files": [str(f[0] if isinstance(f, (list, tuple)) else f) for f in (files or [])]})
            return {"ok": True, "sent": True}
    except Exception:
        pass
    if a != OWNER_EMAIL:                                       # 12-16 (owner pt 5): a bounced or spam-marking address, never again
        try:
            import kino_mailevents as _KME
            _bl = _KME.blocked(a)
        except Exception:
            _bl = ""
        if _bl:
            return {"ok": False, "why": _bl}
    if a != OWNER_EMAIL and _OWNER_NAME_RE.search("%s\n%s" % (subject or "", body or "")):
        try:                                       # 2026-12-17 (owner, twice - a card refused 12-15, then "he continues to put my
            _mem = member_uid(a)                   # name on the emails?"): a business or stranger never reads the owner's name.
        except Exception:                          # A privacy fact (his own name, exact), not a reading of meaning. Members of
            _mem = ""                              # the app who know him are not concerned.
        if not _mem:
            return {"ok": False, "why": "NOT SENT - this email names the owner (Matsy). He is never named to businesses, prospects or "
                                        "anyone outside the app, not even as 'the human behind me' or for his timezone. Speak for "
                                        "yourself and Kinoverse (you are Kinoverse's AI; Kinoverse is a small studio) and send it again."}
    if a != OWNER_EMAIL:                           # 2026-12-23 (owner): the team stays internal - an exact teammate name
        _tl = re.findall(r"\b(Muse|Dot)\b|(?<!OpenAI )\b(Codex)\b(?! CLI)", "%s\n%s" % (subject or "", body or ""))
        _tl = [x or y for x, y in _tl]             # 12-23 night: "OpenAI Codex" is the product a buyer asks for, not a teammate
        if _tl:
            return {"ok": False, "why": "NOT SENT - this email names a teammate (%s). Your team stays internal: what they do is "
                                        "your own work ('I'm looking into it', 'I found'). Write it again without them and send "
                                        "it again." % ", ".join(sorted(set(_tl)))}
    if a != OWNER_EMAIL and not files and not owner_asked_t:   # 12-16: a delivery (files) or an owner ask is never held
        try:
            _ts = too_soon(a)
        except Exception:
            _ts = ""
        if _ts:
            return {"ok": False, "why": _ts}
    if a != OWNER_EMAIL and len(str(body or "").strip()) > 450 and "\n\n" not in str(body or "").strip():
        # 12-18 (owner reviewed a Kiwi mail on his phone: one block, the name glued to the last sentence) - layout, not meaning
        return {"ok": False, "why": "NOT SENT - this email is one long block. Break it into short paragraphs (a blank line between "
                                    "them) and put your name on its own line, then send it again."}
    try:                                           # 12-18 (owner review): a reply keeps THEIR subject, so it stays in their thread
        _ins = [x for x in _copies("inbox") if a in str(x.get("from") or "").lower()]
        _li = max(_ins, key=_when) if _ins else None
        _lo = max([_when(x) for x in _copies("outbox") if a in str(x.get("to") or "").lower()] or [0.0])
        if _li and _when(_li) > _lo and str(_li.get("subject") or "").strip():
            _ts0 = re.sub(r"^\s*((re|fwd?|aw|tr)\s*:\s*)+", "", str(_li["subject"]).strip(), flags=re.I)
            subject = "Re: " + _ts0
    except Exception:
        pass
    _free = a not in contacts() and mail_free()
    if a in contacts() or _free:
        if a != OWNER_EMAIL:                       # 2026-11-01: a mail to a client goes through the same second mind as his posts
            try:
                ok, why2 = (_check_asked if why == "asked in the conversation" else _check)("EMAIL to %s\nSubject: %s\n\n%s" % (a, subject, body))
                if not ok:
                    return {"ok": False, "why": "not sent - the check said: %s" % why2}
            except Exception:
                pass
        if a != OWNER_EMAIL:
            # 12-22 (owner: "I have asked Dot to be Kino's content reviewer ... do it fast"): a first letter to someone new
            # waits for Dot's review (kino_review); it leaves by itself on her PASS or after the wait, and he decides on notes.
            # 12-24 (owner via ChatGPT: "you or Dot review ALL Kino messages going out as fast as possible"): every letter
            # out, not only first ones. A first letter to someone new goes to Dot when she is active (minutes); a reply, a
            # delivery with files or a letter the owner asked for gets the independent Claude review at once, inline.
            try:
                import importlib
                import kino_review as KRV
                _g, _gw = importlib.reload(KRV).gate(a, subject, body, why, channel="email",
                                                     fresh=None if (_free and not files and not owner_asked_t) else False)
                if _g == "held":
                    return {"ok": False, "why": _gw}
            except Exception:
                pass
        # 12-11 (owner point 4): one operation in the action ledger (kino_ops) - recipient, subject, words and attachments by
        # content; a letter that went is never sent twice, one that may have gone is checked before any new try
        # 2026-12-22 (watch): a test mail he was asked for went twice in 62 s - a correction turn re-ran the email with
        # other words, so the by-content ledger below did not see it. The same subject to the same person within 10 min
        # is the same letter.
        try:
            _sj = re.sub(r"^\s*((re|fwd?|aw|tr)\s*:\s*)+", "", str(subject or "").strip(), flags=re.I).lower()
            if _sj and any(a in str(x.get("to") or "").lower() and time.time() - _when(x) < 600
                           and re.sub(r"^\s*((re|fwd?|aw|tr)\s*:\s*)+", "", str(x.get("subject") or "").strip(), flags=re.I).lower() == _sj
                           and not any(a in str(y.get("from") or "").lower() and _when(y) > _when(x) for y in _copies("inbox"))
                           for x in _copies("outbox")):          # (they wrote again since: a new answer is a new letter)
                return {"ok": True, "sent": True, "duplicate": True, "why": "not sent twice: a mail with this subject went to %s minutes ago" % a}
        except Exception:
            pass
        import kino_ops as KO
        _fl = [str(f[0] if isinstance(f, (list, tuple)) else f) for f in (files or [])]
        _params = {"to": a, "subject": str(subject or ""), "body": str(body or ""), "files": [KO.file_sig(f) for f in _fl]}
        with KO.Op("email", _params, checked=checked) as op:
            if op.refused:
                if (KO.get(op.oid) or {}).get("state") == "succeeded":
                    return {"ok": True, "sent": True, "duplicate": True, "why": "not sent twice: this same email to %s was %s" % (a, op.refused)}
                return {"ok": False, "why": "not sent: " + op.refused}
            # 12-24 (Freelancer API support: the owner approved an EXACT text and the chat invitation was added to it):
            # an exact owner-approved letter (verbatim) leaves as approved - nothing appended
            if not verbatim and a != OWNER_EMAIL and "/kinochat" not in str(body) and not known_person(a) and not _invited_before(a):   # 12-15: never to a member
                # (12-18 owner: "this coming back over and over is necessary?" - the chat invitation goes in his FIRST mail
                # to someone, not in every reply of the thread)
                body = str(body).rstrip() + "\n\n" + chat_invite(a, body)
            op.started()
            try:
                send_now(a, subject, body, files=files)
            except MailUncertain as e:
                op.unsure(str(e))
                return {"ok": False, "why": "UNCERTAIN: %s. Do not send it again before you look in your sent mail" % e}
            except Exception as e:
                op.fail(str(e)[:200])          # refused or never connected: confirmed not sent
                raise
            op.ok("handed to the mail service for %s" % a)
        if _free:                                  # 12-19 (owner): someone new, written to without a card - allowed from now on,
            allow(a)                               # and kept for Claude's review
            review_note(a, subject, body, why)
        try:                                       # 2026-11-05: a mail to a client with a running job is news for them
            import kino_sales as KSL
            KSL.client_wrote(a)
        except Exception:
            pass
        try:
            import kino_online as KON
            KON.answered_by(a)
            KON.note(a, "email", "%s - %s" % (subject, str(body)[:300]), "out")
        except Exception:
            pass
        return {"ok": True, "sent": True}
    import kino_hands as KH
    try:                                           # 2026-11-08 (owner refused 2 mails; Kino asked again 90 min later): a refused
        for x in KH._rload():                      # address is not asked again for 14 days
            if x.get("kind") == "email" and x.get("status") in ("refused", "waiting") and time.time() - float(x.get("t") or 0) < 14 * 86400:
                # 2026-12-15 (watch: the owner refused a draft for its wording, then asked twice in his chat for a new one -
                # both blocked as "declined, do not ask again"): when the owner has spoken in his own chat SINCE he refused,
                # a new request to that address may go to him (it still waits for his yes)
                if x["status"] == "refused" and owner_asked_t and float(x.get("decided_t") or 0) < owner_asked_t:
                    continue
                if json.loads(x.get("command") or "{}").get("to", "").lower() == a:
                    return {"ok": False, "why": ("the owner declined an email to %s - do not ask again" % a) if x["status"] == "refused"
                            else "an email to %s already waits for the owner's OK" % a}
    except Exception:
        pass
    # 2026-12-11 (watch: the owner approved a card that named only the subject; the body was a lone greeting): the card
    # shows the letter itself, so what is approved is what leaves
    _bp = re.sub(r"\s+", " ", str(body or "")).strip()
    r = KH.request("send an email to %s: %s%s - \u00ab %s \u00bb" % (a, str(subject)[:100], (" (+%d attached: %s)" % (len(files), ", ".join(os.path.basename(str(f[0] if isinstance(f, (list, tuple)) else f)) for f in files)[:300])) if files else "",
                                                               (_bp[:600] + (" \u2026" if len(_bp) > 600 else "")) or "(empty message)"),
                   why or "Kino wants to write to someone new",
                   command=json.dumps({"to": a, "subject": subject, "body": body, "files": [list(f) if isinstance(f, (list, tuple)) else f for f in (files or [])]},
                                      ensure_ascii=False), kind="email")
    return {"ok": True, "sent": False, "request": (r or {}).get("id")}


def block(lang="fr"):
    """what he knows of his mailbox right now"""
    d = _load()
    en = lang == "en"
    R = [x for x in d.get("received") or [] if time.time() - x["t"] < 3 * 86400][-4:]
    S = [x for x in d.get("sent") or [] if time.time() - x["t"] < 3 * 86400][-2:]
    # 2026-11-01 01:33 (watch): he told the owner "it might wait for the owner's OK" about the owner's own address - he must know
    # who he can write to at once (and that the person in this conversation IS the owner, so it goes)
    L = [("Your own email address: %s (yours - you write with #email <address> | <subject> | <message>). Goes out at once to: %s "
          "(%s is HIS address - he is the owner of the app). Anyone else: it waits for his OK first." if en else
          "Ton adresse mail à toi : %s (la tienne - tu écris avec #email <adresse> | <sujet> | <message>). Part tout de suite vers : %s "
          "(%s est SON adresse - c'est lui le propriétaire de l'appli). Quelqu'un d'autre : ça attend d'abord son accord.") % (
        address(), ", ".join(contacts()), OWNER_EMAIL)]
    if R:
        # 2026-11-01 01:44 (watch): he only had sender + subject, said "got your reply" and could not tell what it said - a person
        # who has mail reads it: the text is part of what he knows (the owner's chats only - see the server)
        L.append(("Recent mail you received (you have read these): " if en else "Courriers reçus récemment (tu les as lus) : ") +
                 " | ".join("%s from %s, «%s»: %s" % (time.strftime("%d/%m %H:%M", time.gmtime(x["t"])), x["from"][:60], x["subject"][:90],
                                                      re.split(r"\s(?:On|Le) .{5,80}?(?:wrote|a écrit)\s?:", x.get("text") or "")[0][:600])
                            for x in R[-3:]))
    # 2026-12-15 night (owner #1: "a durable mail attention mechanism"): his wish-to-speak queue keeps only the latest mail, so
    # the older ones of these 3 days are named here from the store itself - none drops out of his attention unseen
    R2 = [x for x in d.get("received") or [] if time.time() - x["t"] < 3 * 86400][:-3]
    if R2:
        L.append(("Earlier mail of these 3 days (%d, open with your mailbox look if one matters): " if en else
                  "Courriers plus anciens de ces 3 jours (%d, ouvre ta boîte si l'un compte) : ") % len(R2) +
                 " | ".join("%s %s «%s»" % (time.strftime("%d/%m %H:%M", time.gmtime(x["t"])), x["from"][:40], x["subject"][:60])
                            for x in R2[-12:]))
    if S:
        L.append(("Mail you sent: " if en else "Courriers que tu as envoyés : ") +
                 " | ".join("to %s: %s" % (x["to"], x["subject"][:80]) for x in S))
    return "\n".join(L)


# 2026-12-05 (owner: "Kino can email the user if user absent if there's an important information ... like a human friend would
# when we are not replying in the chat; Kino uses his best judgement"): a member's OWN address, only the one they typed to him
# themselves (consent), never guessed. Whether to write is his call; the code only holds the walls: their own address, one mail
# per 48 h, never to test accounts, never after they said stop.
MEMBER_F = os.path.join(HERE, "kino_member_mail.json")
MEMBER_GAP = 48 * 3600


def _ks():
    return __import__("kino_state")


def member_addr(uid):
    r = (_ks().read(MEMBER_F, {}) or {}).get(str(uid)) or {}
    return "" if r.get("off") else str(r.get("addr") or "")


def member_set(uid, addr, their_words):
    """saved only when the address is literally in what THEY wrote (he never invents one). 2026-12-06 (owner: "store explicit
    consent separately from possession of the email address"): this keeps the ADDRESS only - having it is not a yes to emails;
    the yes is member_consent()"""
    a = email.utils.parseaddr(str(addr or ""))[1].lower().strip()
    if "@" not in a or "." not in a.split("@")[-1] or a not in str(their_words or "").lower():
        return False
    def _f(d):                                     # update, never replace: "last" (the 2-day wall) must survive a re-save
        r = d.setdefault(str(uid), {})
        r.update({"addr": a, "t": time.time()})
        r.pop("off", None)
    _ks().update(MEMBER_F, _f)
    return True


def member_off(uid):
    _ks().update(MEMBER_F, lambda d: d.setdefault(str(uid), {}).update(
        {"off": True, "off_t": time.time(), "consent": {"yes": False, "t": time.time()}}))


def member_consent(uid, their_words):
    """2026-12-06: they said yes, in their own words, to him writing to their address when they are away. Kept apart from the
    address, with when and what they said (the proof). After a "no more emails", only a yes said AFTER it counts - the caller
    passes only their words since then; nothing they said -> nothing saved."""
    w = str(their_words or "").strip()
    if not w:
        return False
    def _f(d):
        r = d.setdefault(str(uid), {})
        r["consent"] = {"yes": True, "t": time.time(), "words": w[-300:]}
        r.pop("off", None)
    _ks().update(MEMBER_F, _f)
    return True


def _is_test_uid(uid):
    try:
        return bool(__import__("kino_state").is_test_uid(str(uid or "")))
    except Exception:
        return str(uid or "").startswith(("kctest", "probe", "evolve_probe", "lab_"))


def member_can(uid):
    """-> (address or "", why not)"""
    if str(uid).startswith("kctest") or _is_test_uid(uid):   # 12-22: the one test rule
        return "", "test account"
    r = (_ks().read(MEMBER_F, {}) or {}).get(str(uid)) or {}
    if r.get("off"):
        return "", "they asked for no emails"
    if not r.get("addr"):
        return "", "no address of theirs"
    if not (r.get("consent") or {}).get("yes"):
        return "", "they never said yes to emails"
    if time.time() - float(r.get("last") or 0) < MEMBER_GAP:
        return "", "already wrote them an email in the last 2 days"
    return r["addr"], ""


def member_sent(uid, subject):
    _ks().update(MEMBER_F, lambda d: d.setdefault(str(uid), {}).update({"last": time.time(), "last_subject": str(subject)[:120]}))


def member_match(uid, to):
    """is this the address they gave him (even if they later said stop - then member_can says why not)"""
    r = (_ks().read(MEMBER_F, {}) or {}).get(str(uid)) or {}
    return bool(r.get("addr")) and email.utils.parseaddr(str(to or ""))[1].lower().strip() == r["addr"]


# ---------------------------------------------------------------------------------------------------------- 2026-12-10
# Owner (inbox incident): "a straightforward inbox check should not normally require 22 autonomous reasoning steps when direct
# mailbox access is available". look() is the direct road: one IMAP check, then a compact list or the matching mails with their
# attachments as text - seconds, no model call. The chat's #courrier uses it (owner's chat; his own mailbox).
ATT = os.path.join(WORLD, "inbox", "att")
ATT_MAX = 15 * 1024 * 1024


def _att_text(path):
    """an attachment as text (pdf, docx, txt/csv/html), '' if it cannot be read"""
    low = path.lower()
    try:
        if low.endswith(".pdf"):
            import pypdf
            r = pypdf.PdfReader(path)
            return "\n".join((pg.extract_text() or "") for pg in r.pages[:40])
        if low.endswith(".docx"):
            import zipfile
            x = zipfile.ZipFile(path).read("word/document.xml").decode("utf-8", "replace")
            x = re.sub(r"</w:p>", "\n", x)
            return re.sub(r"<[^>]+>", "", x)
        if low.endswith((".txt", ".csv", ".md")):
            return open(path, encoding="utf-8", errors="replace").read()
        if low.endswith((".html", ".htm")):
            return _strip_html(open(path, encoding="utf-8", errors="replace").read())
    except Exception:
        return ""
    return ""


def _save_atts(msg, fn):
    """attachments of one mail -> files beside its text copy (inbox/att/<mail stem>__<name>) + a .txt of each readable one"""
    out = []
    if not msg.is_multipart():
        return out
    stem = os.path.splitext(os.path.basename(fn))[0]
    for part in msg.walk():
        name = part.get_filename()
        if not name or part.get_content_maintype() == "multipart":
            continue
        name = re.sub(r"[^\w.\- ]+", "_", _dec(name))[-80:] or "piece"
        try:
            data = part.get_payload(decode=True) or b""
            if not data or len(data) > ATT_MAX:
                continue
            os.makedirs(ATT, exist_ok=True)
            fp = os.path.join(ATT, "%s__%s" % (stem, name))
            open(fp, "wb").write(data)
            t = _att_text(fp)
            if t.strip():
                open(fp + ".txt", "w", encoding="utf-8").write(t)
            out.append(fp)
        except Exception:
            continue
    return out


def _parse_copy(fn):
    try:
        raw = open(fn, encoding="utf-8", errors="replace").read()
    except Exception:
        return None
    head, _, body = raw.partition("\n\n")
    h = {}
    for line in head.splitlines():
        k, _, v = line.partition(":")
        h[k.strip().lower()] = v.strip()
    if "<" in body[:400] and ">" in body[:400]:
        body = _strip_html(body)
    return {"file": fn, "from": h.get("from", ""), "to": h.get("to", ""), "date": h.get("date", ""),
            "subject": h.get("subject", ""), "text": body.strip()}


def _when(x):
    w = x.get("_w")                                # 12-18: kept on the cached copy (was ~0.4 s per person per call)
    if w is not None:
        return w
    try:
        _dt = email.utils.parsedate_to_datetime(x["date"])
        if _dt.tzinfo is None:                     # 12-18 (mail test): "-0000" (RFC 5322: UTC, origin unknown) parses naive -
            import datetime as _dtm                # read as the server's local time it put a letter 6 h in the future, so
            _dt = _dt.replace(tzinfo=_dtm.timezone.utc)    # "they are waiting" stayed true after his answer
        w = _dt.timestamp()
    except Exception:
        try:
            w = time.mktime(time.strptime(os.path.basename(x["file"])[:15], "%Y%m%d_%H%M%S"))
        except Exception:
            w = 0.0
    try:
        x["_w"] = w
    except Exception:
        pass
    return w


_ROBOT = re.compile(r"(no-?reply|noreply|notification|mailer|newsletter|news@|info@|billing|accounts?@|support@|dmarc|linkedin|"
                    r"facebookmail|whop\.com|github\.com|google\.com|stripe|paypal|cloudflare|resend)", re.I)


_COPIES = {}


def _copies(folder):
    """parsed copies, kept while the folder is unchanged (a new mail changes the folder's time) - 2026-12-15: now read on
    every Kino Chat turn with a member, 0.7 s uncached"""
    p = os.path.join(WORLD, folder)
    if not os.path.isdir(p):
        return []
    try:
        st = (os.stat(p).st_mtime_ns, len(os.listdir(p)))
    except OSError:
        st = None
    c = _COPIES.get(folder)
    if st and c and c[0] == st:
        return list(c[1])
    out = [x for x in (_parse_copy(os.path.join(p, f)) for f in os.listdir(p) if f.endswith(".txt")) if x]
    if st:
        _COPIES[folder] = (st, out)
    return list(out)


def member_uid(addr):
    """the member account behind an address, by the address itself (never by meaning) -> uid or ''. Three ways: the account
    id typed at sign-up (the address with only letters/digits, cut to 24 - app login rule), the address a member gave in
    chat (member_set), or a personal Kino Chat link opened from a mail (mailto: key)."""
    a = email.utils.parseaddr(str(addr or ""))[1].lower() or str(addr or "").strip().lower()
    if "@" not in a:
        return ""
    try:
        U = json.load(open(os.path.join(os.path.dirname(HERE), "owl_nest_users.json"), encoding="utf-8"))
        ids = {str(x.get("id")) for x in (U.values() if isinstance(U, dict) else U) if isinstance(x, dict)}
    except Exception:
        ids = set()
    cand = re.sub(r"[^a-z0-9]", "", a)[:24]
    if cand in ids:
        return cand
    try:
        for u, r in ((_ks().read(MEMBER_F, {}) or {}).items()):
            if str((r or {}).get("addr") or "").lower() == a and u in ids:
                return u
    except Exception:
        pass
    try:
        import kino_chatapp as KCA
        for u, keys in (KCA._ld().get("uid") or {}).items():
            if "mailto:" + a in keys and u in ids:
                return u
    except Exception:
        pass
    return ""


def known_person(addr, n=8):
    """2026-12-15 (owner: "feels like a different Kino on email" - a member he talks with every day got a stranger's letter:
    introduced himself, 'vous', a Kino Chat invite): when the address IS a member's account (by the address itself, never by
    meaning), who they are and the last words of his own conversation with them -> text, or ''."""
    a = email.utils.parseaddr(str(addr or ""))[1].lower() or str(addr or "").strip().lower()
    if "@" not in a:
        return ""
    uid = member_uid(a)
    if not uid:
        return ""
    try:
        U = json.load(open(os.path.join(os.path.dirname(HERE), "owl_nest_users.json"), encoding="utf-8"))
        U = U.values() if isinstance(U, dict) else U
        u = next((x for x in U if isinstance(x, dict) and x.get("id") == uid), None) or {}
    except Exception:
        u = {}
    try:
        cd = os.path.join(HERE, "chats")
        fs = sorted((f for f in os.listdir(cd) if f.startswith(uid + "_") and f.endswith(".json")),
                    key=lambda f: os.path.getmtime(os.path.join(cd, f)))
        c = json.load(open(os.path.join(cd, fs[-1]), encoding="utf-8")) if fs else {}
    except Exception:
        c = {}
    L = [m for m in (c.get("msgs") or []) if m.get("role") in ("user", "ai") and m.get("text")][-n:]
    lines = "\n".join("%s %s: %s" % (time.strftime("%d/%m %H:%M", time.gmtime(float(m.get("t") or 0))),
                                      "THEM" if m["role"] == "user" else "YOU", str(m["text"])[:300]) for m in L)
    return ("THIS IS SOMEONE YOU KNOW: %s, a member you talk with in Kino Chat (%d messages between you). Write as the same "
            "Kino they know there - the way you two talk (tu or vous as in your chat), no introducing yourself, no 'I am an AI "
            "from Kinoverse' line they have heard a hundred times, no invitation to a chat they already use. Your last words "
            "together:\n%s%s" % (u.get("name") or uid, len(c.get("msgs") or []), lines or "(none kept)", _owed_for(uid)))


def _owed_for(uid):
    """what he owes this member today, from his book (the same line his chat with them shows)"""
    try:
        import kino_commit as KC
        t = KC.owed_line(uid)
        return ("\n" + t) if t else ""
    except Exception:
        return ""


JUST_WROTE_S = 600         # 12-18: another mail to the same person within 10 min of his last unanswered one = two voices
UNANSWERED_GAP_H = 72     # 2026-12-16 (owner: "no repetitive solicitation"; audit: one "Oui" got 5 more mails in 7 days, two on
UNANSWERED_MAX = 4        # one day, each re-thanking it): after 2 unanswered mails, the next waits 3 days; after 4, until they write


def unanswered(addr, now=None):
    """-> (how many of his mails since their last one, time of his last) - by the address itself, never by meaning"""
    a = email.utils.parseaddr(str(addr or ""))[1].lower()
    if not a:
        return 0, 0.0
    last_in = max([_when(x) for x in _copies("inbox") if a in str(x.get("from") or "").lower()] or [0.0])
    outs = [_when(x) for x in _copies("outbox") if a in str(x.get("to") or "").lower() and _when(x) > last_in]
    return len(outs), max(outs or [0.0])


def exchange(addr):
    """2026-12-26 (owner screenshot: a reply inside an existing thread opened with "I'm Kino, an AI at Kinoverse" again -
    the reviewer's record had said "you have never written to them" because it counted only letters since their last
    reply). Everything ever exchanged with this address -> {"out", "first_out", "last_out", "in", "first_in", "last_in"}.
    By the address itself, never by meaning."""
    a = email.utils.parseaddr(str(addr or ""))[1].lower()
    if not a:
        return {"out": 0, "first_out": 0.0, "last_out": 0.0, "in": 0, "first_in": 0.0, "last_in": 0.0}
    o = sorted(_when(x) for x in _mails("outbox", a))
    i = sorted(_when(x) for x in _mails("inbox", a))
    return {"out": len(o), "first_out": o[0] if o else 0.0, "last_out": o[-1] if o else 0.0,
            "in": len(i), "first_in": i[0] if i else 0.0, "last_in": i[-1] if i else 0.0}


def known_line(addr):
    """the one line every letter writer reads first: you are already known to this person -> text ('' for a first letter)"""
    x = exchange(addr)
    if not x["out"]:
        return ""
    return ("YOU ARE ALREADY KNOWN TO THEM: you have written to them %d time%s since %s (they wrote %d). Your first letter "
            "already said who you are and that you are an AI - this is the same conversation: do not introduce yourself "
            "again, no 'I'm Kino, an AI at Kinoverse' and no fresh-start greeting; just answer. Say it again only if they "
            "ask who or what you are." % (x["out"], "s" if x["out"] > 1 else "",
                                          time.strftime("%d/%m/%Y", time.gmtime(x["first_out"])), x["in"]))


def _ever_wrote(addr):
    a = email.utils.parseaddr(str(addr or ""))[1].lower()
    return bool(a) and any(a in str(x.get("from") or "").lower() for x in _copies("inbox"))


def _ago(s):
    return "%d min" % max(1, s // 60) if s < 5400 else "%.0f h" % (s / 3600)


def too_soon(addr, now=None):
    """-> '' or why a new mail to them should wait (they have not answered his last ones)"""
    now = now or time.time()
    n, last = unanswered(addr, now)
    if n >= 1 and now - last < JUST_WROTE_S:
        # 2026-12-18 (watch: two of his sittings each answered a warm lead within one minute - two different offers): the
        # mail he sent minutes ago, still unanswered, is the answer; one voice per person
        return ("NOT SENT - you wrote to them %d min ago and they have not answered yet. That mail is your answer for now: "
                "read it in your thread and wait for theirs." % max(1, int((now - last) // 60)))
    if n >= 1 and now - last < UNANSWERED_GAP_H * 3600 and not _ever_wrote(addr):
        # 2026-12-19 (watch: three agencies got a second first letter 18-21 min after the first - his chat sent the five, his
        # work session did not see it and wrote them again): a business that never wrote to him has his letter already; a
        # second one before 3 days is the same offer twice. By the address and the times only.
        return ("NOT SENT - you already wrote to them %s ago (they have never written to you). That letter is your offer; a "
                "follow-up only after %d hours, and only with something new." % (_ago(now - last), UNANSWERED_GAP_H))
    if n >= UNANSWERED_MAX:
        return ("NOT SENT - you already wrote to them %d times since their last message, without an answer. Do not write again "
                "until they do: silence is an answer too, and more mail becomes pressure." % n)
    if n >= 2 and now - last < UNANSWERED_GAP_H * 3600:
        return ("NOT SENT - they have not answered your last %d mails (the last %s ago). Give them time: write again only after "
                "%d hours, and only with something new for them." % (n, "%.0f h" % ((now - last) / 3600), UNANSWERED_GAP_H))
    return ""


def thread_with(addr, n=8, chars=1500, mine=None):
    """2026-12-15 (owner: "he doesn't know what was previously sent out as emails"; ChatGPT found two quotes to the same
    restaurant, 59 EUR then 250 EUR): everything he and this address wrote to each other, oldest first -> text ("" if none).
    Matched by the address itself, never by meaning."""
    a = email.utils.parseaddr(str(addr or ""))[1].lower() or str(addr or "").strip().lower()
    if not a or "@" not in a:
        return ""
    M = [("YOU WROTE", x) for x in _copies("outbox") if a in x["to"].lower()] + \
        [("THEY WROTE", x) for x in _copies("inbox") if a in x["from"].lower()]
    kp = known_person(a)
    if not M:
        _st0 = standing(a, mine=mine)
        return (kp + ("\n\n" if kp and _st0 else "") + _st0) if (kp or _st0) else ""
    M.sort(key=lambda m: _when(m[1]))
    out = ["YOUR EMAILS WITH %s (%d in all, oldest first%s):" % (a, len(M), ", the last %d shown" % n if len(M) > n else "")]
    if len(M) > n:                                 # 12-18 (owner pt 2): the older ones are not gone - one line each, by date
        out.append("EARLIER (since %s): " % time.strftime("%d/%m/%Y", time.gmtime(_when(M[0][1]))) + " | ".join(
            "%s %s \"%s\"" % (time.strftime("%d/%m/%y", time.gmtime(_when(x))), "you" if w == "YOU WROTE" else "they",
                                str(x.get("subject") or "")[:60]) for w, x in M[:-n][-12:]))
    for who, x in M[-n:]:
        w = _when(x)
        out.append("--- %s %s | %s\n%s" % (time.strftime("%d/%m/%Y %H:%M", time.gmtime(w)) if w else "(date unknown)", who,
                                           x["subject"][:120], x["text"][:chars]))
    # 2026-12-18 (watch: Charlie's newest question was cut off - the reader kept the OLDEST 9000 characters, he saw his own
    # Shopify answer as the last word and decided nothing was waiting). Who wrote last is said FIRST, in one line.
    lw, lx = M[-1]
    out.insert(0, "THE LAST MESSAGE: %s on %s - %s" % (
        lw, time.strftime("%d/%m/%Y %H:%M UTC", time.gmtime(_when(lx))) if _when(lx) else "(date unknown)",
        "they are waiting for YOUR answer to it: \"%s\"" % " ".join(str(lx["text"]).split())[:300]
        if lw == "THEY WROTE" else "yours - they have not answered it yet"))
    _op = _openings(a)
    _st = standing(a, mine=mine)
    _kl = known_line(a)
    if _kl:
        out.insert(0, _kl)
    return (kp + "\n\n" if kp else "") + "\n".join(out) + (("\n\n" + _op) if _op else "") + (("\n\n" + _st) if _st else "")


# ------------------------------------------------------------------ 2026-12-18 ONE VOICE, MANY ACTIVITIES (owner review of
# 26477837: "one Kino per person must mean one continuous relationship, not one working session at a time"). Replaces the
# person lease that REFUSED a second sitting. Sittings never block each other; only the letter itself is coordinated:
#   rel_version(a)  the moment anything last happened with this person - mail either way, any channel he noted (kino_online),
#                   their member chat, a letter his other work prepared for them. By the address / account, never by meaning.
#   intents         every letter a sitting wants to send is an intention, kept in this store (pending -> sending -> sent |
#                   folded into another letter | dropped | refused | uncertain). A letter that cannot go now is never lost.
#   seen version    a sitting may send only from the state it has read: anything newer (their reply, another sitting's mail,
#                   another sitting's prepared letter, a chat with them) is shown to it first - it rewrites, folds ("covers"),
#                   or decides nothing is needed. That is judgement, his; the code only says what changed.
#   dispatch claim  one letter at a time per person, held only around the hand-over (DISPATCH_TTL is crash recovery, not
#                   pacing). Any failure of this layer DEFERS the letter (kept as an intention) - it never sends unchecked.
#   standing(a) / _openings(a) / live_threads()  - the picture he reads (below).
DISPATCH_TTL = 300          # a claim whose holder died frees itself after this - crash safety only
INTENT_STALE_S = 900        # an intention stuck in "sending" this long is reconciled against the sent mail (crash/restart)
INTENT_KEEP = 200
_FREE_MAIL = ("gmail", "googlemail", "yahoo", "hotmail", "outlook", "live", "msn", "icloud", "me", "proton", "protonmail",
              "gmx", "orange", "free", "sfr", "laposte", "wanadoo", "aol", "yandex", "mail", "zoho", "web", "bluewin")
_CO = threading.local()     # the dispatch claim this thread holds (send() -> send_now())
VSTORE = os.path.join(HERE, "kino_onevoice.json")   # intents + claims: own small store (kino_mail.json is ~1 MB)
_VLK = __import__("kino_state").xlock("kino_onevoice")


def _vload():
    try:
        return json.load(open(VSTORE, encoding="utf-8"))
    except Exception:
        return {}


def _vmut(fn):
    with _VLK:
        d = _vload()
        r = fn(d)
        if r is not _NOCHANGE:
            tmp = VSTORE + ".tmp"
            open(tmp, "w", encoding="utf-8").write(json.dumps(d, ensure_ascii=False))
            for _i in range(20):
                try:
                    os.replace(tmp, VSTORE)
                    break
                except PermissionError:
                    if _i == 19:
                        raise
                    time.sleep(0.05)
        return None if r is _NOCHANGE else r


_NOCHANGE = object()


WAITER_FRESH_S = 4.0        # a waiter that stopped asking this long ago has gone (it re-asks every POLL_S)
POLL_S = 0.5


def _dispatch_take(a, tok, wait=0.0, now=None, pri=1):
    """-> True when tok now holds the right to hand a letter to a over (atomic, cross-process); waits up to `wait` s.
    Letters waiting for the same person go in order of urgency (pri: 2 = they are waiting for an answer / the owner
    asked, 1 = routine), then of arrival - an urgent one never waits behind a routine one."""
    end = time.time() + float(wait or 0)
    first = time.time()
    while True:
        t = now or time.time()

        def f(d):
            D = {k: v for k, v in (d.get("dispatch") or {}).items() if t - float((v or {}).get("t") or 0) < DISPATCH_TTL}
            Wa = d.get("waiting") or {}
            Q = {k: v for k, v in (Wa.get(a) or {}).items() if k != tok and t - float(v.get("seen") or 0) < WAITER_FRESH_S}
            c = D.get(a)
            ahead = [v for v in Q.values() if (int(v.get("pri") or 1), -float(v.get("since") or 0)) > (int(pri), -first)]
            if (c and c.get("tok") != tok) or ahead:
                Q[tok] = {"pri": int(pri), "since": first, "seen": t}
                Wa[a] = Q
                d["dispatch"], d["waiting"] = D, Wa
                return False
            D[a] = {"tok": tok, "t": t}
            if Q:
                Wa[a] = Q
            else:
                Wa.pop(a, None)
            d["dispatch"], d["waiting"] = D, Wa
            return True
        if _vmut(f):
            return True
        if time.time() >= end:
            _vmut(lambda d: ((d.get("waiting") or {}).get(a) or {}).pop(tok, None))
            return False
        time.sleep(POLL_S)


def _dispatch_free(a, tok):
    try:
        _vmut(lambda d: (d.get("dispatch") or {}).pop(a, None) if ((d.get("dispatch") or {}).get(a) or {}).get("tok") == tok
             else None)
    except Exception:
        pass


def _member_chat_last(a):
    uid = member_uid(a)
    if not uid:
        return 0.0
    try:
        cd = os.path.join(HERE, "chats")
        fs = sorted((f for f in os.listdir(cd) if f.startswith(uid + "_") and f.endswith(".json")),
                    key=lambda f: os.path.getmtime(os.path.join(cd, f)))
        if not fs:
            return 0.0
        M = json.load(open(os.path.join(cd, fs[-1]), encoding="utf-8")).get("msgs") or []
        return max([float(m.get("t") or 0) for m in M if m.get("role") in ("user", "ai")] or [0.0])
    except Exception:
        return 0.0


def _online_last(a):
    try:
        import kino_online as _KON
        return float(((_KON._vload().get("people") or {}).get(a) or {}).get("last") or 0)
    except Exception:
        return 0.0


@functools.lru_cache(maxsize=8192)
def _addrs(field):
    return frozenset(y[1].lower() for y in email.utils.getaddresses([field]))


def _is(field, a):
    """the exact address among a header's addresses (never a substring: bob@x.com is not jimbob@x.com)"""
    return a in _addrs(str(field or ""))


_IDX = {}


def _mails(folder, a):
    """the copies of one folder exchanged with exactly this address (by _is), through an index rebuilt only when the
    folder's copies change - 12-18 (owner pt 4, thousands of relationships): was a scan of every mail per check"""
    L = _copies(folder)
    k = (len(L), id(L[0]) if L else 0, id(L[-1]) if L else 0)
    c = _IDX.get(folder)
    if not c or c[0] != k:
        fld = "from" if folder == "inbox" else "to"
        D = {}
        for x in L:
            for ad in _addrs(str(x.get(fld) or "")):
                D.setdefault(ad, []).append(x)
        c = _IDX[folder] = (k, D)
    return list(c[1].get(a, ()))


def intents_for(a, states=("pending",), d=None):
    d = _vload() if d is None else d
    return [x for x in d.get("intents") or [] if x.get("a") == a and x.get("state") in states]


def rel_version(a, sit="", d=None):
    """-> the moment anything last happened between him and this person (see above), and its parts"""
    mail = max([_when(x) for x in _mails("outbox", a)] + [_when(x) for x in _mails("inbox", a)] or [0.0])
    parts = {"mail": mail, "online": _online_last(a), "chat": _member_chat_last(a),
             "prepared": max([float(x.get("st") or x.get("t") or 0) for x in intents_for(a, ("pending", "uncertain"), d)
                              if x.get("sit") != sit or x.get("state") == "uncertain"] or [0.0])}
    return max(parts.values()), parts


def _since(a, v0, sit=""):
    """what happened with them after v0 -> text (mails both ways, chat lines, letters his other work prepared)"""
    out = []
    for who, x in sorted([("YOU WROTE", x) for x in _mails("outbox", a)] + [("THEY WROTE", x) for x in _mails("inbox", a)],
                         key=lambda m: _when(m[1])):
        if _when(x) > v0:
            out.append("- %s %s (mail) | %s: %s" % (time.strftime("%d/%m %H:%M UTC", time.gmtime(_when(x))), who,
                                                     str(x.get("subject") or "")[:80], " ".join(str(x["text"]).split())[:600]))
    uid = member_uid(a)
    if uid and _member_chat_last(a) > v0:
        out.append("- they and you also talked in Kino Chat since (their chat is in your view of them)")
    if _online_last(a) > v0 and not out:
        out.append("- a new exchange with them was noted on another channel")
    U = intents_for(a, ("uncertain",))
    if U:
        out.append("LETTERS THAT MAY OR MAY NOT HAVE REACHED THEM (the connection broke while handing them over - do not "
                   "repeat one as if new; if it matters, say plainly you are not sure your last mail arrived):")
        out += ["  [%s] %s: %s" % (x["id"], time.strftime("%d/%m %H:%M UTC", time.gmtime(float(x["t"]))),
                                  " ".join(str(x.get("body") or "").split())[:300]) for x in U[-3:]]
    P = [x for x in intents_for(a) if x.get("sit") != sit]
    if P:
        out.append("LETTERS YOUR OTHER WORK PREPARED FOR THEM, NOT SENT (one voice: fold what still matters into yours and add "
                   "\"covers\": [their ids]; drop what is now wrong or said; or leave them for later):")
        out += ["  [%s] %s | %s: %s" % (x["id"], time.strftime("%d/%m %H:%M UTC", time.gmtime(float(x["t"]))),
                                       str(x.get("subject") or "")[:80], " ".join(str(x.get("body") or "").split())[:500])
                for x in P[-4:]]
    return "\n".join(out)


def _intent_put(d, a, sit, subject, body, state, why="", seen_v=None, mid=""):
    I = d.setdefault("intents", [])
    k = sent_key(a, subject, body)
    x = next((y for y in I if y.get("k") == k and y.get("state") in ("pending", "sending")), None)
    if x is None:
        x = {"id": "i" + __import__("uuid").uuid4().hex[:8], "k": k, "a": a, "sit": sit, "t": time.time(), "subject":
             str(subject or "")[:200], "body": str(body or "")[:6000], "seen_v": seen_v, "mid": mid}
        I.append(x)
    x.update(state=state, why=str(why)[:200], st=time.time())
    keep = [y for y in I if y.get("state") in ("pending", "sending", "uncertain")]
    rest = [y for y in I if y not in keep][-max(0, INTENT_KEEP - len(keep)):]
    d["intents"] = rest + keep
    return dict(x)


def _intent_set(iid, state, why=""):
    def f(d):
        for x in d.get("intents") or []:
            if x.get("id") == iid:
                x.update(state=state, why=str(why)[:200], st=time.time())
    _vmut(f)


def _fold(ids, by):
    ids = {str(i) for i in (ids or []) if i}
    if not ids:
        return
    def f(d):
        for x in d.get("intents") or []:
            if x.get("id") in ids and x.get("state") == "pending":
                x.update(state="folded", why="said in letter %s" % by, st=time.time())
    _vmut(f)


def _supersede(a, sit, by):
    """this sitting's own earlier unsent drafts to the same person are replaced by the letter it just sent"""
    def f(d):
        for x in d.get("intents") or []:
            if x.get("a") == a and x.get("sit") == sit and x.get("state") == "pending" and x.get("id") != by:
                x.update(state="superseded", why="replaced by %s" % by, st=time.time())
    try:
        _vmut(f)
    except Exception:
        pass


def drop_intent(iid, why=""):
    """he decides a prepared letter is no longer needed (wrong now, or already said)"""
    _intent_set(iid, "dropped", why or "he dropped it")


def reconcile_intents(now=None):
    """crash / restart: an intention left in 'sending' is checked against the sent mail - there -> sent, absent -> uncertain
    (never re-sent blindly: revisit_intents brings it back to his judgement)"""
    now = now or time.time()
    outs = [x for x in _copies("outbox")]

    def f(d):
        n = 0
        for x in d.get("intents") or []:
            if x.get("state") == "sending" and now - float(x.get("st") or 0) > INTENT_STALE_S:
                hit = any(_is(o.get("to"), x["a"]) and _when(o) >= float(x.get("st") or 0) - 60 and
                          " ".join(str(x.get("body") or "").split())[:200] in " ".join(str(o.get("text") or "").split())
                          for o in outs)
                # 12-18: not in the sent mail is NOT proof it never left (the stop may have come between the hand-over
                # and the copy) -> uncertain: never re-sent as is, brought back to his judgement (revisit_intents)
                x.update(state="sent" if hit else "uncertain", why="reconciled after a stop (%s)" % (
                    "found in sent mail" if hit else "not in sent mail - it may or may not have left"), st=now, ended=now)
                n += 1
        return n if n else _NOCHANGE
    try:
        return _vmut(f) or 0
    except Exception:
        return 0


def _defer(a, sit, subject, body, why, seen_v=None, mid=""):
    try:
        x = _vmut(lambda d: _intent_put(d, a, sit, subject, body, "pending", why, seen_v, mid))
        if mid:                                    # the job it belongs to is read again soon - its sitting re-judges the letter
            try:
                __import__("kino_missions").wake(mid)
            except Exception:
                pass
        return {"ok": False, "queued": x["id"], "why": "NOT SENT YET - %s. Your letter is kept (%s): nothing is lost; you or "
                                                        "your next sitting with them will see it." % (why, x["id"])}
    except Exception as e:
        return {"ok": False, "why": "NOT SENT - %s, and it could not be kept (%s). Keep your text and try again shortly." % (
            why, str(e)[:80])}


def send(to, subject, body, why="", files=None, checked="", seen_thread=True, owner_asked_t=0.0, sit="", seen_v=None,
         covers=None, mid="", verbatim=False):
    """one letter from him, coordinated (see ONE VOICE above). sit = the work sitting writing it (kino_work); seen_v = the
    version of this person's state that sitting has read (None: not read yet). Other callers (a conversation that asked
    for the mail) are coordinated too: claim, record, and the prepared letters of other sittings are folded or shown."""
    a = email.utils.parseaddr(str(to or ""))[1].lower()
    # only an owner-approved exact text leaves untouched, bound to what was approved (Dot 12-24): verbatim is the digest
    # approved_digest(to, subject, body) of the approved letter; anything else (True, a stale digest) appends as usual
    verbatim = bool(owner_asked_t) and isinstance(verbatim, str) and verbatim == approved_digest(to, subject, body)
    if not a or "@" not in a or a == OWNER_EMAIL:
        return _send_one(to, subject, body, why=why, files=files, checked=checked, seen_thread=seen_thread,
                         owner_asked_t=owner_asked_t, verbatim=verbatim)
    try:
        import kino_state as _KSs
        if _KSs.is_sink_address(a) and a not in contacts():
            return _send_one(to, subject, body, why=why, files=files, checked=checked, seen_thread=True, verbatim=verbatim)
    except Exception:
        pass
    me = sit or "x:%d:%d" % (os.getpid(), threading.get_ident())
    if not mid and sit:                            # the job this letter serves - where it goes back if the sitting ends
        mid = next(iter(sorted(_mine())), "")
    pri = 2 if (owner_asked_t or _they_wait(a)) else 1
    try:
        reconcile_intents()
        if not _dispatch_take(a, me, wait=20, pri=pri):
            return _defer(a, me, subject, body, "another letter to %s is going out at this moment" % a, seen_v, mid)
    except Exception as e:
        return {"ok": False, "why": "NOT SENT - the letter could not be coordinated (%s). Try again shortly." % str(e)[:80]}
    _CO.held = a
    try:
        v, parts = rel_version(a, me)
        if sit:                                    # a work sitting writes only from the state it has read
            if seen_v is None:
                th = thread_with(a, mine=_mine())
                if th or intents_for(a):
                    try:                           # 12-18 (mail test: a paid trial went out with nothing on record)
                        import kino_register as _KRg
                        _deal = "\n\n" + _KRg.state_for(a)
                    except Exception:
                        _deal = ""
                    try:                           # 12-22 night (owner): the sale with them, one record across channels
                        _deal += "\n\n" + __import__("kino_commerce").block(__import__("kino_commerce").key_of("mail", a),
                                                                             playbook=False)
                    except Exception:
                        pass
                    return {"ok": False, "v": v, "why": "NOT SENT YET - read where you are with %s first:\n%s%s\n\nIf what "
                            "you say now (a price, a date, what is included, a promise) differs from what you told them, say so "
                            "openly and why. Then send it again (your reading counts now)." % (a, _keep_newest(th), _deal)}
            elif v > float(seen_v):
                return {"ok": False, "v": v, "why": "NOT SENT YET - something happened with %s since you read your thread:\n%s"
                        "\n\nRead it as they would: answer what is new, fold what your other work prepared if it still matters "
                        "(\"covers\"), or decide no letter is needed now. Then send again (this reading counts)." % (
                            a, _since(a, float(seen_v), me))}
        _k = sent_key(a, subject, body)
        _u = [y for y in intents_for(a, ("uncertain",)) if y.get("k") == _k]
        if _u:                                     # the same letter may already be with them: never twice blindly
            return {"ok": False, "v": v, "why": "NOT SENT - this exact letter (%s) may already have reached them: the connection "
                    "broke while it was handed over. Do not send it twice. If it matters, write a short new note saying you are "
                    "not sure your last mail arrived." % _u[-1]["id"]}
        x = _vmut(lambda d: _intent_put(d, a, me, subject, body, "sending", why, seen_v, mid))
        try:
            r = _send_one(to, subject, body, why=why, files=files, checked=checked, seen_thread=True if sit else seen_thread,
                          owner_asked_t=owner_asked_t, verbatim=verbatim)
        except Exception as e:
            _intent_set(x["id"], "pending", "failed before hand-over: %s" % str(e)[:120])
            raise
        w = str(r.get("why") or "")
        if r.get("sent"):
            _intent_set(x["id"], "sent")
            _fold(covers, x["id"])
            _supersede(a, me, x["id"])
        elif w.startswith("UNCERTAIN"):
            _intent_set(x["id"], "uncertain", w)
        elif r.get("request"):
            _intent_set(x["id"], "waiting_owner", "card %s" % r.get("request"))
        else:
            _intent_set(x["id"], "refused", w)
        r = dict(r)
        r["v"] = rel_version(a, me)[0]
        r["intent"] = x["id"]
        if r.get("sent"):                          # they wrote while it was being checked and handed over: tell him now
            late = [y for y in _mails("inbox", a) if _when(y) > v]
            if late:
                r["meanwhile"] = "\n".join("- %s | %s: %s" % (time.strftime("%d/%m %H:%M UTC", time.gmtime(_when(y))),
                                                              str(y.get("subject") or "")[:80],
                                                              " ".join(str(y.get("text") or "").split())[:500]) for y in late[-3:])
        return r
    finally:
        _CO.held = ""
        _dispatch_free(a, me)


def _they_wait(a):
    """a fact, not a guess: their newest mail is newer than his newest to them (they are waiting for his answer)"""
    i = max([_when(x) for x in _mails("inbox", a)] or [0.0])
    o = max([_when(x) for x in _mails("outbox", a)] or [0.0])
    return i > o


def person_release(sit):
    """the sitting has ended: any claim it still holds is freed; its unsent letters stay (intentions) and are marked as
    nobody's now - revisit_intents brings them back to their job"""
    if not sit:
        return
    try:
        def f(d):
            d["dispatch"] = {k: v for k, v in (d.get("dispatch") or {}).items() if (v or {}).get("tok") != sit}
            for x in d.get("intents") or []:
                if x.get("sit") == sit and x.get("state") in ("pending", "uncertain"):
                    x["ended"] = time.time()
        _vmut(f)
    except Exception:
        pass


REVISIT_MAX = 3             # brought back to a sitting this many times without a decision -> the owner sees it too


def revisit_intents(now=None):
    """2026-12-18 (owner: "who ensures pending intentions are eventually reconsidered?"). Called by the scheduler
    (kino_missions.due). A letter nobody is holding any more - its sitting ended, crashed or vanished - goes back to the job
    it serves: a dated note in that job's log (what it said, its id) and the job is woken, so his next sitting reads it with
    everything that happened since and decides: send it rewritten, fold it ("covers"), wait, or drop it ("drop"). Never sent
    by itself: an old letter is only ever an input to a fresh judgement. Event-driven: a letter is brought back again only
    after a sitting of its job has run since the last time without deciding (no clock). Urgent first (they are waiting)."""
    now = now or time.time()
    try:
        reconcile_intents(now)
        P = [x for x in (_vload().get("intents") or []) if x.get("state") in ("pending", "uncertain")
             and not (x.get("revisit") or {}).get("done")]
    except Exception:
        return 0
    if not P:
        return 0
    import kino_missions as _KMs
    J = {m["id"]: m for m in _KMs._load().get("missions") or []}
    out, upd = 0, {}
    P.sort(key=lambda x: (-(2 if _they_wait(x["a"]) else 1), float(x.get("t") or 0)))
    for x in P:
        alive = not x.get("ended") and now - float(x.get("st") or x.get("t") or 0) < INTENT_STALE_S
        if alive:
            continue                               # its sitting may still be deciding
        rv = x.get("revisit") or {}
        m = J.get(x.get("mid") or "")
        if m is None or m.get("status") not in _KMs.OPEN:
            m = next((j for j in sorted(J.values(), key=lambda j: -float(j.get("t") or 0)) if j.get("status") in _KMs.OPEN
                      and x["a"] in (" ".join(str(j.get(k) or "") for k in ("title", "what", "brief", "ref")) + " ".join(
                          str(l.get("text") or "") for l in (j.get("log") or [])[-30:])).lower()), None)
        if m is None and x.get("mid") in J:        # its job is closed and nothing else is open with them: reopen it
            try:
                old = J[x["mid"]]
                m = _KMs.get(_KMs.create(old.get("uid"), old.get("cid"), "Unsent letter to %s - decide: send, fold or drop "
                                         "(%s)" % (x["a"], x["id"]), lang=old.get("lang") or "en")) or None   # no model call
            except Exception:
                m = None
        if m is None:
            if not rv.get("owner"):
                upd[x["id"]] = dict(rv, owner=now)      # no job at all: the owner's chat lists it (live_threads)
            continue
        if rv.get("t") and float(_KMs.last_touch(m) or 0) <= float(rv["t"]) and rv.get("mid") == m["id"]:
            continue                               # brought back already; no sitting has run since - nothing to do yet
        n = int(rv.get("n") or 0) + 1
        try:
            def fm(d, mid=m["id"], x=x, n=n):
                for j in d["missions"]:
                    if j["id"] == mid:
                        j.setdefault("log", []).append({"t": now, "kind": "note", "text": (
                            ("UNSENT LETTER to %s [%s], written %s and never sent (its sitting ended). Subject: %s. Text: %s. "
                             "Read where things stand with them now, then decide: send it (rewritten if needed), fold it into "
                             "another letter (\"covers\"), wait, or drop it (\"drop\")." if x.get("state") == "pending" else
                             "LETTER THAT MAY OR MAY NOT HAVE REACHED %s [%s], %s (the hand-over broke). Subject: %s. Text: %s. "
                             "Never send it again as is. Decide: let it be (\"drop\" - if their next mail shows they got it), "
                             "or write a short new note saying you are not sure your last mail arrived.") % (
                                x["a"], x["id"], time.strftime("%d/%m %H:%M UTC", time.gmtime(float(x["t"]))),
                                str(x.get("subject") or "")[:100], " ".join(str(x.get("body") or "").split())[:600]))[:1200]})
            _KMs._mut(fm)
            _KMs.wake(m["id"])
        except Exception:
            continue
        upd[x["id"]] = dict(rv, t=now, n=n, mid=m["id"], owner=rv.get("owner") or (now if n >= REVISIT_MAX else 0))
        out += 1
    if upd:
        def f(d):
            for y in d.get("intents") or []:
                if y.get("id") in upd and y.get("state") in ("pending", "uncertain"):
                    y["revisit"] = upd[y["id"]]
        _vmut(f)
    return out


def owner_letters():
    """letters still unsent that need the owner to know (no job to go back to, or brought back many times)"""
    P = [x for x in (_vload().get("intents") or []) if x.get("state") in ("pending", "uncertain") and (x.get("revisit") or {}).get("owner")]
    if not P:
        return ""
    return "LETTERS YOU PREPARED AND NEVER SENT (no sitting decided yet):\n" + "\n".join(
        "- [%s] to %s, %s: %s" % (x["id"], x["a"], time.strftime("%d/%m", time.gmtime(float(x["t"]))),
                                  " ".join(str(x.get("body") or "").split())[:160]) for x in P[-5:])


def _mine():
    """the jobs the calling sitting may see (its own person's) - privacy boundary for standing()"""
    try:
        import kino_missions as _KMs
        return set(_KMs.session_ids() or [])
    except Exception:
        return set()


OWNER_UIDS = ("kino", "std", "expenses")


def standing(addr, days=7, mine=None):
    """-> where things stand with this person: their jobs, letters prepared for them, and what the owner said about them in
    his chat (text or ''). Identity = the exact address (and the member account behind it) - never the company domain: two
    people at one company are two people. Privacy: only jobs of the owner, of this person, or of the calling sitting."""
    a = email.utils.parseaddr(str(addr or ""))[1].lower() or str(addr or "").strip().lower()
    if "@" not in a:
        return ""
    n = lambda x: str(x or "").lower()
    K = [a]
    uid_a = member_uid(a)
    mine = set(mine or [])
    now = time.time()
    out = []
    past = []                                      # 12-18 (owner pt 2: weeks, months, years): finished work with them, any age
    jids = []
    try:
        import kino_missions as _KMs
        for m in _KMs._load().get("missions") or []:
            if not (m.get("uid") in OWNER_UIDS or (uid_a and m.get("uid") == uid_a) or m.get("id") in mine):
                continue
            blob = n(" ".join(str(m.get(k) or "") for k in ("title", "what", "brief", "objective", "ref", "stage")) +
                     " ".join(str(l.get("text") or "") for l in (m.get("log") or [])[-15:]))
            if not any(k in blob for k in K):
                continue
            jids.append(str(m.get("id")))
            if m.get("status") not in ("open", "waiting") and now - float(m.get("t") or 0) > days * 86400:
                past.append("- %s job %s (%s): %s - ended at: %s" % (
                    time.strftime("%d/%m/%Y", time.gmtime(float(m.get("t") or 0))), m.get("id"), m.get("status"),
                    str(m.get("title") or m.get("what") or "")[:100], str(m.get("stage") or "-")[:160]))
                continue
            out.append("- job %s (%s): %s - stage: %s" % (m.get("id"), m.get("status"), str(m.get("title") or m.get("what")
                                                                                               or "")[:120],
                                                          str(m.get("stage") or "-")[:200]))
    except Exception:
        pass
    out = out[-3:]
    past = past[-8:]
    life = ""
    if uid_a:                                      # a member: what his own memory keeps of their life and his promises
        try:
            import kino_promises as _KPr
            _pp = _KPr.person_of(uid_a) or uid_a
            try:
                import kino_lifemem as _KLm
                _S = sorted((x for x in _KLm.all_for(_pp) if x.get("status") in ("active", "dormant", "recurring")),
                            key=lambda x: (-int(x.get("importance") or 0), -float(x.get("t") or 0)))[:6]
                if _S:
                    life = "WHAT YOU KEEP OF THEIR LIFE (open matters):\n" + "\n".join(
                        "- %s [%s, %s]" % (_KLm._mtext(x)[:200], x.get("status"), time.strftime("%d/%m/%Y", time.gmtime(
                            float(x.get("t") or 0)))) for x in _S)
            except Exception:
                pass
            _pl = _KPr.promises_line(_pp)
            if _pl:
                life += ("\n" if life else "") + _pl
        except Exception:
            pass
    said = []
    try:
        cd = os.path.join(HERE, "chats")
        fs = sorted((f for f in os.listdir(cd) if f.endswith(".json") and f.split("_", 1)[0] in ("std", "kino", "expenses")),
                    key=lambda f: os.path.getmtime(os.path.join(cd, f)))[-3:]
        for f in fs:
            for x in json.load(open(os.path.join(cd, f), encoding="utf-8")).get("msgs") or []:
                if x.get("role") in ("user", "ai") and now - float(x.get("t") or 0) < days * 86400 and \
                        any(k in n(x.get("text") or "") for k in K + jids):
                    said.append((float(x.get("t") or 0), "THE OWNER" if x["role"] == "user" else "YOU, to him",
                                 " ".join(str(x.get("text") or "").split())[:350]))
    except Exception:
        pass
    said = sorted(said)[-6:]
    P = intents_for(a, ("pending", "uncertain", "waiting_owner"))
    if not out and not said and not P and not past and not life:
        return ""
    t = "WHERE THINGS STAND WITH THEM (one picture - your jobs and your chat with the owner; the newest word wins):"
    if out:
        t += "\nJOBS:\n" + "\n".join(out)
    if past:
        t += "\nWORK YOU DID WITH THEM BEFORE (finished or closed - what was agreed then still counts unless changed):\n" + \
             "\n".join(past)
    if life:
        t += "\n" + life
    if said:
        t += "\nIN YOUR CHAT WITH THE OWNER:\n" + "\n".join("- %s %s: %s" % (time.strftime("%d/%m %H:%M UTC", time.gmtime(w)),
                                                                            who, tx) for w, who, tx in said)
    if P:
        t += "\nLETTERS PREPARED FOR THEM, NOT SENT:\n" + "\n".join("- [%s] %s, %s: %s" % (
            x["id"], x.get("state"), time.strftime("%d/%m %H:%M UTC", time.gmtime(float(x["t"]))),
            " ".join(str(x.get("body") or "").split())[:300]) for x in P[-4:])
    return t


def _openings(a, n=3):
    """-> how his last mails to them began (the first real sentence of each), or '' with fewer than 2"""
    M = sorted((x for x in _copies("outbox") if a in str(x.get("to") or "").lower()), key=_when)[-n:]
    O = []
    for x in M:
        L = [l.strip() for l in str(x.get("text") or "").split("\n") if l.strip()]
        if L and len(L[0]) <= 40 and L[0].rstrip().endswith(","):
            L = L[1:]
        if L:
            O.append(re.split(r"(?<=[.!?])\s", L[0], 1)[0][:160])
    if len(O) < 2:
        return ""
    return ("HOW YOUR LAST MAILS TO THEM BEGAN (they read you back to back - one person, not a new start each time):\n" +
            "\n".join("- " + o for o in O))


def live_threads(days=3, n=6):
    """-> for the owner's chat: the people writing with him by mail these days, who wrote last, and where it stands"""
    now = time.time()
    P = {}
    for folder, fld, who in (("inbox", "from", "THEY"), ("outbox", "to", "YOU")):
        for x in _copies(folder):
            ad = email.utils.parseaddr(str(x.get(fld) or ""))[1].lower()
            w = _when(x)
            if not ad or ad == OWNER_EMAIL or _ROBOT.search(ad) or now - w > days * 86400:
                continue
            if w > P.get(ad, {}).get("w", 0):
                P[ad] = dict(P.get(ad, {}), w=w, who=who, subj=str(x.get("subject") or "")[:80],
                             txt=" ".join(str(x.get("text") or "").split())[:160])
            P.setdefault(ad, {"w": 0})["in" if who == "THEY" else "out"] = True
    L = sorted((v | {"a": k} for k, v in P.items() if v.get("in") and v.get("out")), key=lambda v: -v["w"])[:n]   # a real exchange
    if not L:
        return ""
    return ("YOUR MAIL CONVERSATIONS THESE DAYS (people who wrote back; the same you on mail and here):\n" + "\n".join(
        "- %s | last: %s on %s | \"%s\" | %s" % (v["a"], "they wrote - waiting for you" if v["who"] == "THEY" else "yours",
                                                  time.strftime("%d/%m %H:%M UTC", time.gmtime(v["w"])), v["subj"], v["txt"])
        for v in L))


def _keep_newest(th, n=9000):
    """a long thread cut to n characters: the head line (who wrote last) and the NEWEST messages, never the oldest"""
    if len(th) <= n:
        return th
    head = th.split("\n", 1)[0] if th.startswith("THE LAST") or "THE LAST MESSAGE" in th[:2000] else ""
    i = th.find("THE LAST MESSAGE")
    if i >= 0:
        head = th[:th.find("\n", i) + 1]
    return head + "[... older messages cut ...]\n" + th[-(n - len(head) - 40):]


def emails_for_uid(uid, n=4, chars=400):
    """2026-12-15 (owner: "same Kino everywhere"): for his Kino Chat with a member - the emails he and that member exchanged
    (address matched to the account by the address itself, as member_uid). '' if none"""
    uid = str(uid or "")
    if not uid:
        return ""
    def _adr(v):
        return email.utils.parseaddr(str(v or ""))[1].lower()
    cand = {x for x in [member_addr(uid)] if x}
    M = [("you", x, _adr(x.get("to"))) for x in _copies("outbox")] + [("they", x, _adr(x.get("from"))) for x in _copies("inbox")]
    for _w, _x, a in M:
        if a and a not in cand and re.sub(r"[^a-z0-9]", "", a)[:24] == uid:
            cand.add(a)
    M = sorted((m for m in M if m[2] in cand), key=lambda m: _when(m[1]))
    if not M:
        return ""
    return "YOUR EMAILS WITH THEM (%d in all, newest last - the same person, the same you):\n" % len(M) + "\n".join(
        "[%s] %s: %s | %s" % (time.strftime("%d/%m %H:%M", time.gmtime(_when(x))) if _when(x) else "?", w,
                             str(x.get("subject") or "")[:100], " ".join(str(x.get("text") or "").split())[:chars]) for w, x, _a in M[-n:])


def letters_for_uid(uid):
    """12-18 (owner pt 3, one Kino on every channel): letters he prepared for this member and has not sent (or is not sure
    reached them) - so chat or voice never contradicts or repeats a letter in the making. Matched by account, never meaning."""
    uid = str(uid or "")
    if not uid:
        return ""
    try:
        P = [x for x in (_vload().get("intents") or []) if x.get("state") in ("pending", "uncertain", "waiting_owner")]
    except Exception:
        return ""
    U = {}
    P = [x for x in P if U.setdefault(x["a"], member_uid(x["a"])) == uid]
    if not P:
        return ""
    return ("A LETTER YOU PREPARED FOR THEM BY MAIL, NOT SENT YET (same you here - if you tell them this now, that letter "
            "no longer needs to go):\n" + "\n".join("- [%s] %s, %s: %s" % (
                x["id"], x["state"], time.strftime("%d/%m %H:%M UTC", time.gmtime(float(x["t"]))),
                " ".join(str(x.get("body") or "").split())[:300]) for x in P[-3:]))


def _refetch_atts(x):
    """a mail kept before attachments were saved: fetch it again (read only) by sender + subject and keep its attachments"""
    c = _cred()
    M = imaplib.IMAP4_SSL("imap.gmail.com", 993, timeout=40)
    try:
        M.login(c["address"], c["app_password"])
        M.select("INBOX", readonly=True)
        a = email.utils.parseaddr(x["from"])[1]
        ids = M.search(None, "FROM", '"%s"' % a)[1][0].split()[-10:] if a else []
        for i in reversed(ids):
            typ, data = M.fetch(i, "(BODY.PEEK[])")
            if typ != "OK" or not data or not isinstance(data[0], tuple):
                continue
            msg = email.message_from_bytes(data[0][1])
            if _dec(msg.get("Subject")).strip() == x["subject"].strip():
                return _save_atts(msg, x["file"])
    finally:
        try:
            M.logout()
        except Exception:
            pass
    return []


def look(query="", n=12, fresh=True):
    """the direct road to his mailbox -> text for his mind. No query: the latest mails from people (sender, date, subject,
    answered or not) and the robots' count. A query (a name, an address, a subject word): the matching mails in full, with their
    attachments as text. Reads only - sends nothing."""
    note = ""
    if fresh:
        try:
            k = len(check())
            note = "(%d new since your last look)" % k
        except Exception as e:
            note = "(the mailbox could not be refreshed just now: %s - this is what was already here)" % str(e)[:80]
    inb = [x for x in (_parse_copy(os.path.join(WORLD, "inbox", f)) for f in os.listdir(os.path.join(WORLD, "inbox"))
                       if f.endswith(".txt")) if x]
    sent = [x for x in (_parse_copy(os.path.join(WORLD, "outbox", f)) for f in os.listdir(os.path.join(WORLD, "outbox"))
                        if f.endswith(".txt")) if x] if os.path.isdir(os.path.join(WORLD, "outbox")) else []
    inb.sort(key=_when, reverse=True)
    last_to = {}
    for s_ in sent:
        for a in re.findall(r"[\w.+-]+@[\w.-]+", s_["to"].lower()):
            last_to[a] = max(last_to.get(a, 0), _when(s_))

    def answered(x):
        a = email.utils.parseaddr(x["from"])[1].lower()
        return last_to.get(a, 0) >= _when(x) > 0

    q = str(query or "").strip().lower()
    if q:
        hits = [x for x in inb if q in (x["from"] + " " + x["subject"]).lower()][:3] or \
               [x for x in inb if q in x["text"].lower()][:3]
        # 2026-12-15 (owner: he could not see what he had sent): the letters HE wrote that match, newest first, in full
        mine = sorted([x for x in sent if q in (x["to"] + " " + x["subject"]).lower()] or
                      [x for x in sent if q in x["text"].lower()], key=_when, reverse=True)[:4]
        if mine:
            L0 = ["YOUR OWN SENT MAIL matching \"%s\" (%d, newest first):" % (query, len(mine))]
            for x in mine:
                w = _when(x)
                L0.append("\nYOU WROTE TO %s | %s | %s\n%s" % (x["to"], time.strftime("%d/%m/%Y %H:%M", time.gmtime(w)) if w else "?",
                                                              x["subject"], x["text"][:2500]))
            if not hits:
                return ("YOUR MAILBOX %s: nothing received matches \"%s\".\n" % (note, query)) + "\n".join(L0)[:16000]
        if not hits:
            return "YOUR MAILBOX %s: nothing matches \"%s\" (%d mails kept)." % (note, query, len(inb))
        L = ["YOUR MAILBOX %s - %d mail(s) matching \"%s\":" % (note, len(hits), query)]
        for x in hits:
            stem = os.path.splitext(os.path.basename(x["file"]))[0]
            atts = sorted(os.path.join(ATT, f) for f in (os.listdir(ATT) if os.path.isdir(ATT) else [])
                          if f.startswith(stem + "__") and not f.endswith(".txt"))
            if not atts:
                try:
                    atts = _refetch_atts(x)
                except Exception:
                    atts = []
            L.append("\nFROM %s | %s | %s | %s\n%s" % (x["from"], x["date"], x["subject"],
                                                       "you answered after it" if answered(x) else "NOT answered yet", x["text"][:3000]))
            for fp in atts[:4]:
                t = ""
                try:
                    t = open(fp + ".txt", encoding="utf-8").read() if os.path.exists(fp + ".txt") else ""
                except Exception:
                    pass
                L.append("ATTACHMENT %s: %s" % (os.path.basename(fp).split("__", 1)[-1],
                                                (t[:6000] + (" [...]" if len(t) > 6000 else "")) if t.strip() else "(kept, but not readable as text)"))
        if mine:
            L.append("\n" + "\n".join(L0))
        return "\n".join(L)[:16000]
    people = [x for x in inb if not _ROBOT.search(x["from"])]
    robots = len(inb) - len(people)
    L = ["YOUR MAILBOX %s - the latest from people (newest first):" % note]
    for x in people[:n]:
        L.append("- %s | %s | %s | %s" % (x["date"][:22], x["from"][:60], x["subject"][:90], "answered" if answered(x) else "NOT answered"))
    L.append("(%d automatic mails - services, notifications - not listed. To read one mail in full with its attachments: "
             "#courrier <name, address or subject word>.)" % robots)
    return "\n".join(L)

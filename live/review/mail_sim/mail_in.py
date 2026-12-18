"""Simulated client email -> Kino's real mailbox path (2026-12-18, owner: "a simulated real conversation with Kino that tests
his ability to communicate through emails, a Kiwi web client kind of client").

The client is FICTIONAL (a sandbox address: kino_state.is_sink_address). Their mail is handed to Kino exactly as
kino_mail.check() hands a new Gmail message on: a copy in his inbox folder, the store's "received" list, the contact
allowed, the cross-channel note (kino_online), the sales hook, and the same "AN EMAIL ARRIVED" urge the app's _mail_look
adds. Only the IMAP fetch is skipped. Kino is not told it is a test. His answers go through the whole sending path and are
caught at the hand-over by the sandbox (review/catalogue/sink/mail.jsonl) - nothing reaches the internet.

    python mail_in.py <from "Name <addr>"> <subject> <body file>
"""
import email.utils
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "robots"))
import kino_mail as KM          # noqa: E402
import kino_state as KS         # noqa: E402


def deliver(frm, subject, text):
    a = email.utils.parseaddr(frm)[1].lower()
    if not KS.is_sink_address(a):
        raise SystemExit("refused: %s is not a sandbox address" % a)
    now = time.time()
    mid = "<sim%d.%s@%s>" % (int(now * 1000), os.getpid(), a.split("@")[1])
    date = email.utils.formatdate(now, localtime=False, usegmt=True)
    item = {"id": mid[-60:], "from": frm, "subject": subject, "date": date, "text": " ".join(text.split())[:4000], "t": now,
            "auth_gmail": False, "text_lines": text[:6000], "auth": ""}
    fn = os.path.join(KM.WORLD, "inbox", "%s_%s.txt" % (time.strftime("%Y%m%d_%H%M%S"), re.sub(r"\W+", "", mid)[-12:]))
    open(fn, "w", encoding="utf-8").write("From: %s\nDate: %s\nSubject: %s\n\n%s\n" % (frm, date, subject, text))

    def f(d):
        d["seen"] = (d.get("seen") or []) + [mid]
        d.setdefault("received", []).append(item)
        d["received"] = d["received"][-100:]
    KM._mut(f)
    KM._log("IN from %s | %s" % (frm, subject[:120]))
    try:
        import kino_sales as KSL
        KSL.on_mail(a, subject, item["text"])
    except Exception:
        pass
    KM.allow(a)
    try:
        import kino_online as KON
        KON.note(a, "email", "%s - %s" % (subject, item["text"][:300]), "in", "mail:" + item["id"], kind="reply")
    except Exception:
        pass
    import kino_urge as KU          # the same words the app's _mail_look gives him
    KU.add("kino", "AN EMAIL ARRIVED - in your own mailbox, from %s, subject «%s»: %s" % (frm[:80], subject[:120], item["text"][:500]))
    return fn


if __name__ == "__main__":
    frm, subj, bf = sys.argv[1], sys.argv[2], sys.argv[3]
    print(deliver(frm, subj, open(bf, encoding="utf-8").read().strip()))

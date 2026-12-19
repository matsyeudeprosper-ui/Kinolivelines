"""kino_mail_autoapprove.py (2026-12-19, owner: "Kino can send emails without my approval going forward ... you Claude review
his e-mails for some days")

Until the app restarts with the mail_without_card switch inside kino_mail, a letter to someone new still becomes an
approval card. This runs from the 2-minute coordination poll (its own process, no restart): when the owner's switch
mail_without_card is on, each waiting email card gets the same second-mind check a letter to a known contact gets; passed
-> approved as "claude-review" (kino_hands.decide sends it and allows the address), failed -> left waiting for the owner.
Every letter that leaves this way is noted in kino_mail_review.jsonl for Claude's review.
"""
import json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
LOG = os.path.join(HERE, "kino_mail_autoapprove.log")


def _log(s):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(time.strftime("%m-%d %H:%M:%S ") + s + "\n")


def run(check=None, decide=None, load=None):
    import kino_mail as KM, kino_hands as KH
    if not KM.mail_free():
        return 0
    n = 0
    for r in (load or KH._rload)():
        if r.get("kind") != "email" or r.get("status") != "waiting":
            continue
        try:
            m = json.loads(r.get("command") or "{}")
        except Exception:
            continue
        ok, why = (check or KM._check)("EMAIL to %s\nSubject: %s\n\n%s" % (m.get("to"), m.get("subject"), m.get("body")))
        if not ok:
            _log("KEPT %s for the owner - the check said: %s" % (r.get("id"), str(why)[:200]))
            continue
        (decide or KH.decide)(r["id"], True, by="claude-review", note="owner 12-19: emails without approval, Claude reviews")
        KM.review_note(m.get("to"), m.get("subject"), m.get("body"), "card auto-approved")
        _log("SENT %s to %s | %s" % (r.get("id"), m.get("to"), str(m.get("subject"))[:120]))
        n += 1
    return n


if __name__ == "__main__":
    run()

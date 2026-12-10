"""lifemem_backfill.py - 2026-12-10 (owner: "yes do it"): life memory only fills from reads made after it started, so a
member's first days (one member: her CV on 12-04, memory from 12-05) were never in it. This reads each member's chats
from BEFORE their first stored item, in windows of 14 messages (the live reader's view), with the live reader's prompt
and model, and stores what it finds at the time it happened (now = the window's end).
Old events: no "upcoming" follow-up is created for a window older than 3 days (no "how did it go?" weeks later).
Build lane: eval allowance (plan only, never cash). Usage: python review/lifemem_backfill.py [--dry] person [person...]"""
import glob, json, os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "robots"))
import eval_allowance as EA
import kino_lifemem as LM
import kino_read as KR
import kino_human3 as KH3
ROB = os.path.join(HERE, "..", "robots")
WIN, STEP = 6, 5          # 14/12 missed her CV: the reader looks at the latest lines of its window


def chats_of(person):
    P = json.load(open(os.path.join(ROB, "persons.json"), encoding="utf-8"))
    out = []
    for f in glob.glob(os.path.join(ROB, "chats", "*.json")):
        try:
            d = json.load(open(f, encoding="utf-8"))
        except Exception:
            continue
        uid = d.get("uid") or os.path.basename(f).rsplit("_", 1)[0]
        if P.get(uid, uid) == person:
            out.append([m for m in d.get("msgs") or [] if m.get("role") in ("user", "ai") and m.get("text")])
    return out


def first_t(person):
    X = LM.all_for(person, include_forgotten=True)
    return min([float(x.get("t0") or 9e18) for x in X] or [9e18])


def windows(person, until=None):
    ft, W = float(until or first_t(person)), []
    for M in chats_of(person):
        pre = [m for m in M if float(m.get("t") or 0) < ft]
        for i in range(0, max(1, len(pre) - 2), STEP):
            w = pre[i:i + WIN]
            if any(m["role"] == "user" for m in w):
                W.append(w)
    return sorted(W, key=lambda w: float(w[-1]["t"]))


def read(person, w):
    import robot_warm as W
    now = float(w[-1]["t"]) + 30
    lth = LM.for_read(person, next((m["text"] for m in reversed(w) if m["role"] == "user"), ""))
    user = "MEASURED CUES: -\nHIS LOCAL HOUR: -\n%s\nTHE LAST EXCHANGES (UTC; now %s):\n%s\n\nJSON only." % (
        ("THEIR THREADS (subjects Kino already carries with them; q-ids = open questions, p-ids = current positions): %s\n" % lth)
        if lth else "", time.strftime("%A %Y-%m-%d %H:%M", time.gmtime(now)), KR._transcript(w, n=WIN))
    j = W.ask_json(KR.SYSTEM, user, models=("opus", "sonnet"), timeout=120, warm=False) or {}
    items = KH3._threads_in(j)
    up = " ".join(str(j.get("upcoming") or "").split())[:160]
    upi = None
    if len(up) >= 6 and time.time() - now < 3 * 86400:
        upi = {"what": up, "due": KH3._due(str(j.get("upcoming_when") or "").lower(), now)}
    ids = LM.from_read(person, items, upcoming=upi, now=now)
    LM.mentioned(person, j.get("mentioned") or [], now)
    return [i for i in ids if i], items


def main():
    dry = "--dry" in sys.argv
    people = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not dry:
        if not EA.ok():
            print("NOT RUN: eval allowance ok=false (%s)" % EA.why()); return 2
        EA.enter()
    s0 = 0 if dry else EA.spent()
    until = next((float(a.split("=", 1)[1]) for a in sys.argv if a.startswith("--until=")), None)
    for p in people:
        W = windows(p, until)
        print("%s: %d windows before %s" % (p, len(W), time.strftime("%m-%d %H:%M", time.gmtime(first_t(p))) if first_t(p) < 9e17 else "-"))
        if dry:
            continue
        for k, w in enumerate(W):
            try:
                ids, items = read(p, w)
                print("  %d/%d %s  %s" % (k + 1, len(W), time.strftime("%m-%d %H:%M", time.gmtime(float(w[-1]["t"]))),
                                          " | ".join("%s:%s" % (i.get("status"), i.get("what")[:50]) for i in items) or "-"), flush=True)
            except Exception as e:
                print("  %d/%d FAIL %s" % (k + 1, len(W), str(e)[:120]), flush=True)
    if not dry:
        print("plan estimate %.2f USD, cash 0" % (EA.spent() - s0))


if __name__ == "__main__":
    sys.exit(main() or 0)

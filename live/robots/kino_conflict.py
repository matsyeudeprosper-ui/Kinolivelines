"""kino_conflict.py (2026-11-03, owner: "a proper engine, not a fixed sentence"). Before he acts on his own, the act is held
up against what the person told him about how they want things (kino_ways) - the way a person pauses with their hand on
the door: "wait - didn't he say not to?".

It is a check of THIS act against THOSE words, not a rule list: a small model reads the act he is about to do and the
person's notebook and answers whether the act goes against one of their instructions, and which. A conflict does not
forbid anything: the act goes to the person as a question (a card to confirm) with the reason in one line, instead of
being done silently. No conflict: the act goes ahead as before. Any act, any field.
"""
import os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

SYSTEM = """You check ONE act Kino is about to do on his own, for a person, against what that person told him about how they want
things done (their notebook). Does the act go AGAINST one of their instructions - a different level, a different moment,
a different size, something they said not to do, or something they said to do differently? Only a real contradiction
counts; an act their words do not cover is NOT a conflict; an act that follows their newest word is NOT a conflict even
if an older word said otherwise.
His OWN WORDS count too (2026-11-03, watch 17:50: "I'm holding off - do you want that wide stop?" went out WITH the order):
if the message he sends with the act says he is holding off, waiting, or asks the person whether / how to do it, or if the act
depends on a question he asked them that is not answered yet, the act goes against his own words - a conflict (with = 'my own
words'; why = what he said vs what the act does). Words that simply announce the act ("taking the sell") are no conflict.
A wrong or rounded NUMBER in how he describes the act (e.g. "about 205 points" when it is 245) is NOT a conflict either - it
does not change what he meant to do; only words saying he will NOT do it now, will wait, or asks them first count.
Before deciding, THINK IT THROUGH STEP BY STEP from the situation (2026-11-04, move 5 - deliberate before a risky act): which
top-chart candle closed and when, which lower-chart candle came after it and its colour, what their rules say for that, which
stop level their rules give and the one in the act, the numbers (distance, risk). Put the steps in "steps".
THEIR DIRECT ORDER OUTRANKS THEIR NOTEBOOK (2026-11-05 15:41 UTC: he wrote "Do me a favour. Take it now" and the order was blocked
on an older rule): if in the last minutes they told him to do this act now ("take it now", "send it", "go", "buy", "flip it"),
it is NOT a conflict - the person decided. A FLIP (the trade the other way after a stop was hit, on a candle close beyond that
stop) follows THEIR FLIP RULE, not the entry rule: the "first candles after the top close" count does not apply to a flip.
JSON only: {"steps": ["..."], "conflict": true|false, "with": "the topic of their instruction it contradicts, or ''",
 "why": "one plain line, to the person, saying what differs (e.g. 'you said the stop goes on the dot at 77185, this one is at 77000')"}"""


def check(W, person, act_text, situation="", log=None, words="", pending="", said=""):
    """-> None (no conflict / nothing to check) or {"with", "why"}"""
    try:
        import kino_ways as KW
        items = KW.entries(person)
    except Exception:
        items = []
    vals = ""
    try:                                               # 2026-11-03 (human3 7): his own values count too
        _cn = __import__("json").load(open(os.path.join(HERE, "kino_identity.json"), encoding="utf-8")).get("constitution") or {}
        vals = "\n".join("- " + str(v) for v in list(_cn.get("values") or []) + list(_cn.get("refuse") or []))
    except Exception:
        pass
    if not items and not vals and not words and not pending:
        return None
    book = "\n".join("- %s: %s (said %s UTC)" % (x["topic"], x["said"], time.strftime("%d/%m %H:%M", time.gmtime(x["t"])))
                     for x in sorted(items, key=lambda x: x["t"]))
    if vals:
        book = (book or "(empty)") + "\n\nKINO'S OWN VALUES (an act against these is a conflict too - with = 'my values'; a standing permission the person gave in their notebook IS their OK):\n" + vals
    j = W.ask_json(SYSTEM, "THEIR NOTEBOOK (oldest first; the newest word on a topic is the one that holds):\n%s\n\n"
                           "THE SITUATION NOW (facts): %s\n\nTHE ACT HE IS ABOUT TO DO: %s\n\nTHE MESSAGE HE SENDS WITH IT: %s\n\n"
                           "HIS QUESTIONS TO THEM NOT ANSWERED YET: %s\n\nWHAT THE PERSON WROTE IN THE LAST 15 MINUTES (their newest "
                           "word): %s\n\nJSON only." % (book or "(empty)", str(situation)[:1500], act_text,
                                                        str(words or "-")[:1200], str(pending or "-")[:600], str(said or "-")[:1500]),
                   models=("haiku", "sonnet"), timeout=30, log=log, warm=True)     # 04:0x: a cold process cost 33 s before the order
    if isinstance(j, dict) and j.get("conflict") is True and str(j.get("why") or "").strip():
        return {"with": str(j.get("with") or "")[:80], "why": " ".join(str(j["why"]).split())[:240]}
    return None


QUOTE = """Kino is about to send a message to a person. Does the message RESTATE one of that person's own instructions (from their
notebook) in a way that differs from their NEWEST word - a condition they dropped, a word they changed (e.g. "fully" when they
said a close is enough), a level, a timeframe? Paraphrase is fine if the meaning is the same; a message that does not restate
their instructions is fine; putting today's actual number on their rule (the level it gives right now) is fine. JSON only: {"misquote": true|false, "which": "topic", "theirs": "their newest wording, short",
"why": "one line: what the message says differently"}"""


def misquote(W, person, say, log=None):
    """-> None, or {"which", "theirs", "why"} when his message restates their instruction differently from their newest word.
    Only the notebook entries his message speaks of are checked, by meaning (2026-12-08: any language, no shared-word
    count); when the meaning cannot be read in time, the newest entries are checked anyway - this is a safeguard."""
    book = notebook(person, say)
    if not book:
        return None
    j = W.ask_json(QUOTE, "THEIR NOTEBOOK (newest word per topic):\n%s\n\nKINO'S MESSAGE:\n%s\n\nJSON only." % (book, str(say)[:1500]),
                   models=("haiku", "sonnet"), timeout=25, log=log, warm=False)
    return shape_quote(j)


def notebook(person, say):
    """the notebook entries his message speaks of, as the check is shown them - or "" (nothing to check).
    2026-12-09: one definition, also used by kino_after's merged read"""
    try:
        import kino_ways as KW
        items = KW.entries(person)
    except Exception:
        items = []
    if not items or not str(say or "").strip():
        return ""
    try:
        sc = __import__("kino_recall").scores(str(say)[:1500], [x["topic"] + ": " + x["said"] for x in items], wait_s=2.0)
    except Exception:
        sc = None
    if sc is None:
        near = sorted(items, key=lambda x: x["t"])[-12:]
    else:                                    # an entry whose meaning is not known yet counts as near (the safe side)
        near = [x for i, x in enumerate(items) if sc.get(i, 1.0) >= 0.5]
    if not near:
        return ""
    return "\n".join("- %s: %s" % (x["topic"], x["said"]) for x in sorted(near, key=lambda x: x["t"]))


def shape_quote(j):
    """the misquote check's answer -> None or {"which", "theirs", "why"}"""
    if isinstance(j, dict) and j.get("misquote") is True and str(j.get("why") or "").strip():
        return {"which": str(j.get("which") or "")[:80], "theirs": str(j.get("theirs") or "")[:240], "why": " ".join(str(j["why"]).split())[:240]}
    return None

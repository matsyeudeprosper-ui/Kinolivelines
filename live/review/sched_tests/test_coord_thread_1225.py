"""12-25 piproune: a buyer conversation (send + exact answer) survives past the last-3 notes and reaches his feedback.
Synthetic data only, no store, no network."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_coordination as C

fails = []
def ok(c, m):
    print(("ok   " if c else "FAIL ") + m)
    if not c: fails.append(m)

n = {"lead_id": "u", "note": "x", "buyer_message_sent_at": "2026-01-01T02:00:00Z", "buyer_answer": "oui, lundi 13h"}
th = C._thread_of_note(n)
ok(th == {"buyer_touch": "2026-01-01T02:00:00Z", "buyer_answer": "oui, lundi 13h"}, "fields read from his own keys")
ok(C._thread_of_note({"note": "she answered yes", "buyer_answer": "null"}) == {}, "null / words in the note give nothing")
rec = C._note_rec(("u", "x", "", th), 1000.0)
ok(rec.get("buyer_touch") and rec.get("buyer_answer") == "oui, lundi 13h", "stored on the note record")
ok("buyer_touch" not in C._note_rec(("u", "x", ""), 1000.0), "old 3-tuple still works")
r = {"via": "radar", "radar_url": "https://example.test/ad/1", "found": 1000.0,
     "partner_notes": [rec] + [{"from": "kino", "text": "later %d" % i, "at": "t"} for i in range(5)]}
fb = C.feedback({"https://example.test/ad/1": r}, touches={})[0]
ok(fb["wrote_to_buyer_at"] == "2026-01-01T02:00:00Z", "send kept after the note scrolled out")
ok((fb["buyer_answered"] or {}).get("exact_words") == "oui, lundi 13h", "exact answer shown")
fb2 = C.feedback({"https://example.test/ad/2": dict(r, radar_url="https://example.test/ad/2", partner_notes=[])}, touches={})[0]
ok(fb2["wrote_to_buyer_at"] is None and fb2["buyer_answered"] is None, "no conversation -> empty")
ok("CONVERSATION:" in C.THINK_SYS and "buyer_answer" in C.THINK_SYS, "rule + schema in his prompt")
print("ALL OK" if not fails else "FAILED %d" % len(fails))

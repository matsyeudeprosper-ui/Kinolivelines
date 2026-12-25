"""12-25: board decisions -> desk tasks (synthetic only: temp store, fake outbox, fake form sender)."""
import os, sys, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_desk_tasks as K
ok = 0
def chk(c, m):
    global ok
    if not c:
        print("FAIL", m); sys.exit(1)
    ok += 1
st = os.path.join(tempfile.mkdtemp(), "dt.json")
now = 1_800_000_000.0
TXT = "Hello team, I am Kino. I read your partner page and would like to ask about your terms."
r = K.add([{"contact": "Info@Example-Agency.test", "subject": "Partnership", "text": TXT, "what": "partner ask"},
           {"contact": "https://partner.example.test/form", "text": TXT},
           {"contact": "nobody", "text": TXT}, {"contact": "a@b.test", "text": "short"}], now, store=st)
chk([x[1] for x in r][:2] == ["new", "new"], "two new %s" % r)
chk(r[2][1].startswith("refused") and r[3][1].startswith("refused"), "bad contact / no text refused")
chk(K.add([{"contact": "info@example-agency.test", "text": TXT}], now, store=st)[0][1] == "exists", "one open per contact")
none = lambda a: (0, 0.0)
rows = K.rows(now + 10, store=st, unanswered=none)
chk(len(rows) == 2 and {x["kind"] for x in rows} == {"email", "form"}, "two open rows")
sent = lambda a: (1, now + 5) if a == "info@example-agency.test" else (0, 0.0)
rows = K.rows(now + 10, store=st, unanswered=sent)
chk(len(rows) == 1 and rows[0]["kind"] == "form", "email closes on outbox evidence")
chk(K.add([{"contact": "info@example-agency.test", "text": TXT}], now + 20, store=st)[0][1].startswith("refused:already sent"), "no second touch")
old = lambda a: (1, now - 100)
chk(len(K.rows(now + 10, store=st, unanswered=old)) == 1, "an older mail is not evidence")
K.mark_form_sent("https://partner.example.test/form#x", now + 30, store=st)
chk(K.rows(now + 40, store=st, unanswered=none) == [], "form closes when sent")
st2 = os.path.join(tempfile.mkdtemp(), "dt.json")
K.add([{"contact": "z@stale.test", "text": TXT}], now, store=st2)
chk(K.rows(now + 5 * 86400, store=st2, unanswered=none) == [], "stale closes")
r = K.add([{"contact": "c%d@x.test" % i, "text": TXT} for i in range(12)], now, store=os.path.join(tempfile.mkdtemp(), "d.json"))
chk(sum(1 for x in r if x[1] == "new") == K.DAY_MAX, "day cap")
print("ALL OK", ok)

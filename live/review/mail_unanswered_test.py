"""synthetic test: after 2 unanswered mails the next waits 3 days; after 4 none until they write (fake folders, no send)"""
import os, sys, time, email.utils
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "robots"))
import kino_mail as KM

D = 86400
now = 1797500000.0
def d(t):
    return email.utils.formatdate(t)
box = {"inbox": [], "outbox": []}
KM._copies = lambda folder: list(box[folder])
A = "someone@example.test"
F = 0
box["inbox"] = [{"from": "Someone <%s>" % A, "date": d(now - 9 * D)}]
box["outbox"] = [{"to": A, "date": d(now - 9 * D + 600)}]
F += KM.too_soon(A, now) != ""                       # one answer after their message: fine
box["outbox"].append({"to": A, "date": d(now - 3600)})
F += "NOT SENT" not in KM.too_soon(A, now)           # two unanswered, the last 1 h ago: wait
F += KM.too_soon(A, now + 4 * D) != ""               # ... 4 days later: fine
box["outbox"] += [{"to": A, "date": d(now - 5 * D)}, {"to": A, "date": d(now - 4 * D)}]
F += "until they do" not in KM.too_soon(A, now + 10 * D)   # four unanswered: until they write
box["inbox"].append({"from": A, "date": d(now + 10 * D)})
F += KM.too_soon(A, now + 10 * D + 60) != ""         # they wrote: free again
F += KM.too_soon("other@example.test", now) != ""
print("FAILS", F)

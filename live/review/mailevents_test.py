"""synthetic test: Resend events are kept only when signed; bounced/complaining addresses are blocked (temp store, fake secret)"""
import base64, hashlib, hmac, json, os, sys, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "robots"))
import kino_mailevents as M

M.STORE = os.path.join(tempfile.mkdtemp(), "ev.jsonl")
M.LOG = M.STORE + ".log"
SEC = "whsec_" + base64.b64encode(b"synthetic-test-key-0123456789").decode()


def signed(ev, sec=SEC):
    raw = json.dumps(ev).encode()
    wid, ts = "msg_1", str(int(time.time()))
    key = base64.b64decode(sec.split("_", 1)[1])
    sig = base64.b64encode(hmac.new(key, ("%s.%s." % (wid, ts)).encode() + raw, hashlib.sha256).digest()).decode()
    return {"webhook-id": wid, "webhook-timestamp": ts, "webhook-signature": "v1," + sig}, raw


F = 0
h, raw = signed({"type": "email.bounced", "data": {"email_id": "e1", "to": ["Nobody@Example.invalid"],
                                                   "bounce": {"type": "Permanent", "message": "no such user"}}})
F += M.receive(h, raw, secret=SEC) != (200, "ok")
F += M.receive(h, raw, secret="whsec_" + base64.b64encode(b"other").decode())[0] != 401       # wrong secret refused
F += M.receive({}, raw, secret=SEC)[0] != 401                                                   # unsigned refused
h2, raw2 = signed({"type": "email.bounced", "data": {"to": ["soft@example.invalid"], "bounce": {"type": "Transient"}}})
M.receive(h2, raw2, secret=SEC)
h3, raw3 = signed({"type": "email.sent", "data": {"to": ["ok@example.invalid"]}})
M.receive(h3, raw3, secret=SEC)
F += "bounced" not in M.blocked("nobody@example.invalid")
F += M.blocked("soft@example.invalid") != ""                                                    # a soft bounce: may retry
F += M.blocked("ok@example.invalid") != ""
hs, raws = signed({"type": "email.delivered", "data": {"to": ["svix@example.invalid"]}})
F += M.receive({k.replace("webhook-", "svix-"): v for k, v in hs.items()}, raws, secret=SEC) != (200, "ok")   # Svix names
s = M.stats(7)
F += s["sent"] != 1 or s["bounced"] != 2
print(s)
print("FAILS", F)

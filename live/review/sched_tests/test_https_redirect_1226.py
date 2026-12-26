"""12-26 watch: an http address that redirects to https must not be called 'does not switch'. Stubbed network only."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_sales as S, kino_web as W
n = [0]
def chk(c, w):
    n[0] += 1
    if not c:
        print("FAIL", w); sys.exit(1)
W.final_url = lambda u, timeout=15: "https://x.example/"
S._https_opens = lambda u: True
chk(S._https_issue("http://x.example") is None, "redirects to https -> no issue")
W.final_url = lambda u, timeout=15: "http://x.example/"
chk(S._https_issue("http://x.example") == "switch", "stays http, https opens -> does not switch")
S._https_opens = lambda u: False
chk(S._https_issue("x.example") == "none", "stays http, no https -> no https")
W.final_url = lambda u, timeout=15: None
chk(S._https_issue("http://x.example") is None, "check failed -> nothing claimed")
print("ALL OK", n[0])

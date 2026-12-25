"""12-25: p90 is nearest-rank and never below the median (synthetic numbers only)."""
import os, sys, random
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_speed as K
ok = fail = 0
def check(n, c):
    global ok, fail
    ok += bool(c); fail += not c; print(("ok   " if c else "FAIL ") + n)
check("n=2 p90 is the larger", K._med([564.6, 4613.6])["p90_s"] == 4613.6)
check("1..10 p90 = 9", K._med(list(range(1, 11)))["p90_s"] == 9)
check("empty", K._med([])["p90_s"] is None)
random.seed(7)
check("p90 >= median, n 1..60", all(K._med(x)["p90_s"] + 0.1 >= K._med(x)["median_s"]
                                    for x in ([random.random() * 9e4 for _ in range(n)] for n in range(1, 61))))
print("%d ok, %d fail" % (ok, fail)); sys.exit(1 if fail else 0)

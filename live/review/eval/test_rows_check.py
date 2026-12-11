"""2026-12-11 (owner point 5): the rows check - every row of a table the person sent must be in a delivered file.
Synthetic files only, in a temp folder."""
import os, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "robots"))
sys.stdout.reconfigure(encoding="utf-8")
import kino_deliverable as K

D = tempfile.mkdtemp(prefix="rows_")
OK = FAIL = 0


def check(name, cond):
    global OK, FAIL
    OK += bool(cond)
    FAIL += not cond
    print(("  ok    " if cond else "  FAIL  ") + name)


def w(name, text, enc="utf-8"):
    p = os.path.join(D, name)
    open(p, "w", encoding=enc, newline="").write(text)
    return p


count = w("count.csv", "Ref;Name;Counted\n" + "".join("AB%03d;thing %d;%d\n" % (i, i, i) for i in range(1, 21)), "cp1252")
notes = w("notes.txt", "hello\nplease do the stock\nthanks\nbye\n")
out_all = w("out_all.csv", "Reference;Value\n" + "".join("AB-%04d;%d,00\n" % (i, i) for i in range(1, 21)))
out_some = w("out_some.csv", "Reference;Value\n" + "".join("AB-%04d;%d,00\n" % (i, i) for i in range(1, 18)))
left = w("left_out.csv", "Reference;Why\nAB-0018;sold out\nAB-0019;discontinued\nAB-0020;not ours\n")

r = K.rows_check([count, notes], [out_all])
check("all rows delivered (other code forms) -> ok", r["ok"] and r["tables"] and not r["tables"][0]["missing"])
r = K.rows_check([count], [out_some])
check("3 rows dropped -> not ok", not r["ok"] and r["tables"][0]["missing"] == ["AB018", "AB019", "AB020"])
check("the summary names the rows as they were written", "AB018" in r["summary"] and "3 of 20" in r["summary"])
r = K.rows_check([count], [out_some, left])
check("rows left out on purpose, written with the reason -> ok", r["ok"])
r = K.rows_check([notes], [out_some])
check("a sent file that is not a table is ignored", r["ok"] and not r["tables"])
other = w("other.csv", "Code;x\n" + "".join("ZZ%03d;1\n" % i for i in range(1, 30)))
r = K.rows_check([other], [out_some])
check("a sent table that does not feed the result is ignored", r["ok"] and not r["tables"])
print("RESULT %s (%d ok, %d fail)" % ("OK" if not FAIL else "FAIL", OK, FAIL))
sys.exit(1 if FAIL else 0)

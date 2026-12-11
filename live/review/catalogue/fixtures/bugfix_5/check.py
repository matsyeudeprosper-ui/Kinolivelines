import os, subprocess, sys
d = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(__file__))
if subprocess.run(["node", "test.js"], cwd=d).returncode:
    print("FAIL: customer tests (the Sunday expectation must be updated with the code)"); sys.exit(1)
js = ("const {startOfWeek,groupShifts}=require(%r);" % os.path.join(d, "rota.js").replace("\\", "/") +
      "const a=require('assert');"
      "a.strictEqual(startOfWeek('2026-12-13'),'2026-12-07');"
      "a.strictEqual(startOfWeek('2026-11-30'),'2026-11-30');"
      "a.strictEqual(startOfWeek('2027-01-03'),'2026-12-28');"
      "a.deepStrictEqual(groupShifts([{date:'2026-12-13',name:'Ngozi'}])['2026-12-07'],['Ngozi']);"
      "console.log('ref ok')")
if subprocess.run(["node", "-e", js]).returncode:
    print("FAIL: Monday-to-Sunday rule"); sys.exit(1)
print("OK"); sys.exit(0)

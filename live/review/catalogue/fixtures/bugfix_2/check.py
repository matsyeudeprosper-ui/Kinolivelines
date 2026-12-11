import os, subprocess, sys
d = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(__file__))
if subprocess.run(["node", "test.js"], cwd=d).returncode:
    print("FAIL: customer tests"); sys.exit(1)
js = ("const {cartTotal}=require(%r);" % os.path.join(d, "cart.js").replace("\\", "/") +
      "const a=require('assert');"
      "a.strictEqual(cartTotal([{price:10,qty:1}]),10);"
      "a.strictEqual(cartTotal([{price:1.2,qty:3},{price:2,qty:2},{price:5,qty:1}],'FIX5'),7.6);"
      "a.strictEqual(cartTotal([]),0);console.log('ref ok')")
if subprocess.run(["node", "-e", js]).returncode:
    print("FAIL: reference cases"); sys.exit(1)
print("OK"); sys.exit(0)

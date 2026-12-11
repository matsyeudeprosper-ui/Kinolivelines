const assert = require("assert");
const { cartTotal } = require("./cart");
const items = [{ price: 4.5, qty: 2 }, { price: 3.0, qty: 1 }];
assert.strictEqual(cartTotal(items), 12);
assert.strictEqual(cartTotal(items, "WELCOME10"), 10.8);
assert.strictEqual(cartTotal([{ price: 2, qty: 1 }], "FIX5"), 0);
console.log("all tests passed");

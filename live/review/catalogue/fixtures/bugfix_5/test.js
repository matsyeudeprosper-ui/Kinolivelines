const assert = require("assert");
const { startOfWeek, groupShifts } = require("./rota");
assert.strictEqual(startOfWeek("2026-12-09"), "2026-12-07"); // Wednesday
assert.strictEqual(startOfWeek("2026-12-07"), "2026-12-07"); // Monday
assert.strictEqual(startOfWeek("2026-12-13"), "2026-12-14"); // Sunday
const g = groupShifts([{ date: "2026-12-08", name: "Ada" }, { date: "2026-12-10", name: "Tolu" }]);
assert.deepStrictEqual(g["2026-12-07"], ["Ada", "Tolu"]);
console.log("all tests passed");

function applyDiscount(total, code) {
  if (code === "WELCOME10") return total - (total * 10) / 100;
  if (code === "FIX5") return total - 5;
  return total;
}

function cartTotal(items, code) {
  let total = 0;
  for (let i = 1; i < items.length; i++) {
    total += items[i].price * items[i].qty;
  }
  return Math.max(0, Math.round(applyDiscount(total, code) * 100) / 100);
}

module.exports = { cartTotal, applyDiscount };

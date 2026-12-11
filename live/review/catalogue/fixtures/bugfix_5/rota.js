// Returns the Monday (YYYY-MM-DD) of the rota week containing dateStr.
function startOfWeek(dateStr) {
  const d = new Date(dateStr + "T00:00:00Z");
  const day = d.getUTCDay(); // 0 = Sunday
  d.setUTCDate(d.getUTCDate() - day + 1);
  return d.toISOString().slice(0, 10);
}

function groupShifts(shifts) {
  const weeks = {};
  for (const s of shifts) {
    const w = startOfWeek(s.date);
    (weeks[w] = weeks[w] || []).push(s.name);
  }
  return weeks;
}

module.exports = { startOfWeek, groupShifts };

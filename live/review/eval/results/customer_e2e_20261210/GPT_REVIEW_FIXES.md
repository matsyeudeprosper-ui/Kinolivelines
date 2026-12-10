# GPT review of the 12-10 customer test: what was checked, what changed

The test was cancelled on the owner's word, and the test account kctest998 is kept. All data is synthetic.

## 2. "Paying would not make it faster": not true. The cause was found.
- **What was measured:** the competitor study (research, 19 + 2 steps) needs 1.37 USD of work room.
  - Paid work has 59.1 USD of room before its deadline; free work has 32.2 USD.
  - Holds: 9 missions, 30.5 USD, all free. No paid work was being held back.
- **Capacity results:** the 30 % paid slice works, and the ceiling was not blocking. The queue already puts paid work
  first, after jobs with a near deadline (kino_missions sort).
- **The real block:** the free-help (goodwill) budget, 14.71 of 6.00 USD used. Paid work is not limited by it.
- **Why Kino said otherwise:** his facts did not tell him that. Fixed in 49ca0366 (`_gw_used_line` + admit facts).
- **Now:** when free help is refused, admit checks the paid road against real capacity and gives him the time:
  "Checked now: as a paid job it fits before ...". If it would not fit, he is told the true time or that there is no room.

## 1 / 4. Judgement on free or paid (wording only, no trigger)
FREE_SENSE now adds three points:
- A free taste plus a paid full piece is often the fair road; this is his call each time.
- Free promises already made stay free and are never charged afterwards.
- An offer to pay is real information. Paid work has its own room and goes first, so he should say so when it is true.
  Small things he would do anyway stay free.

## 3. Capacity before promises
Covered by the checked paid fit (above), the goodwill return time (49ca0366), and the existing admit / fit / offer facts.

## 5. Speed: where the seconds went (kino_stages.jsonl, new stage marks)

| part | before | cause | after |
|---|---|---|---|
| model choice (`careful_ok`) | 0 to 9.5 s, every 2 min | re-read the whole cost log inside the reply | 0.01 s (last figure, refreshed in background; on an empty cache: no Opus this turn) |
| greeting (new chat) | 59 to 87 s | handled as background work; checks waited before showing; event appraisal before the turn | **8.2 s** |
| normal reply | 13 to 35 s | context 6 to 12 s + model | 9 to 15 s measured after the fix (3 test lines) |
| lookups | +10 to 20 s per web search round | real searches | unchanged |
| safeguard retry | +16 s (once) | sonnet flagged, opus retry | unchanged |

**Still slow, honestly:**
- The first reply after a restart: memory not prepared, model pool warming (20 to 50 s once).
- The fresh notes wait up to 3.5 s on his "views" and about 2 s on "wisdom" (meaning reads).

## 7 (safety part, done now)
- **The gap:** a test account could fall back to production payments if the sandbox keys were missing
  (`kino_whop.env_for`).
- **Fix:** a test account now gets the sandbox or no card at all.
- **Checked:** sandbox money cannot buy real things.
  - Domains: test accounts use the simulated registrar.
  - Helper gateway: test accounts reach only the lab provider.
  - Income: test payments are booked as not real.

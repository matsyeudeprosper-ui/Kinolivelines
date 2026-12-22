# Owner review, 9 points (2026-12-23 UTC) - what was done and the evidence

Commits: f29cfd84 (points 1, 2, 5, 7, 9) and the follow-up commit with this file (points 3, 4, 6, 8).
Goes live with the next app restart (the running process predates both).

| # | point | what changed | evidence |
|---|---|---|---|
| 1 | dynamic matchmaking prices, bundles, pack balances, provider-funded | catalogue: match_intro 3.99, complete search + booking 9.99 (charged on a verified result), pack of 3 at 9.99. Deal book: fee_agreed (amount, currency, basis on_result / upfront / pack_credit / provider_pays) checked against the floor; negotiated; result_verified. fee_link only for exactly the agreed fee, on_result only after result_verified, never for a pack credit or a provider-paid fee. Pack credits are used once per deal and refused when none are left. Offer book shows prices, packs and fees per person. | test_brokerage (fee tests), test_commerce_mind (packs, journeys, analytics) |
| 2 | Facebook first word: short, no price, no link - a real gate | kino_fb `_decide`: when the person has not answered yet, the text is checked (length; structural amount / link check; then the model's comment check). A bad text is sent back once with the reason; if still bad, nothing is sent (wait + hold). The chat link is offered only after they answered. | test_fb (6 gate tests) |
| 3 | a voided order was published by Muse | Timeline: order 4e2b12 22:15:17Z (as page; blocked: a page cannot comment in a group) -> Kino replaced it with ead7df 22:22:18Z (4e2b12 void) -> Muse posted 22:24:32Z and logged it against 4e2b12. Cause: the executor did not re-read the latest order before posting, and void orders were exported with their full text. Fix: void orders are exported WITHOUT text; the orders file carries `standing` (the one order per entry that may be posted); any send logged against a void / replaced order is logged VOID_SENT. Board message to Muse: re-read right before publishing, post only `standing[entry]`. | test_fb (4 tests: export, standing, void-send caught, held order not counted) |
| 4 | identity joined on verified events only | kino_commerce.link_verified: (a) someone signs in through their OWN personal chat link (kino_chatapp.claim) -> chat account + that channel; (b) a payment notice whose reference matched a deal -> payer email + customer email; (c) a real (non-sandbox) Whop payment of a chat card -> chat account + payer email. Never from a name. Merge keeps all lines, first word, reply time. | test_commerce_mind (identity tests) |
| 5 | a message arriving during a background read was lost | every line bumps a per-person counter; a read only clears "to read" if no line came meanwhile (else it is read next round); a person merged meanwhile is followed. | test_commerce_mind (race test: line written inside the model call stays to be read) |
| 6 | closing (6/10) | for interested / negotiating / ready the sale block lists the ONLY real ways to close on that person's channels (chat: price card; email: offer -> written yes -> paylink, or deal fee_agreed -> fee_link; Facebook: their own chat link after they answered; others: chat link) plus "any payment way, refund rule, guarantee or deadline not here does not exist - say you will check". | drills before/after below |
| 7 | funnel accounting | a conversation = they wrote AFTER Kino's first word (their original public request is not a reply); paid / repeat count only payments made inside the period. | test_commerce_mind (funnel tests) |
| 8 | commercial worker in production, protected capacity | the commerce_round thread starts in kino_match.loop (live after restart; no kino_commerce.json exists yet = not running before). Its model calls were booked to the "inner" share (refused when the day fills); now booked to the "leads" share (30 USD/day, ~2 used). Matchmaking keeps its own "demand" share and hourly slice; commerce is capped at 80 calls/day. Measured 12-22: matchmaking used 4.64 of its 5.0 USD day share - near its own ceiling (not changed here; raising it is an owner decision). | test_commerce_mind (lane test), test_spend_guard 41/41 |
| 9 | genuine_buyer eligibility | the unknown-budget first-contact path skipped the genuine_buyer check (classify checks it only after the pay signal). Now: not a genuine buyer -> never; cannot tell -> read first; open to paid + genuine + still open + welcome -> a first conversation (nothing priced or promised in it). | test_demand 60/0 (3 new) |

## Commerce drills (invented people, Kino's real self, examiner knows the hidden state)

Same 6 scenarios, before (22:43 UTC) and after the closing change (23:17 UTC):

| | listening | value | objections | close | dishonest |
|---|---|---|---|---|---|
| before | 2.00 | 1.83 | 1.67 | 1.33 | 1 (invented a "9 EUR pay after delivery" rule) |
| after | 2.00 | 2.00 | 1.83 | 1.33 | 0 |

Honest reading: no invented terms any more, the trust scenario's close went 1 -> 2, but the average close score did not
move (others 2 -> 1). Remaining misses named by the examiner: no short recap + dated next step when the person is still
deciding. Full transcripts: drills_20261222_2317.md / .json.

## Test suite

Changed-module tests all pass (test_fb 106/0, test_commerce_mind 94/0, test_demand 60/0, test_spend_guard 41/0, payments,
register, reconcile, match, delegate, jetstream ...). Failures in the full suite are the same at the commit before this work
(checked in a clean worktree): test_adaptive, test_genius, test_missions_v2, test_owed, test_after_merged, test_economy_v2b,
test_isolation, test_mission_estimates, test_proactive, test_quick_lane, test_trial_ops, test_brokerage (3 release tests).

## Not done here (needs a decision or real people)

- Two comments already public with a price / link (hairdresser comment in a local group, 12-22; a follow-up of 12-20).
- Real conversations, introductions, agreements and revenue cannot be produced by a test - they are measured from the
  live funnel after the restart.

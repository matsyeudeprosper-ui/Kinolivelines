# Owner review, 7 points (2026-12-23) - what changed and how it is proven

Synthetic data, temp stores and fake models only. No live store, real web or real board in any test.

| # | Point | Change | Proof |
|---|-------|--------|-------|
| 1 | Pack credits atomic + idempotent | `kino_commerce.pack_reserve` (inside the store lock, one per deal), `pack_consume` on verified result, `pack_release` on void / cancel / re-basis / refused step; `link()` moves credits to the kept record | test_commerce_mind: lifecycle, 6-thread race for the last credit (exactly 1 wins), merge keeps credits, brokerage wiring |
| 2 | Currency | `kino_brokerage.fee_agreed` / `fee_link` and `kino_work` job price convert to EUR (`_eur`) before the floor check; unknown currency is refused, never read as EUR | test_commerce_mind: 5 USD under a 5 EUR floor refused, 5 GBP ok, XYZ refused, fee_link in EUR |
| 3 | Payer is not the customer | `kino_paynotice` / `kino_whop` call `note_payer` (who paid, per payment ref) instead of merging identities; own chat-link sign-in still links | test_commerce_mind: no merge, one record per payment, sources no longer merge |
| 4 | Brokerage release tests | fixture had no post date; the 12-22 gate audit (a release needs it) is right, the fixture is fixed | test_brokerage 61/61 |
| 5 | Matchmaking budget | inside the same 13 USD demand lane: match 5 -> 7.5 (stream 2.5 -> 1, hunt 2.5 -> 1.5, contacts 2 -> 2.5, suppliers 1 -> 0.5); research answers run right after the provider search; the last 20% of the match share is kept for moving opportunities (new profiles wait) | test_match_privacy_1223 (share tight / room / broken read, round order, sum still 13), test_match_1222b |
| 6 | Privacy / legitimate purpose | his reading judges each request by meaning (`PRIVACY_RULE`, no word list): identify / locate / trace a person, someone else's accounts or records, or a missing authority -> `refused_privacy`. Older profiles get `privacy_round` before anything goes out. Ask / hunt / match / offer require `privacy == ok` (fail closed). A refused request already sent to a teammate is withdrawn on the board | test_match_privacy_1223: 22 checks incl. a positive control that the gate is what stops the research request |
| 7 | Deploy + watch | restart, health, commerce round heartbeat (`ROUND` line in kino_commerce.log), funnel to money | see the session report |

The live white-pages request (name for a home address) was put on hold on the board for Dot the same evening.

Pre-existing failures, same on the committed code before this change (not caused here, still open): test_isolation (1),
test_mission_estimates (1), test_quick_lane (4), test_trial_ops (1).

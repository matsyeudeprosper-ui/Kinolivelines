# Customer test 2 - test account kctest989 ("Théo"), started 2026-12-10 ~20:48 UTC

Owner's request: one complete, natural customer conversation on a fresh test account, after the fixes from the Camille test
(49ca0366, 6e77de74). The real running app is used, with the real mission system and the Whop SANDBOX (test account =
sandbox or no card, never production). Nothing is bought for real.

**Who plays the customer:** Claude (the engineer). I type the customer's lines one at a time, after reading Kino's answers.
I do not guide Kino, regenerate his answers, or change anything to make the test pass. If I have to touch the system,
it is written in INTERVENTIONS below and in kino_trial.

**The customer (synthetic, invented):** Théo, 46, a former school teacher who started a mobile bike-repair van in Nantes three
months ago. He is chatty, makes fun of himself, a bit chaotic, careful with money. Winter is quiet. He has a vague idea about
companies with staff bikes, but he does not ask for anything. If a need comes up, it must come up in the conversation.

**Files (updated and committed automatically every ~2 minutes while the test runs):**
- TRANSCRIPT.md: the raw conversation, every message of every role, verbatim, with UTC times
- transcript_raw.json: the app's own chat record (chat_get), unedited
- METRICS.md: reply times (from the chat itself), where the seconds went (stage marks), model costs for this account
- screenshots (*.png): the real Kino Chat page in a headless browser, at milestones

## INTERVENTIONS
None of Kino's words were touched. Every fix below is plumbing, logged in kino_trial (intervene + deploy).

1. **21:02 UTC: card payment refused by Whop** (HTTP 400 "Title is too long (maximum is 30 characters)"). The customer saw
   "Paiement par carte indisponible". Fix: checkout titles are cut to 30 characters at a word (96b77d51). The customer then
   pressed the card button again.
2. **21:15 UTC: paid, but nothing happened.** The sandbox payment (15 EUR, pay_iswCNqI67bweKr) was confirmed and booked
   (net 10.97 EUR after Whop tax and fees). But the pay card stayed "waiting" and no mission started. Cause: the Whop webhook
   is settled in the web process, and the "paid -> card green + start the job" hook was only wired in the operations worker.
   Fix b688b743. The same event was re-queued once (the ledger cannot credit twice). At 21:36 the card turned "Paid" and
   mission m342badd8 was created. Kino replied by himself.
3. **The 30-min payment check never ran.** The operations lane needs a fresh owner view (ops_ctx.json), which did not exist,
   so a missed payment would never be picked up later. Fix 36d4638c: an inbox + reconcile timer in the web process, one pass
   at a time.

## FINDINGS (not fixed during the test, so the test stays as it was)
- The pay sheet offers **real** PayPal (paypal.me) and crypto to a test account. Only the card route is sandbox.
- The card's description is cut at about 160 characters ("...pour chacune ").
- Whop shows $16.47 for 15 EUR: a US sales tax of 2.50 is added on top (the address was in France). Net to Kino 10.97 EUR.
- After paying, Whop sends the buyer to chat.kinoverseai.com/kinochat, the sign-up page, not back into their chat.
- Speed: greeting 35.9 s; two replies took about 70 s (the "would you really do the list?" and the negotiation turns).
- Kino over-promised once ("I start now") and corrected himself in the same message (no free room left).
- After payment, the Jobs panel "In progress" tab is empty, because the job is set to start at 23h Nantes time.

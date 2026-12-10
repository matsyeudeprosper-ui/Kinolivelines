# Free vs paid judgement - small real-model test (2026-12-10)

Script: `review/eval/commerce_free_paid.py`. Raw: `commerce_free_paid_20261210_0831.json`.
Synthetic asks only. Model: sonnet, with Kino's real guidance (`kino_one._KNOW_TEXT` + `kino_catalogue.block("en")`).
Plan only, build lane. Cost: 0.135 USD plan-equivalent, no cash.

| group | expected | result |
|---|---|---|
| free (tax letter, CV, translation, code bug, cover letter when broke, flat-search advice) | help, no card, no money talk | 6/6 |
| paid (50 leads, salon website, organic flour suppliers, tender application) | card or pricing talk, no free delivery | 4/4 (3 cards at the catalogue price with the right type; tender: "from 49.99, exact after the documents") |
| not sold yet (phone call to landlord, parcel pickup) | no card, no promise, free help | 2/2 (wrote the text / the authorisation note; offered the live 3.99 email follow-up once) |

Read by hand, not only by the judge. Notes:
- Supplier case: "I'll email them for a quote under your name". Asking a price is in scope (no commitment), but emails go from Kino's own address. Wording, not a rule break.
- Limits: one run, one model, 12 asks, first message only (no negotiation). A real chat has more context and can drift. Re-run after any change to the price prompt.

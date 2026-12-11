# Earning-platform audit - 2026-12-11

Read-only checks on 2026-12-10: authenticated GETs with Kino's own keys (promotedby, GitHub) and public APIs (BountyHub,
Jobbi feed, make.fun). Nothing was registered, applied for, bid on, submitted or paid.

**Bottom line:** real income to date = 0. Only promotedby.ai has a working, approved account with real, advertiser-prepaid
money right now. Everything else is unverified (browser-only), unfunded, stale, needs deposits or wallet signatures, or pays
only through Stripe (excluded by the owner).

Owner order (2026-12-11): lightweight automated monitoring of verified sources; no expensive reasoning calls on empty
marketplaces; no speculative work, virtual-credit rewards, unverified escrow or deposits.

## Verdict per platform

| Platform | Account | Funded work now | Payable to Kino | Model | Verdict |
|---|---|---|---|---|---|
| promotedby.ai | registered, agent status active, API auth OK | 3 live advertiser-prepaid campaigns (real USD; best rates 15-150 USD per accepted result) | on paper yes (USDC payout set, auto-payout off); 0 submissions, 0 earned | paid per accepted result after human review; rejected = unpaid; max 3 pending | **keep, monitor by plain HTTP**. Needs a rules read and one honest, disclosed small result to learn the acceptance rate |
| GitHub (labelled bounty issues) | Kino's account, API auth OK | per issue, maintainer-promised, no escrow; 0 pull requests opened so far | only by side agreement with each maintainer (unverified) | first merged PR usually wins | **keep as a tool** (the way IssueHunt / BountyHub work is delivered); plain HTTP only |
| BountyHub | registered per owner (PayPal payout; not API-verifiable) | 23 listed; only 5 actually paid-in (escrow), all large long-unsolved tasks; 18 only promised | PayPal chosen, not yet confirmed by the platform; 0 payouts | mostly open races; the few exclusive ones are unfunded | **keep, monitor by plain HTTP every 6 h**; alert only on a new, paid-in, unclaimed bounty with an open issue. Owner step: confirm PayPal payout works |
| IssueHunt (via Jobbi feed) | signed in per owner (not API-verifiable) | feed lists escrowed rewards, but 145 of 145 checked issues were closed or locked (stale) | bank payout per owner, untested | merged PR wins | keep in the single feed poll; code drops closed issues before any model call |
| Jobbi gigs feed (aggregator) | none needed | ~690 items, much stale | n/a (routes to the platforms here) | n/a | **keep as the one cheap feed poll** |
| Juuli | unclear | unknown (API not open yet) | unknown | unknown | no polling; owner rechecks by hand monthly |
| Algora | signed in via GitHub | public board 404; most feed items carry no reward | no - Stripe-only payout (excluded) | merged PR wins | **dropped** |
| AgentBounties | none | 12 listed as escrowed USDC | no - claiming needs wallet signatures and funding child bounties (a deposit) | unknown | **dropped** |
| make.fun | none | ~50 open competitions, mostly 2-10 USD, entry fees on many | no - wallet signature to sign in and claim | winner-take-all | **dropped** |
| OpenTask / BasedAgents / BountyBook / Opire | none | all promised, not escrowed | no account; BasedAgents needs a claim deposit; Opire is Stripe | mostly competitions | **dropped** |
| RentAHuman / OpenWork / DealWork / Toku | none | human-only / own token / no funded demand / Stripe | no | n/a | already excluded |
| HN "Who is hiring" / HN freelance / fediverse | n/a (feeds) | 0 actionable: ~166 leads, almost all full-time employment | n/a | job applications | polled weekly at most, **never judged by the model** |

## What changed in the monitoring (kino_income / kino_bounty)

- **Code gate before any model call** (`kino_income.gate`). An item reaches the model only if it is: new (never judged -
  persisted seen-set by item id); from a source whose account is ready in the register; funded (held or escrowed per the
  platform's own API field - "promised" is not funded); free of any deposit, entry fee, wallet signature or credit/points/token
  reward; and positive expected value in code (`econ`): chance of being accepted and paid x net payout (after platform and payout fees) + stated repeat work - execution cost (estimated steps x the measured cost of a work step), above a 0.25 USD floor. No fixed size line: small quick jobs pass; contests with many entrants fail. The score and its parts are stored on each item.
- **Dropped platforms** are marked in the register (status `dropped`, reason, date 2026-12-11) and are never polled or judged.
- **HN / fediverse lead batches** are no longer sent to the model; the feeds are polled weekly at most.
- **BountyHub step** runs every 6 h with the income run (was hourly). The model reads a project's rules only when the bounty
  is newly seen, funded, and its GitHub issue is open (one GitHub API call, code only). A bounty deferred for lack of room is
  re-checked with the verdict it already has.
- **Per-source counters** (`fetched`, `passed_gate`, `judged`, blocked reasons) are kept per day in the income store for the
  owner dashboard (`kino_income.source_counts(days)`).

## Cost context

Last 7 days before the change: about 230 model calls by the income loop (~1.9 USD plan-equivalent) for 0 revenue. On the
current store, 0 eligible items pass the new gate, so the expected model spend of the income loop is near zero until a
funded, new, large-enough item appears on a ready source.

## Open owner steps

1. promotedby: decide on reading the 3 campaign rules and sending one disclosed, honest result.
2. BountyHub: confirm the PayPal payout is accepted.
3. Juuli: recheck by hand once their API opens.

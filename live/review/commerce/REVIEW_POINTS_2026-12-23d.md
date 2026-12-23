# Review points 2026-12-23 d - after df59b5c7: no silent drops, contact first, real timings

Owner review of df59b5c7 (7 points). Built in 8afc8cb9, then fixed live after deployment from what the real
requests showed: 5027503b, 0b999f48, ba81f498, 9ba20f7c, e2596187, 850b24ea. Times are CST (Paris = CST + 7).

## 1. Every open request has a saved next action (kino_match.note_next)
Each open request carries `next = {contact: {step, since, tries, due}, research: {...}, why}` on its profile. A step
that did not move is retried at 30 s, doubling, at most 10 min apart; nothing leaves the list without a reason.
Live after deployment: 26 of 26 open requests had a saved next action.
Found live and fixed:
- **Routing starved (5027503b).** With the day share tight, routing took only requests already moving: 8 real
  requests waited 11 h with no delivery decision and aged out of the fast lane. One batch (6) of requests under
  24 h old is now still routed each round. First round after the fix: 6 routed, 4 became his own jobs.
- **A promised step that never ran (ba81f498).** Six outside requests showed "first contact" as next step, but the
  early contact ran only for requests under 6 h, in the fast lane only. One rule now (`early_ok`): hot/warm requests
  up to 3 days get their first word in either lane. Less urgent ones show "waiting for a provider".
- **Refusals shown, not left pending (9ba20f7c).** When the context check or the door says no ("contact not
  welcome"), the profile records why. The next action says "no first word: <why>".
- **Own jobs waited on a check nobody asked for (e2596187).** Two of his own jobs showed "context not checked".
  own_round now asks for the same context check every lead gets.
- **The agenda offered doors that were shut (0b999f48).** An unconfirmed request from 12-19 (pre-confirmation rules)
  sat on his agenda 3.7 days; he tried 5 times and the send gate refused each time. Public replies now reach his
  agenda only when the send gate will accept them. The gate itself is unchanged.

## 2. Contact first, without waiting for matching
- Contact lane and research lane are separate threads, each looking every 2 s (file times + a wake event, no model).
- Early contact no longer needs matching to finish; it waits only when a provider is really in play.
- **Send gate fix (850b24ea).** The first background early contact (21:19) was refused when Kino sent it: the send
  gate counted a matchmaking customer as "someone who asked" only after a provider offer. An early contact (privacy,
  route, eligibility and door already passed) now counts too, with eligibility re-checked at sending time.
  Daily caps, 2-minute spacing and the no-price first comment are unchanged. Sent at 21:47, after the restart.

## 3. Reply latency, three separate measures (kino_speed.replies)
arrival (platform time: Bluesky createdAt, mail Date, Mastodon published) -> detection (note written) -> his response
(next message out). Platform time is now stored on every incoming note (kino_online.note `at`).
Live 7 days: 14 replies (10 email, 4 Mastodon); detection -> response median 1507 s, p90 43878 s; 1 not answered yet.
Arrival -> detection: n = 0 so far. Older notes have no platform time and the mailbox keeps ~1.5 days, so it fills
as new replies arrive.

## 4. Provider mandates: visible next action
Member customers (Facebook, for a member) have their own rows: "member's customer: member_wait" 4, "closed" 1.
The member's agenda row says how many mandate customers wait on their yes.
The 5 hairdresser opportunities (test member):
- 1 closed (date past / out of radius).
- 4 wait on the member: the consent card waits since 12-20; one needs a work photo; one has a 50 EUR budget against
  a 55 EUR price; one comment was sent and waits for the customer's reply.
These are decisions for the member, not for Kino.

## 5. Channels measured by people, not leads (kino_speed.channels) - Bluesky budget NOT raised
7 days:

| channel | found | qualified | reachable | contacted | replied | bookings | revenue | accuracy |
|---|---|---|---|---|---|---|---|---|
| Bluesky | 2544 | 1 | 1 | 0 (+1 sent 21:47) | 0 | 0 | 0 | 1.0 |
| Mastodon | 420 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| web | 8 | 3 | 1 | 1 | 0 | 0 | 0 | 1.0 |
| Facebook, for a member | 9 | 9 | 5 | 0 | 0 | 0 | 0 | 0.56 |
| Facebook | 6 | 6 | 0 | 0 | 0 | 0 | 0 | 0.0 |

Reading: Bluesky gives 1 qualified person in ~2500 posts. Facebook threads qualify easily but 10 of 15 were dropped
later (closed, too old, no door), so first-pass qualification there is too generous. Next: tighten the Facebook first
read (closed / age / door before "qualified") and move effort toward channels with reachable qualified people.

## 6. Protected capacity is real (checked live, day total over)
- Matchmaking calls are booked to their own demand share (`demand_usd_day`: 9.38 of 13 used, open).
- The hourly slice has a `match_hot` class (40 calls an hour) for the fast lanes only.
- The background stops 150 calls before the day's end and pauses model calls in the last 10 % of its share.
- His first contacts ride the "leads" lane, open while the desk lane and the day total (76 of 60 USD) were closed.
  The 21:47 contact went out in that state.

## 7. Live journey and stage timings (7 days, real requests)

| stage | n | median | p90 | target |
|---|---|---|---|---|
| post -> found | 2970 | 251 s | 7741 s | |
| found -> his assessment | 1 | 62 s | 62 s | 60 s |
| found -> matched | 28 | 7.6 h | 76 h | |
| found -> routed | 21 | 9.1 h | 11.1 h | |
| first contact | 1 | 6981 s | | 120 s (not met) |
| reply detection -> his response | 13 | 25 min | 12.2 h | |

The real journey after the fixes (one hot request for a serial-input display interface):
- posted 08:52, found 09:29
- routed 21:01 (11 h: the starved-routing bug, fixed)
- early contact queued 21:19
- sent 21:47 (the send-gate bug + restart, fixed)

With both fixes in place, routing and the first word fall within the same background round plus his next sitting.
The p90 numbers above are still from before the fixes.

Blockers now:
- 4 member decisions (hairdressers).
- First-contact speed is still bounded by his sittings: a lead waits 2 min after the last sitting, but a sitting in
  progress (260-540 s) is not interrupted.
- Facebook first-pass qualification is too generous (accuracy 0.56 / 0.0).
- No reply, booking or revenue yet from any channel.

Tests: test_points_1223e 50/0, test_early_1223 26/0, test_leads_lane 21/21, test_route_1223 44/0, test_match_1222
31/0, test_match_1222b 97/0, test_match_journey 24/0, test_match_points_1223b 25/0, test_match_privacy_1223 22/0,
test_match_fb 16/0, test_fast_1223 18/0, test_points_1223c 36/0, test_points_1223d 33/0, test_income_gate 52/0.

# Owner review 2026-12-23 (b) - seven points

Real journey numbers first (live, `python live/review/commerce_report.py`):

| | count |
|---|---|
| people contacted (unique) | 3 (1 customer, 2 providers) |
| replied | 0 |
| introduced | 0 |
| booked | 0 |
| paid | 0 |
| earned | nothing yet |
| in play | 3 customers, 5 providers |
| potential match pairs (not progress) | 123 |

## 1. One customer, one conversation
- `offer_round`: before a second offer to someone already approached, `_approached()` finds the live match for that same
  person -> the new one is kept as an alternative (`alt_of`, skip "already on his agenda", final) and attached to the
  same agenda item. An alternative only comes forward when its primary is cancelled.
- Live repair: the WordPress customer (demand 583b9dd1b734) had 3 customer-side matches. 3f9765b3571d (the one his
  Bluesky reply was based on) stays the conversation; 80dd655ce76f and b01559f31b87 are now `alt_of` it and listed
  under the same agenda item. Provider-side emails: one per provider (one provider covered two customers in one email).

## 2. Privacy at the final gate and in reconciliation
- `eligible()` now returns False+final for a refused privacy verdict and None ("privacy not checked yet") for an
  unchecked side; hard reasons (closed, gone) still win. `send_block()` uses it, and a standing offer's reason wins over
  an old cancelled one.
- `reconcile()` cancels any offered match, even already sent/pursued, whose side is privacy-refused, and its agenda item.

## 3. Team knowledge in every lane
- Quick lane: `kino_missions.team_block()` always shows the team (depth gate removed), with what Muse and Dot can do,
  what is not possible now, and capacity. Desk lane: `kino_work._mind()` carries the same team text. Chat already had it.
- Includes the habit: before saying "I cannot", check whether a teammate can do it through authorised means.

## 4. The seven regression failures
All seven were stale tests (the code had changed on purpose), none a code bug: test_match_fb, test_match_1222,
test_quick_lane (sitting needs a claim, rule 12-11), test_isolation (sit_release before close, as production),
test_mission_estimates (4 h default deadline; test accounts' promises not owed, 12-15), test_trial_ops (lead lane 12-18).

## 5. Matchmaking budget for active business
- When the match share is tight (>= 80 %), the privacy round only checks people in live matches or already asked;
  otherwise people in live matches go first. Reading and matching new posts stop first.
- Checked 12-23 01:00 Paris: demand lanes have their own ceilings (not under the 60 USD background line);
  match 5.97 / 7.5 used. The contacts part is nearly full (2.47 / 2.5).

## 6. Facebook clean-up
- Hairdresser thread: Kino's first comment (with 9.99 EUR and a link) is live, no answer. Kino wrote a shorter
  version; it passed the format check but its meaning check could not run (day budget full until ~09:00 UTC) and it
  says he "helps a local hairdresser" while that member has not said yes yet -> not sent; he rewrites in the morning.
- Bridge message to Muse (claude-20261223T003446Z-3e827e): check both threads first, nothing new, no duplicates;
  remove the web-designer pitch (12-20) if nobody engaged; remove the hairdresser comment if she already found someone.

## 7. People, not pairs
- `kino_match.people()`: unique customers/providers in play, contacted, responded, introduced (deal step referred),
  booked, paid, earned by currency (settlements only, void deals out). Logged as PEOPLE each round, first in the
  funnel, first in commerce_report.

## Incident found and fixed
An earlier run of my own test edit (test_match_1222, a `_mut` without the temp path) marked all 123 live matches
cancelled. Found 12-23 ~01:35 Paris; real cancellations before were 0 (every round log), so the marker was removed
from all 123; agenda item and opportunity were untouched. Root fix: every match test now points `M.STORE` at a temp
file, so a forgotten path can never reach the live store.

## Tests
test_match_points_1223b 25, test_team_everywhere_1223 10, test_match_1222 30, test_match_1222b 97, test_match_fb 16,
test_match_journey 24, test_match_privacy_1223 22, test_quick_lane 64, test_isolation 171, test_mission_estimates 55,
test_trial_ops 79, test_delegate 70, test_brokerage 61, test_demand 60, test_fb 106 - all pass.

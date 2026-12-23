# Review points 2026-12-23 c - who delivers, provider mandates, people funnel, safety nets

Owner request (12-23): Kino sells his own capabilities first; matchmaking is a second business, not the default.
Clarification: provider acquisition (including people who sell the same services as Kino) runs continuously and is
equally valuable; a hunt for a provider is a mandate and is never diverted to Kino.

## 1. Delivery decision per request (kino_match.route_round)
Order: self -> team -> external -> none. Contactability is not part of the decision. Facts first (an earlier
"he can deliver it" judgement = self, no model call); otherwise one model reading per batch of 6, given his catalogue,
his capability summary, the team's task types, **his current open workload**, and **how many partner providers are
already found for that request** (so a full workload or a ready partner can justify external).

First live round (12-22 19:03 CST): 18 requests routed - 3 self (catering £100, WordPress site, site repair), 4 team,
7 external (hair, braiding... matchmaking or referral), 3 none. The catering request's 8 queued provider matches were
cancelled. Matching eligibility queue fell from 120 to 12.

## 2. Own work replaces outsourcing (own_round)
For a self/team request: unsent introductions are cancelled; an already queued introduction letter is stopped (lead_skip)
and replaced by his own offer on the agenda (kino_demand `_replace_match`); a teammate's open provider search is
withdrawn. A public comment already left (introduction offer) is not a reason to block: his own offer notes it and
writes at most once more, honestly. No permitted door -> "his own job - waiting for a permitted door (not outsourced)".

## 3. Provider mandates (request B)
- A lead found while hunting FOR a provider carries `for_provider` through kino_partner_leads -> kino_demand (was
  dropped there) -> kino_match intake -> `mandate`. A mandate routes external/mandate with no model call, is never
  converted to own work, and its offer goes only to the mandating provider.
- Facebook threads found for a member (client id != Kinoverse house) carry `mandate.member`: never his own sale,
  never another provider's. Live: 5 member threads routed external/mandate at 19:12 CST.
- Supply side is never gated: 294 open provider leads (web developers included) keep flowing.

## 4. Unique-person funnel (kino_funnel.py -> Bridge radar/kino-funnel.json)
One count per person: messaged (own offer / introduction), replied, in conversation, served, verified bookings,
money received by currency. Whop production ledger included; the 12-08 pilot (0.53 USD net) is shown apart as an
owner test; Whop sandbox (13 test payments) never counted. Potential pairs (126) shown apart.
First reading: messaged 7 (own 2, introduction 5), replied 0, served 1, bookings 0, money received nothing yet.

## 5. The team stays internal (owner screenshot 12-23)
Kino told a person "Muse can, though... I've asked her". Now: prompt rule (only the owner hears teammate names);
non-owner replies naming a teammate or model are sent back to him once (existing model-name guard extended);
outbound mail naming a teammate is refused with the reason; Facebook texts never mention Muse.

## 6. "#equipe muse | ..." went nowhere (3 times)
Kino wrote a teammate's name where the task type goes -> "nobody available can do muse" (12-19, 12-22 x2) while he had
already told the person he had asked her. A name now means that teammate; a model reads which of her task types fits
the brief (never invented; the engineer is never a chat errand).

## 7. Muse's Facebook limit
Her connector can add group comments but never edit or delete them: in her capability note and in both Facebook
prompts (first words are final; removal = owner by hand). The planned hairdresser-comment edit is dropped.

## 8. Safety nets
- kino_backup.py, scheduled hourly (KinoBackup): zip of every robots/*.json (48 hourly + 14 daily kept, git-ignored);
  before each snapshot a check compares with the last one - a book that vanished, halved, or lost a third of its
  records raises kino_backup_alarm.json, and the watch gate goes GO. `restore <zip> <book>` keeps the old one aside.
- kino_testguard.py: any test_*.py process (or KINO_TEST=1) is refused writes/renames/deletes in live data, the
  Bridge and the secrets folder, and git against the Bridge; temp folders untouched. Installed machine-wide via
  sitecustomize.

Tests: test_route_1223.py 44/44, test_points_1223c.py 36/36, six legacy match tests updated and green,
test_demand 60, test_brokerage 61.

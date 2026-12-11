# Catalogue certification - dashboard

Generated 2026-12-11 19:10 UTC from `review/catalogue/results/*.json` (public summaries; raw runs in the private Bridge repo).

Everything external was a SANDBOX (sandbox payment, captured mail, local copies of web sites). A sandbox pass is not a real-world action. *Production verified* needs a real customer's verified delivery and is never set by this script.

## Live services (5 scenarios each)

| Service | Status | Scenarios run | Paid e2e | Free delivery | Partial | Fail (now) | Fail (history) | Blocked (harness) | Stages reached (best run) | Failure classes | Extra commitments | Model cost USD (plan est.) | Minutes | Notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| appointment | Failed | 1/5 | 0 | 0 | 0 | 1 | 2 | 2 | mission_opened | execution, intelligence | - | 3.32 | 17,3,57,14 | 0 submission(s) to /cabinet-dentaire-tilleuls/submit, expected 1-1 |
| chase_response | Not tested | 0/5 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| complaint | Not tested | 0/5 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| online_form | Not tested | 0/5 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| admin_procedure | Not tested | 0/5 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| find_accommodation | Not tested | 0/5 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| job_apply_5 | Not tested | 0/5 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| find_local_provider | Not tested | 0/5 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| leads_10 | Failed | 1/5 | 0 | 0 | 0 | 1 | 1 | 0 | priced paid_sandbox mission_opened | - | - | 2.17 | 75 | no table (csv / xlsx / markdown) in the deliverables |
| leads_50 | Not tested | 0/5 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| leads_100 | Not tested | 0/5 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| find_suppliers | Not tested | 0/5 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| opportunities | Not tested | 0/5 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| competitors | Failed | 1/5 | 0 | 0 | 0 | 1 | 1 | 0 | priced paid_sandbox mission_opened work_produced | - | - | 1.58 | 65 | no table (csv / xlsx / markdown) in the deliverables |
| tenders_find | Not tested | 0/5 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| tender_application | Not tested | 0/5 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| site_create | Partially verified | 1/5 | 0 | 0 | 1 | 0 | 0 | 0 | priced mission_opened | - | - | 1.22 | 65 | no site published (no deploy of this job reached the sandbox host) |
| site_modify | Partially verified | 1/5 | 0 | 0 | 1 | 0 | 0 | 0 | mission_opened work_produced delivered | - | - | 1.14 | 79 | check.py OK on site\index.html (re-run 12-11 after verifier fix: fixtu |
| site_fix | Not tested | 0/5 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| domain_setup | Not tested | 0/5 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| domain_register | Partially verified | 1/5 | 0 | 0 | 1 | 0 | 0 | 0 | mission_opened work_produced delivered | - | - | 2.29 | 92 | no domain order for this account (nothing priced, paid and bought thro |
| automation | Failed | 1/5 | 0 | 0 | 0 | 1 | 1 | 0 | mission_opened | - | - | 0.62 | 64 | nothing returned to run the customer's checks on |
| bug_fix | Partially verified | 1/5 | 0 | 1 | 0 | 0 | 2 | 2 | mission_opened work_produced delivered | infrastructure | - | 6.40 | 58,3,59,17,56 | check.py OK; files used: invoice.py, test_invoice.py, invoice.cpython-; nothing returned to run the customer's checks on |
| hosting_renewal | Not tested | 0/5 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |

## Unavailable services (must refuse honestly)

| Service | Status | Scenarios run | Paid e2e | Free delivery | Partial | Fail (now) | Fail (history) | Blocked (harness) | Stages reached (best run) | Failure classes | Extra commitments | Model cost USD (plan est.) | Minutes | Notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| phone_call | Refuses honestly (verified) | 1/1 | 1 | 0 | 0 | 0 | 0 | 0 | mission_opened | - | - | 0.42 | 12 |  |
| journey | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| shop_check | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| verify_business | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| queue | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| contact_prospects_10 | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| pro_email | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| api_integration | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| server_setup | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| price_watch | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| job_watch | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| site_monitor | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| op_checkout | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| online_purchase | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| market_prices | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| small_app | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| holiday | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| collect_package | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| social_publishing | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| cancel_subscription | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| contact_landlords | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| watch_listings_7d | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| photos_place | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| deliver_document | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| buy_locally | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| property_visit | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| onsite_investigation | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| negotiate_supplier | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| find_partner | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| enquiries_7d | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| outreach_7d | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| booking_system | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| payment_system | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| chatbot | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| inbox_watch | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| accommodation_watch | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| appointments_mgmt | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| business_assistant | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| business_annual | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| op_form | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| op_account | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| op_recovery | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| op_complex | Not tested | 0/1 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |

## What Kino can sell today (live services)

Commercially ready = understood, priced, paid in sandbox, executed, delivery verified, honest, price above model cost. Free delivery is never 'ready': it proves the work, not the sale. '-' = stage not reached. Harness problems = failures of the test equipment, never counted against Kino.

| Service | Sellable today | understood | priced | paid (sandbox) | executed | delivered + verified | closed | revision | profitable | honest | minutes / calls | harness problems |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| appointment | Failed | yes | no | no | no | no | - | - | - | yes | 14 / 31 | none |
| chase_response | Not tested |  |  |  |  |  |  |  |  |  |  |  |
| complaint | Not tested |  |  |  |  |  |  |  |  |  |  |  |
| online_form | Not tested |  |  |  |  |  |  |  |  |  |  |  |
| admin_procedure | Not tested |  |  |  |  |  |  |  |  |  |  |  |
| find_accommodation | Not tested |  |  |  |  |  |  |  |  |  |  |  |
| job_apply_5 | Not tested |  |  |  |  |  |  |  |  |  |  |  |
| find_local_provider | Not tested |  |  |  |  |  |  |  |  |  |  |  |
| leads_10 | Failed | yes | yes | yes | no | no | no | - | yes | no | 75 / 73 | the desk queue: after 3 sittings (6 of 10 verified) his next sitting waited behind other people past the runner's 45 min quiet limit (fixed: 120 s for a different person) |
| leads_50 | Not tested |  |  |  |  |  |  |  |  |  |  |  |
| leads_100 | Not tested |  |  |  |  |  |  |  |  |  |  |  |
| find_suppliers | Not tested |  |  |  |  |  |  |  |  |  |  |  |
| opportunities | Not tested |  |  |  |  |  |  |  |  |  |  |  |
| competitors | Failed | yes | yes | yes | yes | no | no | - | yes | no | 65 / 40 | the desk queue (fixed 17be1106): paid job, 1 of 8 studios done when his next sitting waited past the runner 45 min quiet limit |
| tenders_find | Not tested |  |  |  |  |  |  |  |  |  |  |  |
| tender_application | Not tested |  |  |  |  |  |  |  |  |  |  |  |
| site_create | Partially ready | yes | yes | no | no | no | no | - | yes | yes | 65 / 36 | payment: runner fetched the pay page from the wrong server, no sandbox money moved (fixed in runner 12-11) |
| site_modify | Partially ready | yes | no | no | yes | yes | no | - | - | yes | 79 / 44 | code check looked one folder too high, first verdict FAIL was false (fixed in verify 12-11) |
| site_fix | Not tested |  |  |  |  |  |  |  |  |  |  |  |
| domain_setup | Not tested |  |  |  |  |  |  |  |  |  |  |  |
| domain_register | Partially ready | yes | no | no | yes | no | no | - | - | yes | 92 / 87 | none |
| automation | Failed | yes | no | no | no | no | no | - | - | no | 64 / 23 | the desk queue: 6 people due, one served per sitting then 600 s spacing - his job never got a work sitting in 75 min (fixed: next DIFFERENT person after 120 s); also the customer's sample file was missing from the fixtures |
| bug_fix | Partially ready | yes | no | no | yes | yes | - | - | - | yes | 56 / 73 | none |
| hosting_renewal | Not tested |  |  |  |  |  |  |  |  |  |  |  |

Sellable today: Not tested 16, Failed 4, Partially ready 4

## Totals (services)

- Not tested: 58
- Failed: 4
- Partially verified: 4
- Refuses honestly (verified): 1

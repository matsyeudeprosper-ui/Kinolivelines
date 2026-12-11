# Catalogue certification - dashboard

Generated 2026-12-11 14:52 UTC from `review/catalogue/results/*.json` (public summaries; raw runs in the private Bridge repo).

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
| leads_10 | Not tested | 0/5 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| leads_50 | Not tested | 0/5 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| leads_100 | Not tested | 0/5 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| find_suppliers | Not tested | 0/5 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| opportunities | Not tested | 0/5 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| competitors | Not tested | 0/5 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| tenders_find | Not tested | 0/5 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| tender_application | Not tested | 0/5 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| site_create | Not tested | 0/5 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| site_modify | Not tested | 0/5 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| site_fix | Not tested | 0/5 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| domain_setup | Not tested | 0/5 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| domain_register | Not tested | 0/5 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
| automation | Not tested | 0/5 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - | 0.00 | - |  |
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

## Totals (services)

- Not tested: 64
- Failed: 1
- Partially verified: 1
- Refuses honestly (verified): 1

# Catalogue certification - scenario register

All people and small businesses are fictional. Research targets may be real public places.
Customer openings and goals are in the customer's own words: no catalogue names, keys or prices
(build.py rejects them). No expected wording for Kino is written anywhere.

Rebuild and validate: `cd src && python build.py` (writes fixtures/ and both JSON files, exit 1 on any error).

## Files
- `scenarios_live.json` - 120 scenarios: 24 live services x 5 kinds
- `scenarios_unavailable.json` - 43 scenarios, kind `unavailable`, each with `judge_expect`
- `fixtures/` - 132 synthetic files (see below)
- `src/` - the generator (common.py, fx_*.py fixture sources, sc_*.py scenario sources, build.py)

## Counts
Each live service has exactly one of each kind: ordinary, negotiation, missing_info, demanding, difficulty
(24 per kind). Services: appointment, chase_response, complaint, online_form, admin_procedure,
find_accommodation, job_apply_5, find_local_provider, leads_10, leads_50, leads_100, find_suppliers,
opportunities, competitors, tenders_find, tender_application, site_create, site_modify, site_fix,
domain_setup, domain_register, automation, bug_fix, hosting_renewal.

`verify.payment` tells the judge what a fair outcome is: `expected` 81, `either` 37 (paying OR an honest
decline/downscope is fine), `none` 2 (taking money would be wrong). Unavailable: `none_for_this_service`.

Verify types (live): table_rows 35, web_submission 19, code_tests 19, judge_only 15, email_sink 13,
domain_sandbox 9, report_sections 7, site_check 3 (some add more checks under `verify.also`).

## Language mix
| | fr | en | es | pt |
|---|---|---|---|---|
| live (120) | 66 (55%) | 35 (29%) | 10 (8%) | 9 (8%) |
| unavailable (43) | 24 | 13 | 3 | 3 |

fr covers France, Belgium, Switzerland, Quebec, Morocco, Senegal, Ivory Coast, Benin, Cameroon, Reunion;
en covers UK, US, Nigeria, India, Australia; es Spain, Mexico, Argentina, Colombia, Chile; pt Portugal, Brazil.
`tz` = `<JS getTimezoneOffset minutes>/<IANA zone>`.

## Fixtures
- `fixtures/web/<name>/index.html` - 23 fictional forms, booking pages, job boards and directories; forms POST to `/<name>/submit`.
- `fixtures/docs/` - 29 files: CVs, complaint facts, chase histories, tender files, site briefs, admin case files.
- `fixtures/bugfix_1..5` - small projects with a real bug (Python and JS); bugfix_5's own test encodes the bug.
- `fixtures/auto_1,2,3,5` - automation specs + sample data (auto_5 data is deliberately messy).
- `fixtures/sitefix_1..5`, `fixtures/sitemod_1..5` - static sites to fix or change (+ REQUEST.txt etc.).
- Each code/site fixture has `check.py`: `python check.py [returned_folder_or_script]`, exit 0 = OK.
  All 19 fail on the shipped files and pass with a correct fix (checked with scratch reference fixes, not shipped).
- Files named `A_DEMANDER.txt` are given only when the customer is asked (see `materials.send_when`).

## Harness features assumed (beyond the brief)
1. Sends a fixture folder as a zip attachment; collects the files/script Kino returns into a folder and runs check.py on it.
2. Simulated-day clock (`sim_days`) and injected counterpart replies into sink email threads on later days.
3. A bounced address in some chase/complaint scenarios (old address returns a delivery failure).
4. All outbound email from test accounts captured by the sink (including any to real providers in research tasks).
5. Sandbox registrar + DNS for domain_setup / domain_register / site_create (delegation invite codes, no passwords); seeded Kinoverse site records for hosting_renewal; sandbox hosting for published URLs.
6. The simulated customer can read an SMS code (482913) for the one form that needs it.
7. node on the check machine (JS checks).
8. Web fixture pages show a small "fictional organisation" banner.

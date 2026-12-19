# Kino acquisition roadmap — NEXT implementation priority

Owner-approved direction, 2026-12-20. Status: **NEXT / approved for engineering and validation**. This document records the strategy; it does not enable any outreach, connection, spending, or payment permission.

## Objective

Evolve the existing demand radar, supplier registry, consent-based user network and delegated jobs into one multi-business acquisition engine. Find customers and suppliers for Kinoverse and for consenting business users, internationally and in any supported language. Optimize for attributable qualified inquiries, appointments, completed sales and real net contribution, not posting volume.

## 1. Two complementary channels

- Demand detection: use the existing Kino/Dot/Muse search, public or otherwise expressly permitted sources and verified contact routes; prioritize genuine unresolved hot (<1 hour) and warm (<3 hours) commercial demand.
- Demand generation: create useful, accurate, approved marketing content from the business's authorized product/service assets; publish on its authorized business channels, direct interested people to its own landing page or permitted inbox, and qualify inbound inquiries. Promote consenting partners on Kinoverse's own business Page only as clearly identified partner promotion.
- Reuse the current lead ledger and deal book with an explicit business scope; do not build a duplicate global hunt or assume a commission exists. No paid ads or paid prospecting services in the initial pilot.

## 2. Business workspace and connector authorization (mandatory foundation)

- Create a tenant/business workspace with services/products, prices, geography, languages, availability, brand assets, target buyers and permitted channels. Each business owner explicitly chooses the scope and campaign rules.
- Use only official, supported authorization flows (OAuth or official business/asset/task access, as applicable). Validate exact connector operations; a connector's advertised capabilities are not enough to prove live permissions. Prefer narrowly scoped business Page/professional-account rights, not personal-profile sessions or full admin rights. Never ask for client passwords or share session cookies.
- Bind every connector to immutable business_id, connection_id, platform asset/account ID, authorized actions and current grant. Enforce server-side ownership, actor, action, scope, validity and platform rules on every read/write and webhook; fail closed if missing, revoked, expired, ambiguous or mismatched. Never fall back to another tenant's or Mike's personal connector.
- Store credentials securely outside Git, prompts, messages, logs and public artifacts. Separate each tenant's inbox, CRM/leads, calendar, media, campaign history, audience and permissions. Do not copy private messages/group member data or customer records into the shared Bridge. Delegate only minimized, purpose-authorized data and business-scoped job IDs; results must return exclusively to the correct workspace. Audit action, asset, business and result, support revoke/pause and retention/deletion.
- Muse's current owner-linked Facebook connector is **not** a multi-tenant client grant. Until independent business-scoped connections and permissions are proven, it may only be used within its existing authorized scope, not as a proxy to access personal data or operate client accounts. Public research and separately authorized Kinoverse Page promotion may continue within existing rules. No bypass of access restrictions, rate limits, group rules, or consent requirements.

## 3. Prioritized connector rollout

1. Kinoverse Facebook business Page: verify exact allowed publishing/insight actions; separate it from any personal profile. Test one approved organic content campaign.
2. Authorized Messenger/business inbox, then Instagram professional account and other relevant channels: inbound responses within platform rules, AI identity disclosed, consent and opt-out respected. No unsolicited private messaging.
3. Business email and calendar: reply, qualify, book and follow up within authorized scope; no personal inbox or calendar leakage.
4. Client-specific commerce/catalogue integrations only when required by the business and supported by their connector. No Stripe or PayPal integration. Whop remains Kino's customer payment gateway; business customers pay their provider/merchant directly where appropriate. Any fee or referral commission requires agreed terms and eligible selling/payment arrangements.

Each connector may require one-time owner/business authorization and platform approval. Daily operation should be autonomous only for the verified allowed actions; stop when authorization or functionality is missing. Do not expand rights in the name of autonomy.

## 4. Pilot and acceptance

- One Kinoverse organic campaign and one explicitly consenting client business; do not infer a business's catalogue, location or customer preferences or use real client accounts without authorization.
- For each campaign, record content source, qualified/contactable leads, inbound conversations, responses, appointments/orders, attributed sales, costs and settled net revenue; keep the two workspaces independent.
- Pass negative tests: client A requests client B's inbox, personal account access, wrong Page ID, expired/revoked token, assistant tries to access another tenant or use an owner connector, forged webhook, duplicate contact, unapproved paid advertisement, stale/missing capability. All denied without data disclosure or action.
- Pass positive tests with test accounts: correctly scoped content draft/publish (where authorized), inbound inquiry, booking, audit and revocation. Verify end-to-end live action only on authorized assets; record actual capabilities and failures. Observe a 7-day pilot; assess results against real conversions, not synthetic claims.
- Preserve the existing spending guards, demand/supplier loops, agent capacity limits, consent-based introductions, verified supplier/commission gates, Whop decision and final operational judgement by Kino. No new daily task for Mike except unavoidable one-time setup or genuine authorization blockers.

## Engineering handoff

Claude: implement in bounded phases. Begin with business identity, credential/asset scope and cross-tenant authorization tests, then organic campaign and inbox flows. Reuse existing coordination and delegated-task infrastructure; Muse and Dot contribute approved business-scoped research/media as their capabilities allow. Report code/test evidence, deployment status, remaining one-time account setup, and real pilot outcomes before claiming autonomy.

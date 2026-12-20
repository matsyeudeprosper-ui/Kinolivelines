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

## 5. Owner-approved positioning, distribution and landing-page content (2026-12-20)

**Priority: NEXT — alongside the acquisition pilot.** Kinoverse should not compete as another general-purpose chatbot. Sell tangible outcomes, not model intelligence or access to a chat interface. Kino is a personal and commercial AI agent ("Rainmaker" as an internal positioning concept): acquire customers and jobs, source providers, connect complementary needs, execute or coordinate work, and continually identify opportunities to grow members' businesses. Muse, Dot and other available tools are teammates, not separate products the customer needs to learn.

### Market focus and offer

- Initial audience: small businesses and independent professionals seeking new customers, alongside the digital jobs Kino can already deliver. Keep the broader concierge and supplier-matching offer for relevant requests; do not promise unverified capabilities or guaranteed sales.
- Four customer entry points: "Need more customers?", "Need something done?", "Looking for something?", and "Looking for work?". Each must route into the same Kino with a clear, relevant next step. A business should be able to request customer acquisition through Kino alone, without opening social accounts or managing daily campaigns. Obtain the necessary business facts and authorization before acting; only use client-owned accounts if the client explicitly wants and authorizes that optional mode.
- Demand-first distribution: find genuine buyer requests in permitted public communities and job sources; find relevant business needs and mutually beneficial partnership opportunities; publish useful, approved organic content from authorized channels. Give relevant prospects a direct continuation into Kino chat with context where appropriate. No bulk spam, guessed contacts, group-rule violations, forced account creation, paid prospecting services or paid ads in the initial pilot. Do not treat a shared chat link as identity verification or expose private data to its holder.
- Market outcomes rather than a list of AI features: appointments and qualified inquiries, completed digital jobs, sourced providers and suitable projects. Use the existing partner pipeline, supplier registry, deal book, agent delegation and consent controls. Respect the current authorization and capacity limits; no new daily work for Mike.

### Landing pages — content refresh before scaling distribution

Apply this value proposition across the main Kinoverse website, relevant service/offer pages, campaign-specific entry pages and onboarding. Audit the existing public copy and implement consistent, uncluttered messaging; preserve current visual identity, functionality, links and navigation unless separately approved. The owner-approved direction for primary English copy is:

- Brand headline: **Kino s'en occupe.**
- Value proposition: **More customers. More opportunities. Less work.**
- Descriptor: **Your personal and commercial AI agent.**
- Supporting line: **Tell Kino what you need. Let him get to work.**
- Primary CTA: **Meet Kino** / start the relevant conversation.
- French-facing message: **Besoin de quelque chose ? Kino s'en occupe.** Translate/adapt the offer naturally to existing supported languages; do not restrict acquisition to a country or language.

Use concrete, truthful service examples and a simple how-it-works flow (tell Kino the need → he assesses and proposes the next step → he executes or coordinates within authorization → user receives a result). Disclose Kino's AI identity clearly. Show verified work samples, transparent approved prices and actual case studies when available; never fabricate testimonials, customers, revenue, guarantees or completed work. If an offer is still in pilot, make that clear.

### Commercial model and validation

- Free conversation/initial assessment within the existing free allowance; agreed fixed-price digital work; agreed acquisition fee or success-based fee where measurable; agreed referral commission for brokered work; optional recurring assistance where justified. Confirm terms, authority, payment eligibility, provider availability and verification before commitments. Whop remains the sole approved Kino service payment gateway; no Stripe or PayPal. Do not introduce new prices or payment routes through marketing copy.
- First validate the customer acquisition offer with a consenting business and a Kinoverse campaign; track actual qualified contacts, replies, booked appointments/orders, completed work, settled revenue, costs and repeat customers. Evaluate a 7-day pilot on real results rather than raw reach or number of posts.
- Before publishing: review mobile and desktop pages, accurate service coverage/prices, translated copy, working CTAs and chat handoff, privacy and authorization, and no unsupported promises. Record the files changed, screenshots/test results and actual deployment status for review. Landing page changes must not silently expand outreach, permissions or spending.

## Engineering handoff

Claude: implement in bounded phases. Begin with business identity, credential/asset scope and cross-tenant authorization tests, then organic campaign and inbox flows. Reuse existing coordination and delegated-task infrastructure; Muse and Dot contribute approved business-scoped research/media as their capabilities allow. Report code/test evidence, deployment status, remaining one-time account setup, and real pilot outcomes before claiming autonomy.

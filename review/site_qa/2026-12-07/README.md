# kinoverseai.com QA - 7 December 2026

Tool: `node live/review/site_qa.mjs https://kinoverseai.com/ review/site_qa/2026-12-07` (deployed site, Edge headless).

**Result: 72 checks, 0 with problems.** Pages: index, services, legal, privacy, terms, refunds - EN and FR. Widths: 320, 360, 390, 430, 768, 1440 px.

Each check: no element sticks out sideways (every element measured, not only page width), no JS error, every link into Kino Chat carries `?src=`, the language button points to the twin page, menu opens / covers the screen / takes focus / closes with Esc / gives focus back (<= 768 px), the phone "Talk to Kino" pill appears after the hero (< 700 px), the Meet Kino box shows a reply (390 + 1440).

In this final run the Meet Kino server was mocked (this server's IP had used its free messages). The run before it used the real server from the site origin - 3 real replies, all fine:

- `index.html` @1440: "Mostly I talk with people, and that's free. I can also help with everyday things like organising, writing, booking, or sorting out a delivery, and with small bu..."
- `fr/index.html` @390: "Pas mal de choses, dans l'ordre : discuter avec toi, t'aider au quotidien (écrire, organiser, trouver ou réserver un truc, régler une livraison ou une réclamati..."
- `fr/index.html` @1440: "Surtout discuter, et tu peux me demander ce qui te trotte, trading ou pas. Pour les vrais travaux (un site, les réseaux d'un petit commerce, une démarche à régl..."

That earlier run also had one bad check: EN home @390 got Cloudflare's old cached page in the first minute after the deploy (old h1, no box). All later loads served the new site.

Other checks done by hand:

- `POST /meet_chat` from Origin https://kinoverseai.com: 200, `Access-Control-Allow-Origin: https://kinoverseai.com`, `Vary: Origin`, `no-store`; limit counter works (`left` goes down; 6 per visitor per day, 150 a day for everyone).
- A site link `kinochat?src=area&ask=...`: the gate keeps the request, and after sign-in (kctest997) the chat composer is pre-filled with it; nothing is sent by itself; 0 JS errors.
- Phone homepage height: old 16,217 px at 390 px; new about 6,500 px.

Files: `*_first_screen.png` = what a visitor sees first; `*.jpg` = full page; `*_menu_390.png` = open menu; `results.json` = every check.

Update (same day): "Sign in" and "Create a free account" added (header on desktop, phone menu, footer); they open Kino Chat on the matching form (#in / #new). Re-run on the deployed site: 72/72 OK.

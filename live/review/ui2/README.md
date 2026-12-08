# Kino interface v2 (approved design)

One conversation page. Everything else slides in as a panel.

## How it is built

- The production page `kinochat_page.html` is **not changed**.
- Two new files are laid over it by the server: `kino_ui2.css` (look) and `kino_ui2.js` (panels, sphere, gestures).
- The script runs inside the page's own script, so every existing function keeps working: voice, camera, files, calls,
  orders, groups, search, payments, history.
- One new server call, `ui_panels`, gives the panels their real numbers (`robots/kino_ui.py`).
  It only reads. It answers for the signed-in member only (`own_cid` gate).

## How to see it

- Preview: open the chat with `?ui=2` at the end of the address.
- Go live for everyone: create the empty file `live/kino_ui2.on`. Old look stays at `?ui=1`.
- Go back: delete `live/kino_ui2.on`. Nothing else to undo.

## The sphere

Painted once by `make_orb.py` (arithmetic, no outside image). Two small pictures turn slowly in opposite directions.
Only `transform` moves: light on battery. Reduced-motion setting stops it.
States come from real activity only: available, listening, speaking, thinking, working, studying, resting.

## Panels

Discussion, En ce moment, Missions, Apprentissage, Mémoire, Créativité, Ressources, Réglages.
Open from the ⋯ button or a swipe from the right edge. The avatar opens En ce moment.
Close with ✕, swipe, Escape, tap outside or the phone's back button.
The half-written message, scroll place and running activity are kept.

## Tests (no server, no model, no real person)

`python -X utf8 review/ui2/harness.py` and `... harness.py empty`

Edge browser, every network call answered with made-up data. Sizes: Android 412×915, iPhone 390×844,
small 320×568, desktop 1440×900. Screenshots in `gallery/` (made-up data only; `empty_` = a brand-new account).

`python -X utf8 review/ui2/live_check.py` looks at the real local server as a test account only (sends no message).

Last run: harness 81 ok, empty 78 ok, live check 14 ok, 0 fail.

## Honest gaps (backend not ready — shown as it is, nothing invented)

| Reference picture shows | What exists | What the panel shows |
|---|---|---|
| "Expériences aujourd'hui" | total lived experiences only | lived / 100 goal |
| Memory: apprentissages / expériences / réflexions per member | per-member moments, notes, decisions, standing wishes, jokes, starred | those real categories with real counts |
| Mission progress % | step / plan when a plan exists | step count; no plan → says so, no percentage |
| Mission blockers, verified result | stage text, status, files | those three |
| Languages | French, English | those two |
| Memory correction | edit and delete per line | plain browser prompt (to refine) |

## The sphere is his real face (2026-12-08)

`robots/kino_face.py` reads his real state once (slow mood, living feelings, body fatigue) and uses it twice:
- `read()` -> `kf` in the chat payload; `face()` in `kino_ui2.js` turns it into light and pace: golden = glad or touched,
  violet = intrigued, orange-red = something on his mind, veiled = a bit low; pace from his energy, brightness from the mood
  of the last days. No reading = his own colours. Only strengths and families of feelings leave the server, never a cause.
- `know()` -> lines in his own memory: what he looks like, what the sphere shows right now, and the screen this person
  sees (new look or former page). So he recognises his picture and can describe the interface.

`gallery/faces_strip.webp`: own colours, glad, intrigued, uneasy, low. `gallery/android_1b_attach.webp`: the new + sheet.
Not done: the canvas sphere on the other pages (site, meet page) still shows only rest/think/speak/worry.

## Live for everyone, the writing card, and Kino handling the screen (2026-12-08)

**Live:** the owner said "activate the new app design to all users". `live/kino_ui2.on` exists on the server (the flag is
never in Git); the former page stays reachable at `?ui=1`.

**Writing card** (owner: "terrible typing experience compared to Claude and ChatGPT"): in the field or with text, the pill
opens into one card - the text on top at 16.5 px, growing with the message up to 40% of the screen and scrolling inside
after that, the tools (+, camera, send) in one row under it. Empty and left, it is the small pill again. Class `kw` on the
footer, CSS grid, the page's own buttons and handlers untouched. Shots: `gallery/android_11_writing.webp`,
`gallery/android_11b_writing_long.webp`.

**Kino knows the whole screen and can open any part of it** (owner: "he should control the full UI"):
- `robots/kino_face.py` `SCREEN` is the one map: id, name, what the person finds there. His knowledge (`know`), what he
  may open (`target`) and the page all read the same ids.
- A line `#ecran <name>` with his message puts `ui` on that message; the page opens that part once, only for his newest
  message, only while it is fresh (a reload never throws a panel at the person). Parts: the eight panels, the menu, the
  attach sheet, back to the conversation. An unknown name opens nothing and is logged `SCREEN_UNKNOWN`.
- When to open is his judgement (the text gives him the reason, not a rule).
- **A change of the interface cannot ship unknown to him:** `review/kino_regress.py` check "screen: his map of the
  interface matches the page" fails when the panels in `kino_ui2.js` and `SCREEN` differ.
- Tested: harness (`KUI.show` opens settings / attach sheet / closes; unknown opens nothing) and one real exchange as a
  test account: asked where to make the text bigger, he answered and opened Réglages.

**Not done / weak:** he opens a panel, not a precise row inside it (no scroll-to or highlight yet); he cannot change a
setting for the person; text inside the panels is described in his map by hand (the check covers the list of panels, not
each row); the canvas sphere on the other pages is still not wired to his real state; the launcher icon needs an APK rebuild.

### Follow-up, same day (2026-12-08)

- **Learning panel = admin only.** The server no longer sends the learning data to a member's page (`ui_panels`), the
  page hides the row and refuses to open it, and Kino's own map of the screen (`kino_face.screen(admin)`) leaves it out
  for members, so he never points a member to a part they do not have.
- **No flash of the former look at start.** Two causes, both closed: the `ui2` class is now on `<html>` in the served
  page (before, the script at the end of the page added it, so the first paint used the former styles); and the start
  page a signed-in person only passes through paints nothing while it redirects, and uses the new colours when shown.
- Checks after the change: regress 15 OK, android harness 49 OK.

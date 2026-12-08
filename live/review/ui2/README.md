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

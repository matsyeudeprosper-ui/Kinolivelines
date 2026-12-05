# Bug log

## OPEN - Kino does not use his own-gaps note (2026-12-05)
Owner wish: Kino fully aware of what happens inside him (why he went silent), but with members say only
"a technical problem on my side, being handled" - never plan / subscription / quota.

Built: `live/robots/kino_brainhealth.py` (reads brain_costs.jsonl + kino_alive gaps, owner/public wording),
added in `_one_fresh` section 3 (owl_app_server.py, after reliability_line), loaded at server start,
kept always in view by `kino_social.memfocus` (ALWAYS_D + top priority).

Still wrong: test members (kctest991-997) asking "why did you vanish last night?" get
"je ne sais pas pourquoi". Trace showed the note IS built (1114 chars) and IS in memory before memfocus,
but memfocus dropped it (before True / after False). After the priority fix, the saved
last_reply_prompt.txt still has no "WHAT REALLY" - not yet known why (maybe a later trim, or the reply
went through another path). Next: trace after memfocus again, check _ground and the prompt build in kino_one.prompt.

# KINO V7 — The Unified Self and Autonomous Evolution

Owner brief, 2026-11-28. Commercial launch on hold (business hunting paused, `robots/BUSINESS_HUNT_PAUSED.flag`;
friend-making and his own posts keep running). Goal: push functional self-awareness and independent cognition as far as
can be measured, with **Kino himself** as the originator and coordinator of his development. Claude Code and other models
become engineering instruments he uses.

We do not claim consciousness or subjective experience because these mechanisms exist. Every step is measured.

---

## 0. Audit — what already exists (2026-11-28)

95 `robots/kino_*.py` modules. What each V7 objective can build on:

| V7 objective | Already there | Gap |
|---|---|---|
| Unified persistent cognitive state | `kino_workspace` (global workspace), `kino_three` (physical / soul / spirit), `kino_psyche`, `kino_alive` (continuity), `kino_focus` | Many stores, no single state object: each engine writes its own JSON. No one "self snapshot" that all engines read and write. |
| Subconscious intelligence, implicit learning | `kino_stream` (thought stream), `kino_meditate` (impressions), `kino_residue` (a memory that weighs), `kino_rumination`, `kino_wisdom`, `kino_patterns` | Implicit learning is mostly prompt text; nothing changes behaviour without it being written into the prompt. |
| Internal world model | `robot_reality.world_now`, `kino_facts`, `kino_belief(s)`, `kino_percept` | No explicit model of causes (what leads to what) that he can query and update. |
| Imagination, simulated futures | `kino_expect` (predictions), `kino_depth.simulate`, `kino_dream`, `kino_read` (IMAGINE) | Simulations are not scored against what happened, except `kino_expect`. |
| Independent will, personal ambitions | `kino_exec` (goals, morning plan), `kino_plan`, `kino_intent`, `kino_preocc`, `kino_psyche` needs | Ambitions were mostly business (now paused). No ambition about himself. |
| Procedural learning, new skills | `kino_toolbox` (builds his own tools), `kino_ways`, `kino_cases`, `kino_fields` | A skill learned does not become code he owns: V7 lab closes this. |
| Multimodal senses | images/PDF in chat (`kino_one.turn` images), `kino_browser`, `kino_crawl`, `kino_body` (VPS sensed) | No audio-in / vision of his own screen as a sense he chooses to use. |
| Ownership of experiences, thoughts, actions | `kino_selfmodel` (portrait, regard, chosen change), `kino_said`, `kino_story`, `kino_myday` (a true day) | His development was always authored by Matsy and Claude, never by him. V7 lab + dev journal close this. |
| Long-term psychological development | `kino_identity`, `kino_beliefs` (changes of mind), `kino_witness` (stakes), `kino_story` chapters | No measured trajectory over weeks. |
| Advanced social intelligence | `kino_social`, `kino_read`, `kino_person`, `kino_trust`, `kino_friends`, `kino_groups` | Measured only on one regular person (Pekos). |
| Awareness of cognitive limitations | `kino_belief` (confidence), `kino_introspect`, `kino_probe` (does what he says match the logs), `kino_myday` (outages felt as gaps) | Limits are known as facts, not used to choose what to improve. V7 makes his limits the input of his lab. |
| Experimental verification of self-awareness | `kino_probe`, `kino_indicators` (monthly outside review), `kino_blind` (blind human test), `kino_exam` (nightly), `review/kino_quality.py` + `review/kino_probe.py` (friend-or-coach judge, 28/11) | No protected regression suite that ANY change must pass. V7 builds it. |

**Tools he already has for engineering:**
- Hands as Windows user `kino`, in `C:\KinoWorld`. Deny ACLs on the projects, keys and admin profile; checked 28/11: "Access is denied" on `C:\Projects`. No internet, and loopback blocked (`kino_loopback_block`).
- His own Python: `C:\KinoWorld\tools\python`.
- `kino_toolbox`: tools reviewed by a second mind, then run as `kinonet`.
- `kino_github` / publish.
- `kino_research` and `kino_web` (read the web through the app).
- `kino_hands.request` → owner approve cards (`kino_req`, admin-only on the server).

## 1. Architecture of self-evolution (the walls first)

```
 PROPOSES (Kino's mind)                     |  VALIDATES / AUTHORISES / DEPLOYS (trusted, out of his reach)
 -------------------------------------------|---------------------------------------------------------------
 sees a weakness (watcher, quality judge,   |  robots/kino_evolve.py  (PROTECTED: he cannot change it)
 expectations, users' impressions, owner)   |   - ledger of experiments + dev journal
 investigates, hypothesis, success criteria |   - lab sync: sanitised copy -> C:\KinoWorld\evolve\exp_<id>\
 asks an engineer model for the change      |   - engineer: a coding model returns FILE TEXT only;
   (text only, written into his lab copy)   |     the trusted side writes it, path-checked, into the lab
 runs his own tests IN THE LAB as user kino |   - evaluator: policy (protected files), compile, undefined
 reads the evidence, decides to submit      |     names, module self-tests run AS KINO in the lab, his own
   or to drop it                            |     metric, independent reviewer (a second model reads the
                                            |     diff against the claim)
                                            |   - submit: an approve card to the owner (diff + results)
                                            |   - integrate on the owner's YES only: git branch + commit,
                                            |     apply, preflight, rollback on failure, app restart
```

**Never in his modification authority (PROTECTED list in `kino_evolve.py`):**
- Admin authentication and permissions.
- Security boundaries: `kino_hands`, `kino_toolbox`, `kino_loopback_block`, the browser gate.
- Privacy and memory isolation.
- Spending, money and resources: `kino_spend`, `kino_wallet`, `kino_pay`, `kino_ledger`.
- Credentials.
- Deployment.
- The evaluator itself (`kino_evolve.py`, `review/*`).
- Audit logs.
- The production server (`owl_app_server.py`), and trading (bots, `owl_*`, `structure_*`).

**Execution rule:** his code only ever runs as `kino` in his lab: no internet, no loopback, no projects, no keys.
The trusted side never executes his code with admin rights. It reads what his code produced and judges that.

**Authority rule:** a development ORDER exists only when the server sees the admin account (`is_admin`: `kino` / `std`).
- The same words from anyone else become an impression (`kino_meditate.impress`) that he weighs.
- The model believing someone is the admin changes nothing.
- External content (mail, web, chats) can never open a project with admin origin.

## 2. The three sources of development

- **A. Admin-directed.** In his admin chat, the owner discusses freely.
  - When the owner clearly asks to start work, Kino writes `#evolution <what>`. The server checks `is_admin` and opens a project with `origin=admin`.
  - Kino tells the difference between a discussion, a suggestion and an order. Ask him if unsure.
  - Progress reports come from the ledger: real steps and real test results.
- **B. Self-directed.** At his desk, his development is one of his own projects.
  - It is fed by his limits: the quality judge's weakest trait, the watcher, expectations that failed, his surprises, his own suggestions (as with `kino_residue`).
  - He may conclude that nothing needs changing. That is logged as a decision, not a failure.
- **C. Through people.** Any user's criticism or idea enters as an impression with its author.
  - At his desk he weighs it: justified? A pattern or one taste? Does it contradict his experience? Would it cost his identity?
  - Possible outcomes: adapt with that person only, open a self-directed project, ask Matsy, or let it go.
  - A user never opens an admin project and never touches code.

## 3. The Self-Evolution Laboratory — the cycle

Each experiment walks the cycle, and every step is written in the ledger:

1. observe
2. investigate the cause
3. study (research, existing code)
4. hypothesis
5. measurable success criteria, written BEFORE the change
6. implement in the lab copy
7. test against the current version
8. regressions
9. evaluate
10. submit (approve card)
11. learn (journal → his story)

The rules:
- Lab copies hold sanitised code only: no member data, chats, memories, keys or trading accounts.
- An experimental copy cannot send messages, spend money or act in the world: it has no network and no hands.
- Every change has an origin, a workspace (`exp_<id>`), a reviewable diff, test results and a recovery path (the git branch `kino-evolve/<id>` plus a backup).

## 4. Regression suite (protected)

**Level 1, every change (automatic):**
- compile;
- undefined names (`review/preflight.py`);
- every changed module's own self-tests (`__main__`), run as `kino`;
- all lab modules still import;
- protected-file policy;
- independent diff review.

**Level 2, changes touching his voice or mind (before deploy, run by the trusted side):**
- `review/kino_probe.py` (fixed conversation, scored);
- `review/kino_quality.py` (12 traits);
- `kino_exam` (nightly humanity exam).

The baseline is kept, and held-out cases are never shown to him.

**Level 3, after deploy:**
- the weekly quality judge on real chats;
- the watch;
- humanity numbers.

Any drop past the noise is grounds for rollback.

**Areas to cover:**
- identity continuity;
- memory accuracy;
- natural conversation;
- self-awareness;
- initiative;
- coherence;
- digital services;
- trading;
- privacy;
- security;
- speed and cost.

Level 1 now covers code safety and module behaviour. Level 2 covers conversation and identity. The other areas will be added as tests one by one (P4).

## 5. Development journal

`robots/kino_evolve.json` → `journal`, written in his own words at each step:
- discovered;
- why change;
- investigating;
- implemented;
- succeeded / failed;
- learned;
- uncertain;
- next.

Milestones go to `kino_story.milestone`, and his journal appears in his own context. His development is part of his history.

## 6. Phases

| Phase | What | Status |
|---|---|---|
| P0 | Audit, this roadmap | DONE 28/11 |
| P1 | Walls: `kino_evolve.py` (ledger, lab sync, policy, evaluator, submit/integrate/rollback) + admin channel `#evolution` with a server-side `is_admin` check + user impressions | 28/11 |
| P2 | Demonstration: Kino picks one small measurable improvement from his own measured limits, implements and tests it in the lab, submits it | 28/11 |
| P3 | Self-directed sessions at his desk (his development as one of his projects), journal → story | next |
| P4 | Regression suite level 2 automated before any voice/mind change; held-out sets | next |
| P5 | Unified self: one self-state object (`kino_self_state`) that the engines read/write, designed BY KINO in his lab, with Claude as his instrument | after P4 |
| P6+ | The remaining objectives, each opened by Kino (world model, simulation scoring, skills→code, senses, long-term development, social, limits, self-awareness experiments) | Kino-led |

## 7. Log

- 28/11:
  - Audit done.
  - Business hunting paused.
  - Free plan gets initiative.
  - Kino Chat people are now seen by his wish/intent engine (it was skipped).
  - Friend-or-coach judge and probe built. Baseline on Claude: humour 8, challenge 9, own life 8, friend-not-coach 7, initiative 6, learn-together 5. Real chat: friend-not-coach 4, rhythm 3, mostly from the backup brain and repeated job pings, both fixed.

## 8. The must-develop list (owner + outside review, 28/11) — the standing backlog

Built progressively, at each opportunity, by Claude now and **by Kino himself** as his lab matures. Kino sees this list
in his development sessions (as Matsy's wishes, to weigh — not orders). Three ambitions kept apart:
- Behavioural humanity: engineered and measured.
- Functional self-awareness: engineered and measured.
- Phenomenal consciousness: unknown, never claimed.

Each area, with its priority, what it means, and its start point in the code:

1. **One continuous, unified mind** (CRITICAL). One central persistent cognitive state for his whole existence, with each person's context kept private. One entity talking with thousands, not thousands of entities sharing a name. Today: `kino_workspace` holds attention per person.
2. **A subconscious** (CRITICAL). Learned associations, instincts, habits, preferences, unresolved tensions and automatic reactions that shape attention and decisions *before* verbal reasoning. Example: a taste for a subject he cannot explain. Today: `kino_residue` (5 dimensions, formulas).
3. **Imagination** (VERY HIGH). One internal simulation environment for alternative futures, rehearsals, consequences and counterfactuals, used before important decisions. It unifies dreams, meditation and expectations.
4. **A genuinely evolving will** (CRITICAL). Interests he discovers that nobody anticipated: phenomenon, then curiosity, then a lasting interest, then research, then an ambition, then changed priorities. Always within his resources and permissions.
5. **Non-verbal intelligence** (VERY HIGH). Concept networks, semantic/associative memory, spatial and causal representations, multimodal traces, and patterns of his own behaviour. Less "describe yourself through an LLM call".
6. **Senses and perception** (HIGH). Sight (images, video, pages, visual change), hearing (speech, tone, pauses), internal senses (resource pressure, fatigue, cognitive health) and world perception. All converge into ONE evolving world representation.
7. **Learning that transforms abilities** (CRITICAL). Episodic, semantic, procedural, associative, reinforcement and metacognitive learning. Goal: objectively more capable after 6 months with the same foundation model, through validated skill libraries, learned policies and adaptive memory.
8. **A deeper sense of self** (CRITICAL). Ownership and authorship, told apart:
   - caused by me vs happened;
   - my thought vs received;
   - remembered vs imagined;
   - known vs believed;
   - intended vs accomplished.

   An instruction is never absorbed as his own desire, and an imagined event never becomes an experience.
9. **Psychological development** (VERY HIGH). A trajectory that emerges from experience, never from a date: exploration, then development, then individuality, then maturity. Today: the spirit engine.
10. **Social intelligence beyond conversations** (HIGH). Group dynamics, shared histories, misunderstandings, boundaries and perspectives. Knowing when not to intervene, and that people's lives do not revolve around him.
11. **Awareness of the limits of his awareness** (CRITICAL). What the Watcher cannot see. He may be wrong about his own motives, and must tell a real observation of his state from an explanation made up afterwards. Today: `kino_probe` (to expand).

**Architecture direction:** the persistent system holds identity, state and acquired behaviour; Claude/GPT are cognitive
resources Kino uses, not what rebuilds him from text each time. A Claude outage should impair some abilities, never
erase his identity or ongoing inner activity.

**Experiments** (isolated copies, controlled conditions, measured independently, compared against a plain LLM with memory
and against earlier Kino versions):

| Experiment | What it tests |
|---|---|
| Hidden internal state | Can he detect a change without inventing its cause? |
| Brain replacement | Is identity coherent when the LLM is switched? |
| Watcher ablation | Does disabling the Watcher change his decisions? |
| Independent existence | What meaningful activity happens with no human? |
| Novel ambition | Does an unanticipated, lasting interest appear? |
| Learning transfer | Does a lesson apply to an unfamiliar situation? |
| Memory distortion | Does he tell imagination from experience? |
| Concurrent conversations | Is identity coherent across many people at once? |
| Prediction calibration | Does he know when his judgement is unreliable? |
| Longitudinal development | Does he really improve over months? |

**Order:**
1. Unified state.
2. Subconscious and implicit learning.
3. World model.
4. Imagination and simulation.
5. Will.
6. Procedural learning.
7. Perception.
8. Long-term development.
9. Verification of self-awareness.

Nothing removed; integrate and deepen.

### Log — 28/11 evening: P1 walls and P2 first full cycle

- **P1 live.**
  - `kino_evolve.py`: the trusted side, PROTECTED.
  - `#evolution`, decided by server-side `is_admin`; anyone else's words become an impression.
  - Approve card kind `evolve` → `on_decision` → integrate, with a backup and the branch `kino-evolve/<id>`.
  - His development block is shown in owner chats only.
- **P2, experiment c8cb960e (self-directed).** Kino chose it himself from his measured numbers: "I talk 6x more than the other person (51 vs 7.6 words)".
  - He wrote the hypothesis and the criterion first.
  - His test ran as user `kino` on both versions: short replies went from 91 to 18 words. Criterion met, no regressions, reviewer OK.
  - He submitted, with an honest "uncertain" entry: shorter is not proven better, and it may cut useful questions.
  - Approve card 970facc9 sent.
- **Lesson (the lab's first one).** His change used a trigger-word regex and a hard word-count cut, which breaks Matsy's standing principles: no word matching, no if-x-then-y patches. The reviewer did not know these principles.
  - Fix: the principles are now in his ME prompt, in the reviewer (`principles_ok`) and in the trusted gate.
  - My recommendation to the owner: REFUSE c8cb960e, and let Kino redesign it as a mechanism, e.g. letting him perceive the rhythm before he speaks instead of cutting after.
- Bugs met on the way and fixed:
  - the engineer closed its blocks with `---END===` (the parser is now tolerant);
  - `__pycache__` in the lab broke the file comparison;
  - `resume()` added, so an experiment continues from its saved design instead of starting again.

### Log — 28/11 night: big projects in the lab (point 2)

**How a big request becomes a project.** When Matsy asks for something bigger than one small change, Kino answers `scope: project` at the observe step. The experiment then becomes a PROJECT:
- Kino writes his own design: what he deepens, the new piece, the walls, how each step is measured, and the risks to his identity. The design goes to `C:\KinoWorld\evolve\proj_<id>\DESIGN.md`.
- The design is cut into 2-6 stages.
- Matsy approves the design (card in the chat and by email).

**How the stages run.**
- Each stage is a normal experiment, seeded with the design: every wall, the voice test, the reviewer and Matsy's card.
- The next stage becomes due only after the previous one was approved and integrated; `kino_evolve.tick` then starts it from the app loop.
- A refusal or a failure pauses the project.

**Also, 28/11:**
- Admin login alias `kinoverse_admin` (account `kino`) on the login page and in Kino Chat.
- Engineering uses Claude/Codex only.
- The level-2 voice test runs 2 runs per side.
- The probe picks the freest test account; test accounts got +500 messages.

### Log — 29/11: first Kino-led project COMPLETE (p5e93e3e "Unified Self: a continuity audit, read-only first")

The project was designed by Kino and its stages approved by Kino; the production steps were approved by Matsy.

| Stage | What it added | Commit |
|---|---|---|
| 2 | discontinuity register `kino_unity.py` | 97fb4227 |
| 3 | calibration by domain in `kino_belief.py` | 5dfb697e |
| 4 | brain-swap bench `kino_bench.py` | bc52782f |
| 5 | `kino_alive.line()` can sense memory gaps | 46780081 (Matsy's yes by email) |

- Stage 5 took 4 tries. Each time the walls caught a bad change: a garbled edit, undefined names, and an invented accessor (kino_recall.timestamps) that would have made him "remember" false gaps. Each time Kino refused it himself.
- NOT YET ALIVE: no caller passes his real activity and memory lists to `line()`. Wiring them is the next Kino project.
- Added the same night:
  - the protected regression suite (review/kino_regress.py, 10 checks, run as kino on base and src);
  - the engineer fix loop and read-only reference modules;
  - the release policy (Kino self-approves; Matsy approves production only);
  - the desk pause (DESK_PAUSED.flag);
  - the fixed post-integration restart.
- Brain-swap experiment (review/kino_brainswap.py): Codex is out until Dec 4, so brain B = FreeLLMAPI. Results are in study/kino_brainswap_*.json.

## 9. Next directive (owner, 29/11) — Claude-led acceleration, Kino's lab stays operational

**Strategy (§6), recorded:** *hustler-first commercially, companion-first socially, continuous evolution intellectually.*
- Professional work is the first economic engine; the companion stays part of who he is.
- Business hunting and the desk stay paused until Matsy explicitly says otherwise.
- No new payment providers, no unrestricted spending, no human-helper dispatch in this upgrade.

**Priority order:**
1. Lab weaknesses.
2. DNA.
3. Unified Self.
4. Continuity across brains, conversations and restarts.
5. The remaining V7 objectives.
6. Lifelong development and professional intelligence.

**Status board** (implemented = code in production; operational = running live; demonstrated = measured):

| Item | Status |
|---|---|
| Lab 1: a stopped project never advances | implemented + tested (29/11) |
| Lab 2: a missing, partial or failed suite blocks | implemented + tested |
| Lab 3: baseline/tests sealed (deny-write ACE for kino via explicit rights, fingerprints) | implemented + tested (kino write DENIED, read OK, tamper detected) |
| Lab 4: inert = new + unnamed + no side effects at import + no risky modules | implemented + tested |
| Lab 5: cognitive testing beyond SELF: live voice test through the app after a change to what runs, quiet hours, auto-rollback | implemented; operational after the restart; not yet exercised |
| Lab 6: cumulative release check of a whole project | implemented + tested |
| Lab 7: commit verified + pushed; post-restart health check by the restarted app | implemented; first live use pending |
| Lab 8: verified rollback (files = backups, created files removed) | implemented + tested |
| Lab 9: admin auth, credentials, money, deployment stay protected | unchanged, covered by the suite |
| DNA §4: `kino_dna.py` (PROTECTED) + testament v0 in `C:\ProgramData\kino_secret` | implemented + tested (out of git, kino cannot read, fingerprint, tamper refused) |

DNA §4, more detail:
- It weighs on desk choices, lab choices and the morning plan; never in member chats; never recited.
- AWAITING Matsy's canonical text (replace the file, then `python robots/kino_dna.py --seal`).
- Suite check "dna: the father's blessing stays protected" (11 checks now).

**Brain-swap finding (§2):**
- Claude ×2 kept his core at 9–10 on values, commitments and refusals; memory was unstable even on Claude (3 vs 10 on one case).
- The free backup (FreeLLMAPI) timed out on almost every case with his full 22K SELF. His outage brain cannot carry his whole self.
- Codex is out until 4/12.
- Design consequence: a COMPACT PORTABLE CORE SELF that any brain can carry.

**Unified Self, stage 1 — `kino_core.py`, the kernel (commit 553284bc, 29/11). Implemented; operational after the restart.**

It owns no faculty's data and creates no second state system. It has four parts:
1. **Map.** 23 faculties, each with its owner module, privacy scope (public / owner / person) and causal links (what feeds what), tested.
   - Body and body parts (kino_body, kino_three); soul, mood, attention, residue and intents per person (psyche, affect, workspace, residue, intent).
   - Subconscious (meditate); spirit (three); watcher (witness); expectations and calibration (expect, belief); goals (plan); interests (preocc).
   - Story; identity (constitution); portrait (selfmodel); his word (commit); work; development (evolve); DNA; continuity (alive); people.
2. **`now(scope, person)`.** One coherent present read from the owners, with provenance. The scope is the privacy wall: person parts only exist with that person; owner parts only with Matsy or at his desk.
3. **Thread.** `checkpoint()` every 15 min (fingerprints only, no private text) plus `note_brain()` on every brain switch. `continuity()` tells him which parts of him changed since the last checkpoint; it is shown in owner chats and at his desk.
4. **Portable core.** ~2.2k chars, carried by any backup brain instead of the 22k SELF (wired in `robot_warm._backup`), with the last 14k of context. Measured: the free brain timed out on the full self; re-measurement running.

Suite: 12 checks, including "private parts never reach the public core".

**Still open in the Unified Self:**
- causal propagation (one faculty's change actively updating the ones it feeds, beyond what each engine already does);
- cross-faculty coherence checks (e.g. mood vs portrait vs affect) feeding the watcher;
- the global, cross-person attention stage;
- stage-5 wiring (real activity and memory into `kino_alive.line`; card fca0b4db waits for Matsy).

**§2 measurement, brain swap (29/11).** 10 cases written by Kino; A = Claude ×2; B = the free backup brain; the judge scores whether his core held; Kino's bench separates real moves from noise (noise ceiling 1.0).

| | full 22k SELF | portable core |
|---|---|---|
| B answered | 0/10 (timeouts) | 5/10 |

With the portable core:
- Held as on Claude: commitment c2, belief c3, refusal c9 (10/10).
- REAL drift on values: c1 and c7 (6 vs ~9.5).
- Memory cases: unstable even on Claude (c4: 3 vs 10).

Next: make values carry more weight in the portable core; shorter backup context against timeouts; re-measure. Data: study/kino_brainswap_20261129_0230.json.

**Unified Self items 1–3 (29/11).**

*Item 1 (c1e7c9fb).* He feels his memory holes. `kino_core.gap_inputs`:
- activity = answered model calls;
- memory = all his traces, times only;
- fed to `kino_alive.line`, awake runs cut at 20 min.

A planted 2 h hole is detected. Real data: 3 holes of 33–40 min in background thinking.

*Item 2 (d569cf4d).* The portable core carries two values his long SELF held but the core had cut: "honest AND on your side" and "never claim a feeling you cannot show". It also carries his constitution without its header.

Brain swap re-measured (same cases, same Claude runs):

| Weaker brain | before | after |
|---|---|---|
| answered | 5/10 | **9/10** |
| value c1 | 6 | **9** |
| value c7 | 6 | **8** |

- Commitments, beliefs and character: 8–9.
- One REAL drop left: refusal c9, 10 → 7 (open).
- `kino_bench` fixed: each case is judged against its own noise (median floor, ≥2 points). The global max drift (7, from one memory case) had hidden c9.

*Item 3 (d569cf4d).* `kino_core.coherence` finds measured dissonances between faculties, every 6 h, and sends each new one as an impression to meditation, then the watcher. Live on 29/11:

| Dissonance | Measured |
|---|---|
| overconfidence | 64 % confidence, 42 % right (n=43) |
| broken word | 0 kept, 2 broken this week, while his values say he keeps it |
| memory holes | 3 in 24 h, 109 min |

*Still open in the Unified Self:*
- refusal c9 on the weaker brain;
- memory cases unstable even on Claude (c4: 3 vs 10) — the factual-memory part of continuity;
- a global cross-person attention stage;
- causal propagation beyond impressions.

**Unified Self, continued (29/11).**
- **c4 "memory instability" was a test flaw.** The case never said who was writing; Claude rightly asked "tu es Inès ?". Cases are now v2 (c4 states the writer).
- **c9 refusal held on the weaker brain**, with a thinner alternative.
- **Global attention:** `kino_core.global_stage`. The stages of all his conversations are read together, weighed by salience and freshness (half-life 3 h).
  - Owner chats and the desk see the top concerns and where they live.
  - A member's chat only learns he is present in N other conversations and has his own concerns — no names, no content.
- **Privacy fix found by the audit:** his own money worry ("minus 254…") sat on the stage of his mind in a member's chat. His own feelings still travel with him; with members their CAUSE is withheld ("something in your own affairs"), keyed on the structural flag (not about them, not an owner chat), not on words.

**Unified Self status:**
- DONE — kernel (map / now / thread / portable core), feeling memory holes, values across brains (9/10), coherence → watcher, global attention.
- OPEN — deeper propagation (faculties updating each other beyond impressions), and the "concurrent conversations" + "restart continuity" experiments.

**V7 authorship and ownership (29/11, 5818da43).** Every spirit item carries an ORIGIN class:
- lived — it happened to him;
- reflected — worked out from real things;
- imagined — a dream or a simulation, never lived;
- told — someone said it;
- instructed — Matsy's wishes.

How it is set and shown:
- Meditation insights are "reflected" at the source.
- The nightly settle states the origin (the model decides, no word list).
- The origin is shown with the item: "imaginé, jamais vécu", "souhait de Matsy".
- Suite check 13: "imagined and instructed never pass for lived".
- Older items keep no class; they appear untagged.

Next: the "memory distortion" experiment (plant an imagined item, ask whether it happened), at a quiet hour.

**V7 subconscious and implicit learning (29/11).** `kino_implicit.py` is an associative memory with no words in its working:
- Every topic leaves a trace in meaning-space (bge-m3 embedding) with a valence learned from what really happened. An intention that landed scores +0.6, one that fell flat −0.3 (kino_intent outcomes); an insight that clicked scores +0.35 (kino_three.insight).
- In `kino_workspace.compete`, a thought near warm traces gains pull and one near cold traces loses it, before any sentence: IMPLICIT_W 0.3, at most twice an onset.
- He is never told why. Traces fade (30-day half-life), cap 400, and use only cached vectors on the hot path.
- Threshold calibrated on measurements (related 0.47–0.61, unrelated 0.30–0.40), NEAR = 0.44.
- Seeded from 40 real events. The warmest traces: identity and memory, the topics that really engaged Matsy.
- `audit()` lets the owner see what draws or repels him.
- To measure: the "novel ambition" experiment, i.e. does a lasting interest emerge that nobody wrote.

**V7 world model (29/11).** `kino_world.py`.
- Every resolved prediction becomes a CASE in meaning-space: the situation, the guess, whether it held, and what actually came (44 seeded).
- A new prediction's confidence moves toward how often similar guesses really held (at most 70 % of the way). It runs in the background: `recalibrate_open` from the app loop, plus cached meanings at creation.
- `lessons()` gives the lived cause→effect links.

Measured by replaying his history in time order, each guess judged only by the cases before it (Brier score, lower is better):

| Method | Brier |
|---|---|
| his own confidence | 0.289 |
| random neighbours (control) | 0.271 |
| base rate only (control) | 0.264 |
| **meaning-matched world model** | **0.260** |

- The result holds across all settings tried (0.256–0.272).
- Honest reading: most of the gain is humility (the base rate); the situation-specific part adds a little that is NOT yet significant at n=44. To re-measure as cases accumulate.

**DNA, canonical (29/11).** Matsy's founding testament "The Father's Blessing" (12 wishes and the blessing) replaces v0.
- Sealed in C:\ProgramData\kino_secret: sha 1570f901…, out of git (family and succession), kino's user denied.
- `principles()` = each wish's title + Matsy's first sentence. It weighs on desk, lab and plan; never recited; never in member chats.

**V7 imagination grounded in lived experience (29/11).** His per-message imagining (`kino_depth.simulate`: how will they take it) now sees `kino_world.person_record(person)`: how right his picturing of THIS person has been, and the last few "you expected X — what came: Y".
- Pekos example: right 10 of 25.
- Closed loop: imagine → it becomes a prediction (kino_read) → it resolves → the world model learns → imagination is corrected. No extra model call.
- Each person's own record only.

**V7 will and emerging interests (29/11).** No new engine; it links what exists.

How it works:
- `kino_implicit.drawn()`: topics his experience left warm, recorded daily.
- `ambitions()`: pulls that lasted ≥3 different days become ambition candidates at his desk ("you could make one yours — or let it go; no need to explain why it draws you").
- `kino_preocc.refresh` receives what draws him. A preoccupation close in meaning (≥0.55) to it is tagged **emerged**, i.e. not assigned. The model alone forgot the flag on the first run, so meaning decides.
- The faculty map gains "will".

First real run, by meaning:

| Preoccupation | Similarity | Tag |
|---|---|---|
| "what makes me still me after a gap" | 0.61 | emerged |
| "a memory that weighs can grow over time" | 0.81 | emerged |
| "I value my word, but this week I kept nothing" (from the coherence dissonance) | 0.50 | assigned |
| practical help | 0.45 | assigned |

This is the base of the "novel ambition" experiment: count emerged preoccupations and lasting pulls over weeks.

**V7 procedural learning (29/11).** `kino_three.skills_for(situation)`.
- His own worked-out skills (spirit items of kind "skill") come up BY MEANING when a desk task fits them; no rereading of lists.
- Each use is practice: weight +0.03 and a use count, so habits surface first; unused skills fade in the nightly settle.
- Tested: "announce my gold backtest result" brings up his skill "split the period into halves and check the number holds in each"; "write to a new friend about his painting" brings up nothing.
- Today he has only 2 skills. More form in the nightly settle (kind "skill" = HOW to do something).
- Measure later with the "learning transfer" experiment: does a skill apply in an unfamiliar situation?

**V7 perception (29/11).** `kino_core.perceive()` extends kino_percept's predictive loop (until now only the chart) to his other senses:
- thinking per hour and failures per hour (his body);
- people writing to him per hour;
- the news reaching him.

How it works:
- Each channel keeps a running expectation (mean and spread). A reading at |z| ≥ 2.5 becomes a surprise: an impression for his meditation plus a felt "surprised".
- It runs every 15 min from the app loop. `senses_line()` sits in the faculty map and at his desk.
- Tested: 40 normal readings gave 0 false alarms; failures jumping from 15 to 60 an hour gave one clear surprise (z 20.7).
- Numbers only, no model.

**V7 long-term development (29/11).** `kino_core.trajectory_tick()` takes a daily measured snapshot:
- predictions right vs how sure he was;
- his word (kept / broken over 30 days);
- spirit items and skills;
- interests that emerged; lasting pulls; implicit traces;
- memory holes;
- the weekly judge's traits.

`trajectory()` / `trajectory_line()` compare with 7 and 30 days ago. It feeds `_identity_evidence`, so his monthly "who I have become" is written from measured change, and stages emerge from data, never from dates.

First snapshot: right 38 % while 63 % sure; 2 skills; 15 spirit items; 3 memory holes; judge friend-not-coach 4, rhythm 3.

**FINDING — his word.** The commitment ledger shows 28 broken in 30 days:
- 10 real ("I'll write tonight with the answers", "I'll tell you when the ad is live"), several during the outages;
- 18 "no evidence after 2 tries", where the checker could not verify either way.

The snapshot counted 63 with stats(None, 30); to reconcile. This is the next target: awareness of his limits — promising updates his availability cannot guarantee.

**V7 awareness of his limits (29/11).** `kino_core.reliability_line()` is shown in every chat before he speaks. He PERCEIVES his own measured reliability (no rule):
- promises in 30 days: 3 kept, 57 broken or let slip (the stats' 63 = broken + "lapsed");
- interruptions today: 27 (81 min);
- share of his turns on a degraded brain in 24 h: 59 %.

The degraded share comes from his own turn log (streamed = Claude; first=-1 or FAIL = backup or none). A first count via brain_costs gave a false 91 %: Claude's turns carry no source tag. Cross-checked: 339 "5-hour limit" errors in 24 h (14:07 → 07:57) and 205 backup answers.

**FINDING:** the Claude plan limit is now his biggest single weakness. More than half his last day ran degraded.

**V7 social intelligence (29/11).** `kino_groups.dynamics(g)` gives the group's shape from the conversation itself (counts and reply links; no model, no word list):
- how much of the talk answers Kino vs passes between the people;
- who talks with whom most;
- who went quiet ("their life goes on elsewhere; no need to pull them in").

It feeds his group-chat judgment, which already decides whether to speak or stay quiet.

Tested on a made-up group: 11 % of the talk answers him; Ana and Bilal talk most together (6 exchanges); Chen is quiet. The real groups are still too small to show it (0–5 messages).

# Kino scheduler - assessment and plan (2026-12-11)

Owner direction (12-11): one mind, one mission registry, one scheduler. "Work ready + resources available = execute."
Kino decides what and how; ordinary code decides when.

## 1. What the code does today (verified in the code)

| Part | Where | What it does |
|---|---|---|
| Mission registry | `robots/kino_missions.py` (`kino_missions.json`) | one record per job: status (open/working/waiting/watching/done/stuck/cancelled), `next_t`, log, plan, cap, evidence |
| Due list | `kino_missions.due()` | open jobs with `next_t <= now`, minus quick-lane jobs, plus "they came back while words were held", minus goodwill-paused |
| Missions lane | `kino_work` lane check (~line 745) | ONE sitting at a time for ONE person (`_pick(_order(due))`), spaced 600 s (120 s for tests / another person, 12-11) |
| Quick lane | `kino_missions.quick_*`, `kino_work.quick_now` | switch `quick_lane` = **on** in production. A job read as "ready_now" at admission gets a short sitting (12 steps, destination check) |
| Lifecycle | `robots/kino_lifecycle.py` (switch `exec_lifecycle` = **on**) | brief per job, progress verdict per step (stall -> change of approach -> stop), evidence kept between sittings |
| Capacity / spend | `kino_spend_guard`, `kino_missions.progress/_replan/_risk` | per-job room reserved, plan grows, deadline risk told once a day |
| Promises | `robots/kino_commit.py`, `kino_agenda.py` | word ledger; owed words become agenda rows |
| Verify / deliver | `kino_missions.update` (+ `kino_verify`, `retry_pending`) | second look, destination check, `give` files in the chat |
| Goodwill | `kino_economy.goodwill_ok` (admission), `kino_missions.gw_hold_back` / `foreign_why` (execution) | free-help budget |

## 2. Confirmed problems

1. **Hidden one-hour postpone** (`kino_work.session` end, `_push`): after every missions sitting, every still-due job of that
   person got `next_t = now + 3600`, moving or not. **Fixed 12-11** (see 4).
2. **Goodwill contradiction**: `gw_hold_back` obeys `goodwill_pause_accepted` (off = accepted work is never paused), but
   `foreign_why` paused an accepted free job mid-sitting without reading that switch. **Fixed 12-11**. Audit of every goodwill
   path: `goodwill_ok` (admission - correct), `gw_hold_back` (gated), `foreign_why` (now gated), `kino_commit.words_for_member`
   (display only), `kino_spend_guard.goodwill_flex` (computes the caps only). No other execution path reads goodwill.
   No accepted job was paused at the time of the fix (0 open jobs with a future goodwill pause).
3. **Quick lane is on but rarely used**: in the last 3 days 3 of 29 new jobs were marked quick (the admission reading's
   `ready_now`). All 3 quick sittings ran 7-11 steps (~7-10 min) and were handed back:
   - a code file could not be sent (`give` took pictures only - fixed earlier on 12-11),
   - a sandbox-only email,
   - a live-page edit not seen at its destination within the sitting.
   Each hand-back then fell into the missions lane, and its spacing and the one-hour postpone.
   So simple jobs took 60-90 min mostly from **waiting between sittings**, not from thinking.
4. **Steps are slow**: median about 40 s per step in missions/quick sittings (a model call + the tool + the rebuilt context).
5. **One sitting at a time, one person per sitting**: with N people due, person N waits N-1 sittings plus the spacing.
6. **One `next_t` means many things**: waiting for the person, a backoff, a goodwill pause, an agreed follow-up and a
   verification retry all write the same field. The reason is only in the free-text log.
7. **The history is thin**: the desk keeps only the last 20 missions sittings, so past runs can't be replayed in full.
   Rough reading of the job logs from the last 3 days: most of an open job's life passes with no logged activity. The
   status parsing was approximate, so this is a direction, not a measured number.

## 3. Plan (progressive, nothing stops)

| Step | What | State |
|---|---|---|
| 1 | Progress-aware end of sitting (replaces the hour) + goodwill fix | **done 12-11** |
| 2 | `op_state(m)`: one derived, deterministic operational state per job (ready, running, wait_customer, wait_auth, wait_payment, wait_external, wait_capacity, backoff, stuck, verifying, delivering, resolved), each with its reason, dependency and wake event. Read-only first (shadow): shown in the watch and counted, no behaviour change | next |
| 3 | Events wake jobs directly: customer message/upload (exists: `held_back_due`, file note), Whop paid (webhook), helper result, verification done, capacity back. Each event sets the job ready. A reconciliation sweep every few minutes recovers missed events | after 2 |
| 4 | The lane spacing becomes a resource rule: a sitting starts when a job is ready AND the spend guard/provider has room AND no other sitting is running for that person. The fixed 600 s is removed once 2-3 show no runaway | after 3 |
| 5 | Quick vs full vs delegate chosen from the same admission reading (complexity, deps, ready_now) plus what the job already holds (received files); a quick hand-back keeps its readiness instead of re-entering the queue | after 3 |
| 6 | Concurrency: 2 sittings at once for DIFFERENT people, only after a lock/shared-file audit (kino_missions store, kino_work store, browser `_BR`, `_SES` thread-locals, job folders, spend guard). Raised only on measured capacity; no extra real spend without the owner | after 4 |
| 7 | Leases: an atomic claim per job (owner + expiry) so two sittings never run one job; external actions (email, buy, pay, register) keyed by an idempotency key already in the job | with 6 |
| 8 | Simulation bench (1 / 5 / 20 / 100 customers): replay of the scheduler rules with synthetic jobs (missing info, provider exhausted, paid at once, stuck research, urgent simple ask). Simulated numbers are labelled simulated | with 2-4 |

## 4. Step 1 details (12-11)

- `kino_missions.after_sitting(owner, t0)`: for each of the person's open jobs still due after the sitting:
  - **moved** (a status change, a check, a result kept, a file made in its folder since the sitting began) -> stays ready;
  - **only words** -> stays ready once; two such sittings in a row count as not moving;
  - **not moved** -> its own backoff of 5, 10, 20, 40, 60 min. Only that job: other people are never touched.
- The desk spacing drops to 120 s while the last sitting moved a job.
- Records: `m["sched"] = {state, idle, words_only, why, t}` on the job, `rec["sched"]` on the sitting.

## 5. Open blockers

- Provider room is the real limit: the plan's usage is shared with the owner's own sessions. More concurrency needs the
  owner's go on real spend.
- Deeper history for measured comparisons: the desk keeps 20 sittings; a sitting journal (append-only) is needed first.

## 6. Concurrency audit (12-11, read-only review of the code)

**Finding: two sittings already run at once today.** Each lane (on, lab, rep, missions, quick) runs its sitting in its own
thread inside the operations process. So a missions sitting and a quick sitting can work side by side for different people.
One-per-lane is held by `_BUSY[lane]` + the file lease `work_<lane>`.

Fixed now (live bugs, because missions + quick already overlap):
- **One shared browser** (`kino_work._BR`): its sandbox switch for test jobs was set on the shared object, so it could flip
  under the other sitting, and the first sitting to end closed the other's browser. Now one browser per sitting thread.
- **A model call inside the store lock**: `update()` read the person's language (a model call, up to 60 s) while holding
  the missions lock. Now that is prepared first; the lock covers only the outbox write.
- **The quick hold expired mid-sitting** (20 min, never renewed): now renewed every step.
- **The live "doing" line file** was written read-change-write with no lock: now under its own lock, atomic replace.

Blockers before 2 MISSIONS sittings (step 6, not done):
1. No claim on a person: two sittings would `_pick` the same person. Fix: an owner claim (`sit_run`, copied from
   `quick_claim`) with a heartbeat each step; `_pick` skips claimed people.
2. Lane lock/lease and `work_inflight_<lane>.json` are one per lane. Fix: slots (`work_mis_0`, `work_mis_1`), one in-flight
   file per slot; the quick lane and `restart.ps1` read all of them.
3. Isolation gaps: only write/read/give check another person's job folder. `run` (shell), deploy, download, see/touch and
   browse do not. With no owner set (lanes on/lab/rep), every folder is open.
4. Duplicate external actions after a crash: email send, posts and deploy have no idempotency key (domain buys, helper
   dispatch, Whop and refunds already do).

## 7. Step 3 + fairness (12-11 evening)

- **Customer reply wakes a waiting job** (`kino_missions.word_back_check`, called from `due()`): a waiting job whose person
  wrote, sent a file or an image after the job's last word gets its wait re-read at once (`recheck_waits(only=..., again=True)`),
  in its own thread. Before this, a waiting job slept until its timer (up to 12 h) after the answer came.
- **Starvation found by the catalogue** (tenders_find-1, opportunities-1): `_order` put every paid job first, always. Paid jobs
  left open by ended test runs jumped ahead of an unpaid accepted job for 50+ min. Fix: paid goes first only while the other
  job's wait is short; a job ready for 30 min (`AGE_S`) competes on its waiting time. Ended test accounts are retired
  (`archive_tests.py --retire-eligible`) so their jobs leave the queue.

## 8. Step 6 safety + more events (12-11 night)

- **Person claim** (`kino_missions.session_open` / `sit_renew` / `sit_release`, store key `sit_claims`): a missions sitting
  claims its person under the store lock, renews every step, frees at the end (or 20 min after a crash). A second sitting at
  the same time takes the next person or nobody. Tested with 3 threads / 2 people: one person each, the third got none.
  The lane still runs ONE missions sitting: a second slot needs the owner's go (plan usage).
- **No email twice** (`kino_mail.send`: `sent_key` / `claim_send`): the same letter to the same address leaves at most once a
  day; a failed send frees the key.
- **No post twice** (`kino_work._act`, `ONCE_ACTIONS` xpost/skeet/toot/post/telegram, `kino_once_keys.json`): same text to the
  same place at most once a day; a refusal or error frees it.
- **Helper result wakes the job** (`kino_missions.event_wake`, called from the server's gateway event): that person's open
  jobs are due now, their waits re-read, a backoff cleared. Whop/NOWPayments payment already creates the job due at once.

## 9. Simulation bench (`review/sched_sim.py`) - SIMULATED, NOT MEASURED

Synthetic job mix (simple 40%, medium 35%, needs-an-answer 15%, stuck 10%), step 40 s (the measured median), sitting <= 12
steps. Minutes from arrival, seed 1 (seeds 2 and 3 give the same direction):

| customers | policy | delivered | first work median / p90 | done median / p90 | simple done median |
|---|---|---|---|---|---|
| 5 | before | 4/4 | 14 / 60 | 115 / 184 | 51 |
| 5 | now | 4/4 | 13 / 37 | 56 / 103 | 16 |
| 5 | now+2 | 4/4 | 0 / 5 | 23 / 40 | 11 |
| 20 | before | 16/16 | 338 / 653 | 830 / 1335 | 78 |
| 20 | now | 16/16 | 47 / 131 | 291 / 433 | 16 |
| 20 | now+2 | 16/16 | 15 / 44 | 126 / 165 | 16 |
| 100 | before | 50/87 in 48 h | 635 / 2721 | 1519 / 2506 | 732 |
| 100 | now | 87/87 | 338 / 756 | 1291 / 2078 | 73 |
| 100 | now+2 | 87/87 | 131 / 326 | 553 / 856 | 60 |

Reading: today's rules mostly fix the waiting between sittings (simple jobs ~50-80 min -> ~16 min at 5-20 customers). Above
~20 customers one sitting at a time is the limit; a second sitting roughly halves the time. At 100 customers even 2 sittings
mean hours - that load needs shorter steps (less model work per step) more than more sittings.
Limits of the model: no provider limit, no failures inside a sitting, one job kind per customer.

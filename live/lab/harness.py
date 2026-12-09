"""The lab's replay harness (2026-09-28): ONE simulate() for every what-if.

Same engine as the live bot (structure_bos_bot.Struct), same deployed rules
(awake window, storm line, movement gate, one trade per level, flip + N
continuations in debt, tab/jar bullets), driven by a config dict so the
researcher, the chercheur session and a human can all ask the same
question the same way:

    python lab/harness.py --rr 0.6                # one what-if vs deployed
    python lab/harness.py --wait 20 --ext 500 --json

Verdict rules (fixed, never tuned):
  A  better money in BOTH halves, worst debt not worse
  B  a smaller hole in both halves without losing money, or more money
     overall with one half agreeing
  C  everything else
  =  the change touched fewer than 3 trades / less than $1
"""
import sys as _sys_lot
import os as _os_lot
_sys_lot.path.insert(0, _os_lot.path.join(_os_lot.path.dirname(_os_lot.path.dirname(_os_lot.path.abspath(__file__))), "robots"))
import robot_lot as _RLOT
import argparse
import numpy as np
import bisect
import json
import math
import os
import sys
from datetime import datetime, timezone

LAB = os.path.dirname(os.path.abspath(__file__))
LIVE = os.path.dirname(LAB)
sys.path.insert(0, LIVE)
_ARGV = sys.argv[1:]
sys.argv = ["harness"]

import MetaTrader5 as mt5              # noqa: E402
# 2026-12-09: owner's MT5 pause - while live/MT5_PAUSED.flag exists no terminal is started from here
_MT5_INIT = mt5.initialize
mt5.initialize = lambda *a, **k: False if os.path.exists(r"C:\Projects\KinoliveLines\live\MT5_PAUSED.flag") else _MT5_INIT(*a, **k)
import structure_bos_bot as B          # noqa: E402
B.say = lambda *a, **k: None

CFG_BASE = {"rr": 0.8, "drag": 0.0, "n_cont": 1, "wait_min": 0, "ext_pts": 0, "skip_wd": [], "skip_hours": [],
            "size_hot": 1.0, "nerv_gate": False, "storm": 1.85, "bullets": 3, "k_streak": 2, "lot": 0.02,
            "lot_rule": None,          # 2026-10-26: a lot formula over the robot's own history (robots/robot_lot.py), None = off
            "debt_nerv_gate": False,   # built 2026-09-29 on the chercheur's request: still in the red AND nervous
            # 2026-10-02 (chercheur): wait_win = minutes with no new entry
            # after a WINNING close only; after a loss the recovery trade
            # goes out as today. 0 = off.
            "wait_win": 0,
            # 2026-10-05 (owner): cap_resume_h4 = after the daily profit cap
            # is hit, resume at the start of the Nth next 4-hour candle
            # (UTC 00/04/08/12/16/20) with the target counted again from
            # zero, instead of waiting for the next UTC day. 0 = off.
            "cap_resume_h4": 0,
            # 2026-10-04 (chercheur): chase_pts = no entry when the last hour
            # already moved more than X points the trade's way (up for a buy,
            # down for a sell); unlike ext_pts a move against it is left alone.
            # 0 = off.
            "chase_pts": 0,
            # 2026-10-04 (chercheur): nerv_floor = no entry when the market's
            # pace at entry is under X (1.0 = usual); the market is almost
            # asleep. 0 = off.
            "nerv_floor": 0.0,
            # 2026-10-05 (chercheur): flip_hot_size = lot multiplier on a
            # change-of-direction trade only, when the market's pace at entry
            # is 1.0 or more. The trade is still taken. 1.0 = off.
            "flip_hot_size": 1.0,
            # 2026-10-06 (chercheur): first_move_size = lot multiplier when
            # the entry is the first big move counted in the last 2 hours
            # (the journal's movement_count = 1, main structure only). The
            # trade is still taken. 1.0 = off.
            "first_move_size": 1.0,
            # 2026-10-13 (chercheur): early_moves_size = lot multiplier when
            # the big moves counted in the last 2 hours (movement_count, main
            # structure only) are between 1 and early_moves_max. Stacks with
            # first_move_size. The trade is still taken. 1.0 = off.
            "early_moves_size": 1.0, "early_moves_max": 3,
            # 2026-10-10 (chercheur): flip_loss_size = lot multiplier on a
            # change-of-direction trade only, when the previous closed trade
            # lost. The trade is still taken. 1.0 = off.
            "flip_loss_size": 1.0,
            # 2026-10-11 (chercheur): hour_size = lot multiplier when the
            # entry's UTC hour is in size_hours; the trade's catch-up trades
            # (bullets) are scaled by the same X. The trade is still taken.
            # Empty list or 1.0 = off.
            "size_hours": [], "hour_size": 1.0,
            # 2026-10-26 (chercheur, day_loss_size): day_loss_size = lot
            # multiplier when the previous closed trade lost AND the entry's
            # UTC hour is 08-23; its catch-up trades (bullets) follow it, like
            # hour_size (stacks with it). The trade is still taken. 1.0 = off.
            "day_loss_size": 1.0,
            # 2026-10-26 (chercheur, hour_brake_rebuild): hour_brake_days =
            # the day is cut in four UTC blocks (01-08, 08-16, 16-21, 21-01);
            # no entry when the replay's own trades entered in the same block
            # over the last X days (closed ones, at least HB_MIN of them) add
            # up to a loss. 0 = off.
            "hour_brake_days": 0,
            # 2026-10-11 (chercheur): pb_dir_gate = the live accounts'
            # pullback-direction filter (structure_bos_bot PB_DIR_GATE), with
            # the bot's own decision function live/pb_gate.py in pb_gate_mode
            # ("trend" = the official rule). The pullback chart is rebuilt
            # at each signal from the last 8000 closed M1 bars like the bot,
            # WITHOUT the feed's sticky chain (the replay cannot know it -
            # same as study/tick_engine_pbgate.py). False = off.
            "pb_dir_gate": False, "pb_gate_mode": "trend",
            # 2026-09-29 (owner): cost_max refuses an entry whose fixed spread
            # eats more than X % of the stop distance; min_range refuses one
            # when the median 60-min candle range is under X points
            "cost_max": 0.0, "min_range": 0.0,
            # 2026-09-29 (owner): "what if we take only the first trade of a
            # new hour, between minute 1 and 29?" minute_win = [lo, hi] keeps
            # entries whose minute of the hour is in that window; one_per_hour
            # allows at most one entry per clock hour.
            "minute_win": [], "one_per_hour": False,
            # 2026-09-29 (owner): "wait for the flip, do not take it, then take
            # the continuations that follow it". only_kind "" = every entry,
            # "flip" = only the change of direction, "cont" = only the trades
            # that follow it. The flip still registers (it sets the direction
            # and refills the recovery allowance), it is simply not traded.
            "only_kind": "",
            # 2026-09-29 (owner): "my stop should stay inside the average loss,
            # and two wins of $5 should be what buys me the right to risk $5".
            # risk_max = a hard cap in dollars on one trade's risk.
            # bank_mult = the risk allowed is (BANK0 + profit so far) divided by
            # this, so the account has to earn the right to risk more.
            "risk_max": 0.0, "bank_mult": 0.0,
            # 2026-09-29 (owner): "use a percentage, the cap depends on the
            # balance". risk_pct is the share of the account one trade may
            # risk, and it is what should ever be deployed; risk_max stays as
            # the absolute version used to find the level in the first place.
            "risk_pct": 0.0,
            # 2026-09-30: cap the MONEY, not the trade. risk_fit is a
            # share of the balance, risk_fit_abs a dollar figure; the
            # lot is reduced to fit and the trade is only skipped when
            # 0.01 lot still risks more than the cap. E009 found the
            # widest stops are the BEST trades, so skipping them has to
            # be the last resort, not the first move.
            "risk_fit": 0.0, "risk_fit_abs": 0.0,
            # 2026-10-15 (owner, E030): CONSTANT risk - every main entry
            # risks risk_const % of the running balance whatever the stop
            # distance: lot = floor(bal*pct/dist / 0.01)*0.01, never below
            # 0.01 (the broker minimum, which then risks MORE than pct on
            # the widest stops - counted in n_rc_over). Replaces the base
            # lot, its policy multipliers and the in-debt half lot; the
            # recovery bullets keep their own sizing. 0 = off.
            "risk_const": 0.0,
            # 2026-09-30 (owner): internal-structure entries. The BOT
            # takes these live and this harness did not model them at
            # all, so every backtest number excluded a trade type that
            # really trades. 0 = off (unchanged behaviour),
            # 1 = the live rule (only when the internal trend agrees
            # with the main one), 2 = also counter-trend, which the
            # bot logs and refuses today.
            "internal": 0,
            # 2026-09-30: an internal entry is meant to be the SMALL
            # structure, yet the one that cost real money carried a
            # 594pt stop against a 214pt main median. int_max_stop
            # refuses an internal entry whose stop is wider than this
            # multiple of the recent median candle range; int_tighter
            # refuses one wider than the MAIN structure's own stop.
            # 0 = off for both.
            "int_max_stop": 0.0, "int_tighter": 0,
            # 2026-09-30: the three rules the parity check found the bot
            # reads and this harness could not express. They were harmless
            # only because every account happened to use the value assumed
            # here; set one differently and the backtest silently stops
            # describing the bot again.
            #   max_trades_day - hard cap on entries per UTC day
            #   movement       - the "has the market moved" brake
            #   debt_mode      - "hwm" (peak) or "half" (0.5x a loss)
            "max_trades_day": 0, "movement": 1, "debt_mode": "hwm",
            # 2026-10-01 (owner): "I enter in calm weather, then tres
            # agite arrives while I am still in the trade - cut at the
            # next positive P&L, or let it run to SL/TP?" Today the bot
            # does NOTHING: nervosity gates entries only, so an open
            # trade runs to its target or its stop whatever the weather.
            #   0 = that, unchanged
            #   1 = once nervosity >= storm, leave at the first close
            #       that is not negative (the owner's suggestion)
            #   2 = leave at the first close after the storm arrives,
            #       whatever the P&L. This is the CONTROL: without it a
            #       win for 1 could just mean "getting out early is
            #       good" rather than "waiting for green is good".
            "storm_exit": 0,
            # 2026-10-01 (owner): "I'm in a buy trade taking long to hit
            # tp and then before it hits tp it's flipped trend and now
            # makes the first BOS on the opposite direction."
            #
            # This can genuinely happen with the original stop intact:
            # the protected level RATCHETS UP on every continuation
            # break, so a close below the LATEST protected low can
            # confirm a bearish CHoCH while the entry's own stop still
            # sits lower and untouched.
            #
            # Today the bot does two things here, both by omission:
            # `if sig is None or pos: continue` drops any signal while a
            # position is open, so it keeps the now-wrong-way trade AND
            # misses the new flip entry.
            #   0 = that, unchanged
            #   1 = close the trade when the opposing flip BOS confirms,
            #       and stand aside
            #   2 = close it AND take the reversal, which is what a
            #       person watching the chart would do
            "flip_exit": 0,
            # 2026-10-01 (owner): "move the SL to the next glowing
            # protected level that will come (if it comes)". The
            # stop follows the structure instead of sitting at the
            # level the trade was born on.
            #   0 = off, the stop never moves (unchanged)
            #   1 = move it to every new protected level, which can
            #       carry it past the entry and lock a gain
            #   2 = only once the level is past the entry, so the
            #       trade is never stopped for less than it risked
            #       but also never protected early
            "trail_prot": 0,
            # 2026-09-29 (owner: "does the backtest include the rattrapage and
            # the daily caps?"). It did not. These three close the gap:
            #   jar      model the real bullet economy - the jar has to pay for
            #            the extra lots, it never buys more recovery than the
            #            debt needs, and it fires only when the market is calm
            #   day_cap  stop taking trades once the day's realised profit
            #            reaches this (waived while still in the red, like live)
            #   kill_net stop for good once the account is this far down
            # All default to OFF so every earlier measurement stays comparable.
            "jar": False, "day_cap": 0.0, "kill_net": 0.0,
            # 2026-10-03 (chercheur): cap_fit = on an account with a daily
            # cap, a trade's target aims only for what is still missing to
            # reach the cap (after the spread), never further than rr.
            # Not applied while in the red, where the cap is waived anyway.
            # 0 = off; does nothing on an account without a daily cap.
            "cap_fit": 0,
            # 2026-10-06 (chercheur): cap_rr = on an account with a daily
            # cap, aim for X times the risk instead of rr. An account without
            # a daily cap keeps rr. 0 = off.
            "cap_rr": 0.0,
            # 2026-10-10 (chercheur): cap_wait = on an account with a daily
            # cap, no new trade for X minutes after any close (like wait_min);
            # an account without a daily cap does not wait. 0 = off.
            "cap_wait": 0,
            # 2026-09-29 (owner: "each account has a different balance, so not
            # the same risk"). The live bot resizes the lot AND the daily cap
            # by balance / scale_ref, rounding the lot down to 0.01. With
            # balance = 0 the old flat lot is used, so nothing already measured
            # moves. Real balances today run 122 to 356, i.e. lots 0.01 to 0.03.
            "balance": 0.0, "scale_ref": 200.0,
            # 2026-10-09 (review 9): 1 = recompute the lot and the day cap ONCE
            # PER UTC DAY from (balance + realised run), the live bot's cadence
            # (structure_bos_bot.day_roll). 0 = once at start (old behaviour).
            "scale_daily": 0,
            # 2026-10-09 (review 9): 0 = no debt system at all (the reference
            # package: structure_bos_bot DEBT_GATE false) - every BOS is
            # taken in debt, not only FLIP + n_cont continuations.
            "debt_gate": 1,
            # 2026-10-25 (fidelity): start the replay with the REAL account's recovery state (debt under the
            # high-water mark, recovery pot) instead of a clean slate - the live bot entered the 10-10 window
            # $41.42 in debt, so its "FLIP + 1 continuation during recovery" rule refused trades the clean engine took.
            "debt0": 0.0, "chest0": 0.0, "streak0": 0, "seed_at": 0, "trade_from": 0,   # seed_at = epoch s: apply debt0/chest0/streak0 there (else at the start)
            "nv_live": False,   # True = the live feed's speed formula (see the storm line)
            "down": [],         # [[t0, t1], ...] minutes the live terminal was down (no new entry), fidelity only
            # 2026-10-09 (review 10): per-entry money limits the LIVE way.
            #   limits_live 0 = legacy generic convention (fixed $23 hard
            #     ceiling on the unadjusted lot BEFORE the fit; fit on the
            #     starting balance) - kept for historical reconciliation;
            #   limits_live 1 = structure_bos_bot.enter() order on the CURRENT
            #     simulated balance (balance + realised run): min_balance
            #     refusal, policy multiplier, risk_fit shrink, then the
            #     hard_cap_pct ceiling against the FINAL lot (0 = none, the
            #     reference recorder has no ceiling).
            #   scale_lot 0 = a balance that is NOT used to scale the lot
            #     (fixed-lot account) but still exists for the limits.
            "limits_live": 0, "hard_cap_pct": 0.10, "min_balance": 0.0, "scale_lot": 1,
            # 2026-10-10 entry screens (ChatGPT briefs, research only):
            #   delay_main_mid 1 = in debt (> $0.50) the MAIN waits for the
            #     recovery midpoint; original stop and target kept; one
            #     virtual setup at a time, no other signal while it waits.
            #   delay_order "adverse" | "favorable" = same-bar ambiguity rule.
            #   entry_mode "bos" (live) | "tl" (protected-dot projected line,
            #     first touch from the trend side) | "tl_h" (same line frozen
            #     horizontal at arming - attribution control).
            "delay_main_mid": 0, "delay_order": "adverse", "entry_mode": "bos"}
# the live bot's own numbers, read from it so the two cannot drift apart
JAR_SKIM = getattr(B, "JAR_SKIM", 0.50)
JAR_STAKE = getattr(B, "JAR_STAKE", 0.50)
JAR_DEBT_MULT = getattr(B, "JAR_DEBT_MULT", 0.5)
JAR_FLOOR_CAP = getattr(B, "JAR_FLOOR_CAP", 10.0)
CHEST_CAP = getattr(B, "CHEST_CAP", 10.0)
BANK0 = 10.0    # the starting allowance for bank_mult, about two average losses
BAL0 = 230.0    # the reference balance, the same one structure_bos_bot uses
CFG_KEYS = list(CFG_BASE.keys())
HB_MIN = 5      # hour_brake_days: fewest trades in the block's window before it can brake


def _hb_block(h):
    """the hour brake's block of a UTC hour: 0 = 01-08, 1 = 08-16, 2 = 16-21, 3 = 21-01"""
    if 1 <= h < 8:
        return 0
    if 8 <= h < 16:
        return 1
    if 16 <= h < 21:
        return 2
    return 3


def _hb_stop(log, t, h, days):
    """True when the trades in `log` [(entry t, block, money)] entered in the
    block of hour `h` during the `days` days before `t` are at least HB_MIN
    and lose in total"""
    b, t0 = _hb_block(h), t - int(days) * 86400
    xs = [m for (ti, bi, m) in log if bi == b and t0 <= ti < t]
    return len(xs) >= HB_MIN and sum(xs) < 0
# 2026-09-29 (owner): bump this whenever a change makes old numbers wrong.
# Anything stored under an older stamp is shown as "to be re-checked" and is
# never compared against a number from this one.
#   2026-09-29a  the original engine: no jar, no day cap, no kill line, a flat
#                0.02 lot for every account, and the midpoint bullet priced at
#                1.3 x distance (which silently assumed rr = 0.8)
#   2026-09-29b  jar, day cap, kill line, per-account lot and cap, bullet at
#                (0.5 + rr) x distance
ENGINE = "2026-09-29b"
# the two shapes every real account has: with a daily cap and without
REFS = ("base", "valere")
# 2026-09-29 (owner): "does the break's own character say whether it will
# run?" Set TRACE to a list to record one dict per trade: the power of the
# breaking candle, the age of the level it broke, how often that level had
# been approached, and the outcome. None by default, so the nightly battery
# pays nothing. Used by review/bos_break_character.py.
TRACE = None
# 2026-10-07 (owner): a function (t, d) -> bool that allows or refuses a trade
# by the direction another chart points. None by default.
DIRGATE = None
# 2026-10-09 (owner): a (t, d) -> bool consulted ONLY while the account is in
# debt (recovery mode), after the recovery entry limit. None = off.
DEBTGATE = None
# 2026-10-09 (owner): size multiplier for MAIN trades while in debt only
# (0 = the main trade is followed at zero size, its bullets stay real).
# None = off. Bullets use BLOT and are never touched by this.
DEBT_MAIN_MULT = None
# 2026-10-08 (owner): the loss-pause rule. True -> after a losing trade the
# next trades are VIRTUAL (taken, scored, but booked nowhere: no money, no
# debt, no reserve, no streak) until one of them wins. Off by default.
LOSSPAUSE = False
# 2026-10-08 (owner): the Compte indicator as a bot rule. A callable
# (all_trades) -> (lot_multiplier, virtual) consulted at every entry.
# all_trades = every closed trade so far, real AND virtual, at FULL size
# (money / the multiplier that trade used) - the system's own curve, so a
# paused or shrunk account can still see its curve recover. None = off.
EQHOOK = None
# 2026-10-09 (review 5): when True the EQHOOK multiplier also scales the
# recovery add budget (bullets) of that trade - the "main + adds" policy.
# False = main-only attribution diagnostic. Only read when EQHOOK is set.
EQ_ADDS = False
# 2026-10-10 (review 13): raw OPPORTUNITY stream for the tick engine - every engine
# signal with its path-INDEPENDENT facts (awake, nervosity, movement, flip, level),
# recorded before any path gate (position, pending, debt allowance, caps, kill).
OPPHOOK = None
# per-BAR facts for the tick engine: the protected-dot touch (re-arms one continuation)
# and the bar's nervosity reading (known at the bar's open: previous 60 vs 1440 ranges)
BARHOOK = None
# the internal-structure engine lives in the chart feed, factored out
# of its live loop exactly so other callers can use it. Imported here
# lazily: a harness run with internal=0 must not pay for it, and must
# not fail if the feed module cannot be imported.
_FEED = None


def _feed():
    global _FEED
    if _FEED is None:
        import importlib.util
        _p = os.path.join(LIVE, 'owl_chart_feed.py')
        _sp = importlib.util.spec_from_file_location('owl_chart_feed', _p)
        _m = importlib.util.module_from_spec(_sp)
        _sp.loader.exec_module(_m)
        _FEED = _m
    return _FEED


# pb_dir_gate: the pullback chart's state, memoised by (window start, last
# closed bar) so run_cfg's full and half runs share the work (~55 ms each)
_PB_MEMO = {}
PB_STICKY = None
# 2026-10-25 (fidelity): recovery bullets filled from TICKS like the live bot - it sees the midpoint touched on the bid,
# then sends a market order a few seconds later (log: 1.2-4.3 s, once 50 s). BULLET_TICKS = (t_ms, bid, ask) numpy arrays;
# None = the old exact-midpoint fill.
BULLET_TICKS = None
BULLET_LAG_S = 3.0
RESTARTS = None
ENTRY_TICKS = False      # True (with BULLET_TICKS) = main entries filled from ticks ENTRY_LAG_S after the close
ENTRY_LAG_S = 4.0          # sorted epoch seconds of live bot starts (fidelity): the structure is re-seeded there         # path of a chain file for this run (None = the old memoised, non-sticky state)


def _pb_state(R, i):
    """(trend, pending CHoCH dir, CHoCH price, last BOS price) of the pullback
    chart built from R[i-7999 .. i], bar i being the last CLOSED bar - the
    arithmetic of structure_bos_bot.pb_state_now(), minus the sticky chain."""
    g0 = max(0, i - 7999)
    key = (int(R[g0]["time"]), int(R[i]["time"]))
    if PB_STICKY is None and key in _PB_MEMO:
        return _PB_MEMO[key]
    F = _feed()
    v = (0, 0, None, None)
    try:
        kept = F.build(R[g0:i + 1]); bk = []
        if len(kept) >= 3:
            dots, marks, trend, *_ = F.engine(kept, brk_out=bk)
            if trend:
                dots = [x for x in dots if x[2] == trend]
            # 2026-10-25 (owner: "is the backtest trustworthy?"): without the sticky chain the replay's pullback trend
            # disagreed with the live bot's on 9 of the 14 real trades it missed (10-10..10-24, 10 of them winners).
            # PB_STICKY = a chain file of its own for the run: the replay keeps and grows it bar by bar like the feed.
            pb = (F.pullback_view(kept, dots, marks, bk, sticky=PB_STICKY, write=True) if PB_STICKY is not None
                  else F.pullback_view(kept, dots, marks, bk, write=False)) or {}
            t_ = int(pb.get("trend") or 0); c_ = int(pb.get("choch") or 0)
            c_ = c_ if (c_ and c_ != t_) else 0
            lvl = None
            if c_:
                cm = [x for x in (pb.get("marks") or []) if len(x) > 2 and x[2] == "choch"]
                lvl = float(cm[-1][1]) if cm else None
            bks = pb.get("breaks") or []
            v = (t_, c_, lvl, float(bks[-1][2]) if bks else None)
    except Exception:
        v = (0, 0, None, None)
    _PB_MEMO[key] = v
    return v


def _pb_ok(c, R, i, d, px):
    """the bot's own pb_gate() decision at bar i for direction d at quote px"""
    from pb_gate import pb_gate
    return pb_gate(str(c["pb_gate_mode"]), d, px, *_pb_state(R, i))[0]


BLOT = 0.01
# 2026-10-02 (owner): on the SAME entries the bot took, this engine ran
# about $1.80 a trade more generous than the real accounts (lab/proof.json
# sources.drag, measured every night). Every replay charges that gap per
# closed trade, scaled by lot, so a verdict means "better after the gap we
# actually see". Default is RAW (drag 0): the gap is only charged on demand
# (--drag auto, or cfg drag=None) and only once it rests on DRAG_MIN_N
# like-for-like trades - on 18 trades the first figure ($1.84) killed the
# replay at its own kill line, and was not even like-for-like. The gap is
# measured on a raw replay (proof_build passes drag=0), or it would chase
# itself to zero.
DRAG_LOT = 0.02
DRAG_MAX = 5.0
DRAG_MIN_N = 30
_DRAG_CACHE = {}


def measured_drag():
    if "v" in _DRAG_CACHE:
        return _DRAG_CACHE["v"]
    import json as _j
    v = 0.0
    try:
        p = _j.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "proof.json"), encoding="utf-8"))
        dr = (p.get("sources") or {}).get("drag") or {}
        v = float(dr.get("per_trade") or 0.0) if int(dr.get("trades") or 0) >= DRAG_MIN_N else 0.0
    except Exception:
        v = 0.0
    _DRAG_CACHE["v"] = min(DRAG_MAX, max(0.0, -v))
    return _DRAG_CACHE["v"]


def drag_cost(c, lot):
    d = c.get("drag")
    d = measured_drag() if d in (None, "auto") else min(DRAG_MAX, max(0.0, float(d or 0.0)))
    return d * (float(lot) / DRAG_LOT)


def bars(n=60000):
    u = next(x for x in json.load(open(os.path.join(LIVE, "owl_nest_users.json"), encoding="utf-8")) if x["id"] == "std")
    if not mt5.initialize(path=u["terminal"]):
        raise SystemExit(f"MT5: {mt5.last_error()}")
    sym = "BTCUSD" if mt5.symbol_info("BTCUSD") else "BTCUSDm"
    R = mt5.copy_rates_from_pos(sym, mt5.TIMEFRAME_M1, 0, n)
    mt5.shutdown()
    return sym, R


def package_cfg(name, over=None):
    """2026-09-29 (owner): test an idea with ONE account's own rules, not a
    generic account. Reads live/owl_packages.json and follows `extends`, so
    the test and the bot cannot drift apart."""
    try:
        P = json.load(open(os.path.join(LIVE, "owl_packages.json"), encoding="utf-8"))
    except Exception:
        return cfg_of(over)
    pk = P.get("packages") or P
    chain, seen, cur = [], set(), name
    while cur and cur in pk and cur not in seen:
        seen.add(cur)
        chain.append(pk[cur])
        cur = pk[cur].get("extends")
    merged = {}
    for layer in reversed(chain):
        merged.update(layer)
    c = dict(CFG_BASE)
    c["jar"] = bool(merged.get("jar", True))
    c["day_cap"] = float(merged.get("day_cap") or 0.0)
    c["kill_net"] = float(merged.get("kill_net") or 0.0)
    c["lot"] = float(merged.get("base_lot") or CFG_BASE["lot"])
    c["bullets"] = float(merged.get("max_extra", CFG_BASE["bullets"]))
    c["lot_rule"] = merged.get("lot_rule")          # 2026-10-26: a lot formula over the robot's own history (robots/robot_lot.py)
    c["scale_ref"] = float(merged.get("scale_ref_balance") or CFG_BASE["scale_ref"])
    if not merged.get("scale_with_balance", True):
        c["balance"] = 0.0          # this package keeps the flat lot
    if merged.get("nervosity") is False:
        c["storm"] = 1.85        # the hard ceiling stays even with no gate
    for k, v in (over or {}).items():
        if k in CFG_BASE:
            c[k] = v
    return c


def cfg_of(over=None):
    c = dict(CFG_BASE)
    for k, v in (over or {}).items():
        if k in CFG_BASE:
            c[k] = v
    return c


def cfg_strict(over):
    """2026-10-09 (review 9): like cfg_of but an unknown key is an ERROR, so a
    package value can never be silently dropped by the manifest runner."""
    bad = [k for k in (over or {}) if k not in CFG_BASE]
    if bad:
        raise KeyError("unsupported harness keys: %s" % bad)
    return cfg_of(over)


def simulate(R, spread, cfg):
    c = cfg_of(cfg)
    rr, LOT = float(c["rr"]), float(c["lot"])
    LOT0 = LOT
    # the account's own size: same arithmetic as structure_bos_bot.day_roll()
    bal = float(c["balance"] or 0.0)
    ratio = (bal / float(c["scale_ref"])) if (bal > 0 and float(c["scale_ref"]) > 0) else 1.0
    if not c.get("scale_lot", 1):
        ratio = 1.0
    if bal > 0 and c.get("scale_lot", 1):
        LOT = max(0.01, math.floor((LOT * ratio) / 0.01) * 0.01)
    day_cap_eff = float(c["day_cap"]) * ratio
    if c["cap_rr"] and day_cap_eff:
        rr = float(c["cap_rr"])     # a capped account's own target
    bal_ref = bal if bal > 0 else BAL0
    LIM_LIVE = bool(c.get("limits_live", 0))
    n_minbal = 0
    n_rc_over = 0
    NB, K = float(c["bullets"]), int(c["k_streak"])
    LADH = _RLOT.History(200.0) if c.get("lot_rule") else None   # robot_lot: a money with a lot formula
    skip_wd, skip_h = set(c["skip_wd"] or []), set(c["skip_hours"] or [])
    size_h = set(int(h) for h in (c["size_hours"] or []))
    eng = B.Struct()
    # internal structure: its own pin per simulate() call, never a
    # module-level one - the docstring on internal_structure is
    # explicit that two anchors sharing a pin corrupt each other, and
    # run_cfg calls this three times (full, h1, h2).
    i_on = int(c["internal"] or 0)
    i_pin = {"t0": None, "start": None}
    i_kept_n = 0
    i_last_t = None
    i_trend = 0
    i_inv = None
    n_int = 0
    eng.quiet = True
    rng = [float(r["high"]) - float(r["low"]) for r in R]
    # Nervosity for EVERY bar, not just the ones an entry lands on, so an
    # open trade can be judged against the weather. Same definition the bot
    # uses - the 31st of the last 60 ranges over the 721st of the last 1440
    # - taken with np.partition so it is the identical element, not a true
    # median, which for an even window is not the same number.
    _nvs = None
    if c["storm_exit"]:
        import numpy as _np
        _ra = _np.asarray(rng, dtype=float)
        _nvs = [0.0] * len(rng)
        for _i in range(1440, len(rng)):
            _m60 = _np.partition(_ra[_i-60:_i], 30)[30]
            _mrf = _np.partition(_ra[_i-1440:_i], 720)[720]
            _nvs[_i] = _m60 / max(_mrf, 1e-9)
    closes = [float(r["close"]) for r in R]
    flips, marks = [], []
    prev = 0
    used_hi = used_lo = None
    pos = None
    pos_geo = None       # delayed main: price-based payoff (original stop/target kept)
    pend = None          # the waiting setup of the delayed-main candidate
    n_pend = n_pend_fill = n_pend_mw = n_pend_ml = n_pend_amb = n_pend_fav_cancel = 0
    pend_amb_kinds = {"mid_sl": 0, "mid_tp": 0, "mid_sl_tp": 0}
    TLMODE = c.get("entry_mode", "bos") if c.get("entry_mode", "bos") != "bos" else None
    tl = {"trend": 0, "anchors": [], "pair": None, "armed_at": None, "L_h": None, "side": False, "used": False, "slope": 0.0}
    tl_stats = {"anchors": 0, "anchor_time_invalid": 0, "pairs": 0, "slope_pos": 0, "slope_neg": 0, "slope_flat": 0, "touches": 0,
                "geom_reject": 0, "entries": 0, "arm_to_touch_s": [], "displacement": [], "stop_vs_spread": [], "gap_fills": 0,
                "pre_confirm_touch": 0}
    tl_events = []       # causal log of the first pairs: anchors (candle t, price, known-at), arming, touch
    tl_sig = None
    tl_times = [int(r["time"]) for r in R] if TLMODE else None
    run = 0.0
    pk = 0.0 if c.get("seed_at") else float(c.get("debt0") or 0.0)        # debt under hwm = pk - run
    streak = 0
    _seeded = False
    pos_t_in, bullet_fill = 0, None
    pos_nosp = False
    _rs_k = 0
    curve = []
    day_key = None
    last_flip_t = None
    last_close_t = None
    last_win_t = None
    cont_left = 0
    n_trades = wins = 0
    blocked = 0
    last_hour = None
    pnls = []
    chest = 0.0 if c.get("seed_at") else float(c.get("chest0") or 0.0)
    debt_led = 0.0   # the 'half' ledger; unused under hwm
    day_profit = 0.0
    day_n = 0
    cap_h4 = None
    n_rearm = 0
    dead = False
    cur_tr = None
    n_storm_exit = 0     # trades closed because the weather turned
    n_flip_exit = 0      # trades closed because the trend flipped against them
    n_trail = 0          # trades whose stop was moved at least once
    n_trail_exit = 0     # ... and that were then closed by that stop
    trail_gain = 0.0     # points the moved stop saved, vs the first one
    pos_trailed = False
    pos_rr = rr          # the open trade's own target, rr unless cap_fit shrank it
    pos_hs = 1.0         # the open trade's hour_size multiplier (its bullets follow it)
    pos_hb_t = 0         # the open trade's entry bar, for the hour brake
    hb_log = []          # hour brake: (entry t, block, money) of every closed trade
    prev_hi_v = prev_lo_v = None
    hi_since = lo_since = 0.0        # wall time the level value last changed
    hi_touch = lo_touch = 0
    # 2026-10-09 (review 6): marked-to-market drawdown bounds from the bar
    # path of the OPEN main position (adverse extreme / bar close), against
    # the realised peak; bullets not marked (they enter at the midpoint in
    # this model). Reported next to the daily-sampled and close-to-close
    # realised drawdowns - three measures, not one.
    mtm_dd_adv = mtm_dd_close = 0.0
    lp_paused = lp_virt = False
    lp_snap = None
    eq_all = []          # EQHOOK: full-size money of every closed trade
    eq_mult = 1.0        # the ACHIEVED main-lot multiplier of the open trade (after the 0.01 floor)
    eq_req = 1.0         # the REQUESTED policy multiplier (review 11: drives the count-based add rule)
    n_virt = 0

    def _lp_close(win):
        # called once per closed trade, right after its booking. A virtual
        # trade's booking is undone from the snapshot taken at its entry
        # (one position at a time, so nothing else moved in between).
        nonlocal run, pk, chest, debt_led, day_profit, streak, wins
        nonlocal lp_paused, lp_virt, lp_snap, n_virt
        if EQHOOK is not None and pnls:
            eq_all.append(pnls[-1] / (eq_mult or 1.0))
        if lp_virt:
            day_profit -= run - lp_snap[0]
            run, pk, chest, debt_led, streak, wins = lp_snap
            if pnls:
                pnls.pop()
            n_virt += 1
        # a callable LOSSPAUSE decides it instead (controls: random pauses)
        if LOSSPAUSE:
            lp_paused = LOSSPAUSE(win) if callable(LOSSPAUSE) else (not win)
        lp_virt = False
    for i, bar in enumerate(R):
        t = int(bar["time"])
        if c.get("seed_at") and not _seeded and t >= int(c["seed_at"]):
            # 2026-10-25 (fidelity): at this minute the replay takes the REAL account's recovery state (debt under the
            # high-water mark, jar, losing streak) - the warm-up only builds structure; it ran other rules live
            _seeded = True
            pk = run + float(c.get("debt0") or 0.0)
            chest = float(c.get("chest0") or 0.0)
            streak = int(c.get("streak0") or 0)
        o, h, l, cl = (float(bar["open"]), float(bar["high"]), float(bar["low"]), float(bar["close"]))
        g = datetime.fromtimestamp(t, tz=timezone.utc)
        dk = g.strftime("%Y-%m-%d")
        if dk != day_key:
            day_key = dk
            day_profit = 0.0
            day_n = 0
            cap_h4 = None
            curve.append(run)
            if c.get("scale_daily") and c.get("scale_lot", 1) and bal > 0 and float(c["scale_ref"]) > 0:
                _ratio = (bal + run) / float(c["scale_ref"])
                LOT = max(0.01, math.floor((LOT0 * _ratio) / 0.01) * 0.01)
                day_cap_eff = float(c["day_cap"]) * _ratio
        if c["cap_resume_h4"] and day_cap_eff:
            if cap_h4 is None:
                if day_profit >= day_cap_eff:
                    cap_h4 = (t - 60) // 14400
            elif t // 14400 >= cap_h4 + int(c["cap_resume_h4"]):
                day_profit = 0.0
                cap_h4 = None
                n_rearm += 1
        if pend is not None and pos is None:
            _pd, _pmid, _psl, _ptp = pend["d"], pend["mid"], pend["sl"], pend["tp"]
            _hm = (l <= _pmid) if _pd == 1 else (h >= _pmid)
            _hs = (l <= _psl) if _pd == 1 else (h >= _psl)
            _ht = (h >= _ptp) if _pd == 1 else (l <= _ptp)
            if _ht and not _hm:
                n_pend_mw += 1; pend = None            # ran to the target without offering the midpoint
            elif _hm:
                _amb = "mid_sl_tp" if (_hs and _ht) else ("mid_sl" if _hs else ("mid_tp" if _ht else None))
                if _amb:
                    n_pend_amb += 1; pend_amb_kinds[_amb] += 1
                _fav = c.get("delay_order", "adverse") == "favorable"
                if _fav and _amb in ("mid_sl", "mid_sl_tp"):
                    n_pend_fav_cancel += 1; n_pend_ml += 1; pend = None   # favorable reading: the stop printed first, no fill
                else:
                    _fill = _pmid if _pd * (o - _pmid) > 0 else o          # gap: the open is the quote
                    _lot = pend["lot"]
                    pos = (_pd, _fill, _psl, _ptp, pend["dist"], _pmid, True, _lot)
                    pos_t_in = t; bullet_fill = None; pos_nosp = False
                    pos_hb_t = t
                    pos_geo = {"e0": pend["e0"], "fill": _fill, "amb": _amb, "skip_eval": (_amb == "mid_tp" and not _fav)}
                    pos_trailed = False; last_hour = t // 3600
                    n_trades += 1; day_n += 1; n_pend_fill += 1
                    cur_tr = pend["trace"]
                    if cur_tr is not None:
                        cur_tr.update({"delayed": True, "e0": round(pend["e0"], 2), "e_fill": round(_fill, 2), "t_fill": t, "amb": _amb,
                                       "lot": round(_lot, 2), "risk": round(_pd * (_fill - _psl) * _lot, 2)})
                    pend = None
        if pos and pos_geo is not None and pos_geo.get("skip_eval"):
            # adverse reading of a same-bar fill + target: the target is NOT
            # credited on the fill bar; the position lives on from the next bar
            pos_geo["skip_eval"] = False
        elif pos:
            d, e, sl, tp, dist, mid, hit_mid, lot = pos
            # The stop follows the structure. This runs BEFORE
            # eng.step() for this bar, so the level it reads already
            # existed when the bar opened - no lookahead.
            if c["trail_prot"] and eng.trend == d:
                _lv = (eng.prot_lo[1] if (d == 1 and eng.prot_lo)
                       else (eng.prot_hi[1] if (d == -1
                                                and eng.prot_hi)
                             else None))
                if _lv is not None and d * (_lv - sl) > 0 \
                        and d * (_lv - o) < 0 \
                        and (int(c["trail_prot"]) == 1
                             or d * (_lv - e) > 0):
                    sl = _lv
                    pos = (d, e, sl, tp, dist, mid, hit_mid, lot)
                    if not pos_trailed:
                        pos_trailed = True
                        n_trail += 1
            if BULLET_TICKS is not None and not hit_mid:
                _tt, _bd, _ak = BULLET_TICKS
                _a = int(np.searchsorted(_tt, max(t, pos_t_in) * 1000)); _b = int(np.searchsorted(_tt, (t + 60) * 1000))
                if _b > _a:
                    _seg = _bd[_a:_b]
                    _w = np.nonzero((_seg <= mid) if d == 1 else (_seg >= mid))[0]
                    if len(_w):
                        _j = int(np.searchsorted(_tt, int(_tt[_a + _w[0]] + BULLET_LAG_S * 1000)))
                        _j = min(_j, len(_tt) - 1)
                        bullet_fill = float(_ak[_j] if d == 1 else _bd[_j])
                        hit_mid = True
                        pos = (d, e, sl, tp, dist, mid, hit_mid, lot)
            elif not hit_mid and ((l <= mid) if d == 1 else (h >= mid)):
                hit_mid = True
                pos = (d, e, sl, tp, dist, mid, hit_mid, lot)
            hit_sl = (l <= sl) if d == 1 else (h >= sl)
            hit_tp = (h >= tp) if d == 1 else (l <= tp)
            _adv = run + d * ((l if d == 1 else h) - e) * lot
            _clo = run + d * (cl - e) * lot
            mtm_dd_adv = max(mtm_dd_adv, pk - _adv)
            mtm_dd_close = max(mtm_dd_close, pk - _clo)
            # The weather turning bad while the trade is open. Only
            # considered when the stop and the target both survived this
            # bar, so a storm exit never pre-empts a real hit. Note there
            # is no `continue` anywhere below: the structure engine must
            # still step on this bar, and skipping it would corrupt every
            # level from here on.
            storm_px = None
            if (_nvs is not None and not hit_sl and not hit_tp
                    and _nvs[i] >= float(c["storm"])):
                if int(c["storm_exit"]) == 2 or d * (cl - e) - spread >= 0:
                    storm_px = cl
            if storm_px is not None:
                # priced at the close the decision was taken on, with the
                # spread charged: the bot polls once a bar has closed and
                # sends a market order within the second.
                pts = d * (storm_px - e) - spread
                win = pts > 0        # the live bot calls a win by profit
                n_storm_exit += 1
                before = run
                run += pts * lot
                if c["debt_mode"] == "half":
                    _pl = pts * lot
                    if _pl < 0:
                        debt_led = round(debt_led + 0.5 * (-_pl), 2)
                    elif _pl > 0:
                        _pay = min(debt_led, _pl)
                        debt_led = round(debt_led - _pay, 2)
                        chest = round(min(CHEST_CAP,
                                          chest + _pl - _pay), 2)
                run -= drag_cost(c, lot)
                day_profit += run - before
                pnls.append(round(run - before, 2))
                if c["hour_brake_days"]:
                    hb_log.append((pos_hb_t, _hb_block(datetime.fromtimestamp(pos_hb_t, tz=timezone.utc).hour), run - before))
                if TRACE is not None and cur_tr is not None:
                    cur_tr["win"] = bool(win)
                    cur_tr["pnl"] = round(run - before, 2)
                    cur_tr["tc"] = t      # 2026-10-08: close time (causal joins)
                    cur_tr["storm_exit"] = True
                    cur_tr = None
                streak = 0 if win else streak + 1
                if LADH is not None:                # 2026-10-26: the robot's lot formula reads its own history
                    LADH.add(run - before)
                wins += 1 if win else 0
                pk = max(pk, run)
                if LOSSPAUSE or EQHOOK is not None:
                    _lp_close(win)
                pos = None
                pos_trailed = False
                last_close_t = t
                if win:
                    last_win_t = t
            elif hit_sl or hit_tp:
                win = bool(hit_tp and not hit_sl)
                # priced at the stop as it stands, not at the one the
                # trade was born with. With the trail off the original
                # expression is used verbatim: the two are the same
                # number in algebra but not always in the last bit of
                # a float, and `run` carries that bit into every later
                # trade's rounded money.
                if pos_geo is not None:
                    pts = (d * (tp - e) - spread) if win else (d * (sl - e) - spread)
                else:
                    _spx = 0.0 if pos_nosp else spread
                    pts = ((pos_rr * dist - _spx) if win
                           else ((d * (sl - e) - _spx) if c["trail_prot"]
                                 else -(dist + _spx)))
                debt = (debt_led if c["debt_mode"] == "half"
                        else max(0.0, pk - run))
                before = run
                run += pts * lot
                nb = 0
                if debt > 0.5 and streak < K and hit_mid and NB > 0:
                    if c["jar"]:
                        # the live bot's own arithmetic: stake part of the jar,
                        # never buy more recovery than the debt needs, and take
                        # nothing when the market is not calm. `nv` is the
                        # reading at entry, the closest we have to the midpoint.
                        # 2026-10-15 fidelity diagnostic: the add sits at the MIDPOINT, so it risks HALF the
                        # stop distance - the live bot's risk001 = 0.5 x dist x 0.01. Full dist bought ~half the bullets.
                        r001 = 0.5 * dist * BLOT
                        gain001 = pos_rr * r001
                        by_budget = int((chest * JAR_STAKE) // r001) if r001 > 0 else 0
                        by_debt = int(math.ceil(debt / gain001)) if gain001 > 0 else 0
                        nb = 0 if nv > 1.0 else max(0, min(int(NB), by_budget, by_debt))
                    else:
                        nb = int(NB)
                if nb and EQHOOK is not None and EQ_ADDS and eq_req < 1.0:
                    # review 11: the REQUESTED multiplier drives the count rule
                    # (int(3 x 0.5) = 1) even when the main sits at the 0.01
                    # floor; the achieved main ratio is for reporting only
                    nb = min(nb, int(int(NB) * eq_req))
                if TRACE is not None and cur_tr is not None:
                    cur_tr["add_n"] = nb; cur_tr["add_risk"] = round(nb * 0.5 * dist * BLOT * pos_hs, 2)
                    # 2026-10-25 (fidelity, trace only): the state the bullet decision read, to diff against the live
                    # "COMBAT: n balles ... dette $D, bocal $C" line
                    cur_tr["add_state"] = {"debt": round(debt, 2), "chest": round(chest, 2), "nv": round(nv, 2), "streak": streak,
                                           "hit_mid": bool(hit_mid)}
                bpts = 0.0
                if nb:
                    # the bullet enters at the midpoint, so it walks (0.5 + rr)
                    # of the distance to the target. This was hardcoded to 1.3,
                    # which silently assumed rr = 0.8 and mispriced every other
                    # target we tested.
                    bpts = (((0.5 + pos_rr) * dist - spread) if win
                            else ((d * (sl - mid) - spread)
                                  if c["trail_prot"]
                                  else -(dist / 2.0 + spread)))
                    if BULLET_TICKS is not None and bullet_fill is not None:
                        bpts = d * ((tp if win else sl) - bullet_fill)     # fill at the ask (buy) / bid (sell), exit at the level
                    run += bpts * BLOT * nb * pos_hs
                    # 2026-10-09: bullets pay the same execution drag per lot as
                    # the main trade (0 by default, so nothing changes unless set)
                    run -= drag_cost(c, BLOT * nb * pos_hs)
                if TRACE is not None and cur_tr is not None:
                    # main and add money apart (entry screens report them separately)
                    cur_tr["pnl_main"] = round(pts * lot - drag_cost(c, lot), 2)
                    cur_tr["pnl_add"] = round((bpts * BLOT * nb * pos_hs - drag_cost(c, BLOT * nb * pos_hs)) if nb else 0.0, 2)
                if c["jar"]:
                    if nb and bpts < 0:
                        chest = max(0.0, chest + bpts * BLOT * nb * pos_hs)
                    if win:
                        chest += JAR_SKIM * (pts * lot)
                    if run > pk:
                        chest = min(CHEST_CAP, chest + (run - pk))
                    chest = min(chest, max(JAR_FLOOR_CAP, JAR_DEBT_MULT * max(0.0, pk - run)))
                if c["debt_mode"] == "half":
                    _pl = run - before
                    if _pl < 0:
                        debt_led = round(debt_led + 0.5 * (-_pl), 2)
                    elif _pl > 0:
                        _pay = min(debt_led, _pl)
                        debt_led = round(debt_led - _pay, 2)
                        chest = round(min(CHEST_CAP,
                                          chest + _pl - _pay), 2)
                run -= drag_cost(c, lot)
                day_profit += run - before
                pnls.append(round(run - before, 2))      # 2026-09-29: per-trade money, for the "normal range" band
                if c["hour_brake_days"]:
                    hb_log.append((pos_hb_t, _hb_block(datetime.fromtimestamp(pos_hb_t, tz=timezone.utc).hour), run - before))
                if TRACE is not None and cur_tr is not None:
                    cur_tr["win"] = bool(win)
                    cur_tr["pnl"] = round(run - before, 2)
                    cur_tr["tc"] = t      # 2026-10-08: close time (causal joins)
                    cur_tr = None
                streak = 0 if win else streak + 1
                if LADH is not None:                # 2026-10-26: the robot's lot formula reads its own history
                    LADH.add(run - before)
                wins += 1 if win else 0
                pk = max(pk, run)
                if LOSSPAUSE or EQHOOK is not None:
                    _lp_close(win)
                if pos_trailed and not win:
                    n_trail_exit += 1
                    # what the move was worth on this trade: the old
                    # stop would have paid -(dist), this one paid
                    # d*(sl-e). Positive means the trail helped.
                    trail_gain += (d * (sl - e)) + dist
                pos = None
                pos_trailed = False
                last_close_t = t
                if win:
                    last_win_t = t
        touched = False
        if eng.trend == 1 and eng.prot_lo is not None:
            touched = l <= eng.prot_lo[1] <= cl
        elif eng.trend == -1 and eng.prot_hi is not None:
            touched = cl <= eng.prot_hi[1] <= h
        if BARHOOK is not None:
            BARHOOK({"t": t, "touched": bool(touched),
                     "nv": ((sorted(rng[i-60:i])[30] / max(sorted(rng[i-1440:i])[720], 1e-9)) if i >= 1440 else 1.0)})
        if TRACE is not None:
            # The level as it stands BEFORE this bar is judged: step() moves it
            # on the very bar that breaks it, so reading it after would always
            # give an age of zero. The engine's own hi_i/lo_i are NOT usable
            # here: it counts Renko bricks, not minutes, so subtracting them
            # from a minute index mixes two clocks. Age is taken from the wall
            # time at which the level value last changed.
            p_hi_v, p_lo_v = eng.hi_v, eng.lo_v
            if i >= 60:
                _med = sorted(rng[i-60:i])[30]
                if p_hi_v != prev_hi_v:
                    prev_hi_v, hi_touch, hi_since = p_hi_v, 0, t
                elif p_hi_v is not None and p_hi_v - 0.10 * _med <= h < p_hi_v:
                    hi_touch += 1
                if p_lo_v != prev_lo_v:
                    prev_lo_v, lo_touch, lo_since = p_lo_v, 0, t
                elif p_lo_v is not None and p_lo_v < l <= p_lo_v + 0.10 * _med:
                    lo_touch += 1
        if RESTARTS and _rs_k < len(RESTARTS) and t >= RESTARTS[_rs_k]:
            # 2026-10-25 (fidelity): the live bot RE-SEEDS its structure from the last SEED_BARS closed bars at every
            # start (18 restarts on 10-10..10-24); a replay that runs straight through keeps a different trend after them
            while _rs_k < len(RESTARTS) and t >= RESTARTS[_rs_k]:
                _rs_k += 1
            eng = B.Struct()
            eng.quiet = True
            _fl, _pt = [], 0
            for _r in R[max(0, i - int(getattr(B, "SEED_BARS", 3000))):i]:
                _p0 = eng.trend
                eng.step(int(_r["time"]), float(_r["open"]), float(_r["high"]), float(_r["low"]), float(_r["close"]))
                if eng.trend != _p0 and eng.trend != 0 and _p0 != 0:
                    _fl.append(int(_r["time"]))
            flips = _fl[-20:]
            prev = eng.trend
        sig = eng.step(t, o, h, l, cl)
        if eng.trend != prev and eng.trend != 0:
            flips.append(t)
            prev = eng.trend
        if sig is not None:
            marks.append(t)
        # ---- protected-dot projected line (entry screen, research only) ----
        if TLMODE:
            if flips and flips[-1] == t:
                # the touch is a CONTINUATION opportunity: the debt allowance
                # re-arms on the trend flip itself, not on a flip ENTRY
                last_flip_t = t
                cont_left = int(c["n_cont"])
            _dot = eng.prot_lo if eng.trend == 1 else (eng.prot_hi if eng.trend == -1 else None)
            if eng.trend != tl["trend"] or eng.choch not in (0, eng.trend):
                # segment broken (flip or opposing CHoCH): no anchors carried over
                tl["trend"] = eng.trend; tl["anchors"] = []; tl["pair"] = None
            if _dot is not None and eng.trend != 0 and (not tl["anchors"] or int(_dot[0]) != tl["anchors"][-1][0]):
                if tl["anchors"] and int(_dot[0]) <= tl["anchors"][-1][0]:
                    tl_stats["anchor_time_invalid"] += 1
                else:
                    # (candle time, price, known-at = this bar's time; eligible from the next bar)
                    tl["anchors"] = (tl["anchors"] + [(int(_dot[0]), float(_dot[1]), t)])[-2:]
                    tl_stats["anchors"] += 1
                    if len(tl["anchors"]) == 2:
                        (_t1, _p1, _), (_t2, _p2, _) = tl["anchors"]
                        tl["pair"] = (_t1, _t2); tl["armed_at"] = t; tl["side"] = False; tl["used"] = False
                        tl["slope"] = (_p2 - _p1) / float(_t2 - _t1)
                        tl["L_h"] = _p2 + tl["slope"] * (t - _t2)
                        tl_stats["pairs"] += 1
                        tl_stats["slope_pos" if _p2 > _p1 else ("slope_neg" if _p2 < _p1 else "slope_flat")] += 1
                        # a touch of the (future) line between the 2nd anchor's candle and its
                        # confirmation: visible on a finished chart, impossible to trade
                        _pre = False
                        for _j in range(bisect.bisect_left(tl_times, _t2) + 1, i):   # AFTER the anchor candle (which lies on its own line)
                            _Lj = _p2 + tl["slope"] * (tl_times[_j] - _t2)
                            _xj = float(R[_j]["low"]) if eng.trend == 1 else float(R[_j]["high"])
                            if eng.trend * (_xj - _Lj) <= 0:
                                _pre = True; break
                        if _pre:
                            tl_stats["pre_confirm_touch"] += 1
                        if len(tl_events) < 12:
                            tl_events.append({"pair": [_t1, _t2], "anchors": [list(a) for a in tl["anchors"]], "armed_at": t, "trend": eng.trend,
                                              "slope_per_s": round(tl["slope"], 6), "L_at_arming": round(tl["L_h"], 2), "pre_confirm_touch": _pre})
            tl_sig = None
            if tl["pair"] is not None and t > tl["armed_at"] and not tl["used"]:
                (_t1, _p1, _), (_t2, _p2, _) = tl["anchors"]; _d = eng.trend
                _L = tl["L_h"] if TLMODE == "tl_h" else _p2 + tl["slope"] * (t - _t2)
                if not tl["side"]:
                    if _d * (cl - _L) > 0:
                        tl["side"] = True        # price is on the trend side: armed for a touch from the NEXT bar
                else:
                    _x = l if _d == 1 else h
                    if _d * (_x - _L) <= 0:
                        tl["used"] = True; tl_stats["touches"] += 1
                        _e = _L if _d * (o - _L) > 0 else o     # gap through the line: the open is the quote
                        for _ev in tl_events:
                            if _ev["pair"] == list(tl["pair"]) and "touch" not in _ev:
                                _ev["touch"] = {"t": t, "L": round(_L, 2), "entry": round(_e, 2), "stop": round(_p2, 2), "bar_o": o, "bar_x": l if _d == 1 else h}
                        if _e != _L:
                            tl_stats["gap_fills"] += 1
                        _sl = _p2                                # the most recent protected dot
                        tl_stats["arm_to_touch_s"].append(int(t - tl["armed_at"]))
                        tl_stats["displacement"].append(round(_L - tl["L_h"], 1))
                        if _d * (_e - _sl) <= B.S_MIN_DIST:
                            tl_stats["geom_reject"] += 1
                        else:
                            tl_sig = (_d, _sl, _e)
                            tl_stats["stop_vs_spread"].append(round(_d * (_e - _sl) / max(spread, 1e-9), 2))
        # ---- internal structure ----------------------------------
        # Recomputed only when a candle actually survived the silence
        # filter, which is the only moment it can change. The main
        # engine's levels are read off the incremental Struct exactly
        # the way the feed's batch engine derives them (see its return
        # block: nxt = hi_v/lo_v, inv = prot_lo/prot_hi).
        i_fire = False
        if i_on and len(eng.kept) != i_kept_n:
            i_kept_n = len(eng.kept)
            _up = eng.trend == 1
            _nx = eng.hi_v if _up else (eng.lo_v if eng.trend == -1 else None)
            _pv = eng.prot_lo if _up else eng.prot_hi
            _iv = _pv[1] if (eng.trend and _pv) else None
            _ivt = _pv[0] if (eng.trend and _pv) else None
            _ai = eng.hi_i if _up else eng.lo_i
            _nxt_t = (eng.kept[_ai][0]
                      if (_nx is not None and 0 <= _ai < len(eng.kept))
                      else None)
            _fd = eng.choch if (eng.choch and eng.choch != eng.trend) else 0
            _flp = eng.hi_v if _fd == 1 else (eng.lo_v if _fd == -1 else None)
            # internal_structure only ever reads marks[-1][0]
            _mk = [[marks[-1]]] if marks else []
            try:
                _r = _feed().internal_structure(
                    eng.kept, _nx, _iv, _ivt, _flp, _mk, _nxt_t, t,
                    pin=i_pin, brk_t=(marks[-1] if marks else None))
                i_trend = int(_r["i_trend"] or 0)
                _new_inv, _new_t = _r["i_inv"], _r["i_inv_t"]
            except Exception:
                i_trend, _new_inv, _new_t = 0, None, None
            # the live trigger: the internal protected level MOVED
            if _new_inv and _new_t and _new_t != i_last_t:
                i_last_t = _new_t
                i_inv = float(_new_inv)
                if i_trend and (i_on == 2 or i_trend == eng.trend):
                    i_fire = True
        if i_fire and sig is None and not pos and not dead:
            # the wide-stop guards. cl is this bar's close, so the
            # internal stop distance is what the trade would really risk.
            _idist = abs(cl - i_inv)
            _med60 = sorted(rng[i-60:i])[30] if i >= 60 else 0.0
            if c["int_max_stop"] and _med60 > 0 and \
                    _idist > float(c["int_max_stop"]) * _med60:
                i_fire = False
                blocked += 1
            elif c["int_tighter"]:
                _mdist = None
                if eng.trend == 1 and eng.prot_lo:
                    _mdist = abs(cl - eng.prot_lo[1])
                elif eng.trend == -1 and eng.prot_hi:
                    _mdist = abs(cl - eng.prot_hi[1])
                if _mdist and _idist > _mdist:
                    i_fire = False
                    blocked += 1
        if i_fire and sig is None and not pos and not dead:
            sig = (i_trend, i_inv)
        if touched and last_flip_t is not None and cont_left < c["n_cont"]:
            cont_left = min(int(c["n_cont"]), cont_left + 1)
        # ---- the trend flips against an open trade ----------------------
        # Runs AFTER eng.step for this bar, so the engine has already seen
        # the candle and no `continue` below can starve it.
        if pos is not None and sig is not None and c["flip_exit"]:
            _d0, _e0, _sl0, _tp0, _dist0, _mid0, _hm0, _lot0 = pos
            if sig[0] == -_d0 and flips and flips[-1] == t:
                # The accounting is deliberately its own block rather than
                # shared with the storm branch above: that branch's numbers
                # are already published (E028) and refactoring it would put
                # them at risk. If either is ever changed, change both.
                _pts = _d0 * (cl - _e0) - spread
                _win = _pts > 0        # the live bot calls a win by profit
                n_flip_exit += 1
                _before = run
                run += _pts * _lot0
                if c["debt_mode"] == "half":
                    _pl = _pts * _lot0
                    if _pl < 0:
                        debt_led = round(debt_led + 0.5 * (-_pl), 2)
                    elif _pl > 0:
                        _pay = min(debt_led, _pl)
                        debt_led = round(debt_led - _pay, 2)
                        chest = round(min(CHEST_CAP,
                                          chest + _pl - _pay), 2)
                run -= drag_cost(c, _lot0)
                day_profit += run - _before
                pnls.append(round(run - _before, 2))
                if c["hour_brake_days"]:
                    hb_log.append((pos_hb_t, _hb_block(datetime.fromtimestamp(pos_hb_t, tz=timezone.utc).hour), run - _before))
                if TRACE is not None and cur_tr is not None:
                    cur_tr["win"] = bool(_win)
                    cur_tr["pnl"] = round(run - _before, 2)
                    cur_tr["tc"] = t      # 2026-10-08: close time (causal joins)
                    cur_tr["flip_exit"] = True
                    cur_tr = None
                streak = 0 if _win else streak + 1
                if LADH is not None:                # 2026-10-26: the robot's lot formula reads its own history
                    LADH.add(run - _before)
                wins += 1 if _win else 0
                pk = max(pk, run)
                if LOSSPAUSE or EQHOOK is not None:
                    _lp_close(_win)
                pos = None
                pos_trailed = False
                last_close_t = t
                if _win:
                    last_win_t = t
                if int(c["flip_exit"]) == 1:
                    continue       # stand aside, do not take the reversal
                # flip_exit 2 falls through: the reversal is now considered
                # like any other entry, every later gate still applying
        if TLMODE:
            sig = tl_sig            # the projected line REPLACES the BOS trigger
        if OPPHOOK is not None and sig is not None and not dead:
            _nv = 1.0; _mv2 = None
            if i >= 1440:
                _nv = (sorted(rng[i-60:i])[30] / max(sorted(rng[i-1440:i])[720], 1e-9))
                _mv2 = (bisect.bisect_left(marks, t) - bisect.bisect_left(marks, t - 7200))
            OPPHOOK({"t": t, "i": i, "d": sig[0], "slp": float(sig[1]), "cl": cl, "flip": bool(flips) and flips[-1] == t,
                     "awake": any(f > t - B.AWAKE_WIN for f in flips), "nv": _nv, "mv2": _mv2, "i_fire": bool(i_fire),
                     "lvl": (eng.hi_v if sig[0] == 1 else eng.lo_v), "weekday": g.weekday(), "hour": g.hour, "minute": g.minute})
        if sig is None or pos or pend is not None:
            continue
        if c.get("down") and any(a <= t < b for a, b in c["down"]):
            continue                 # fidelity: the live terminal was frozen / reconnecting - no entry was possible
        if dead:
            continue
        if c["kill_net"] and run <= float(c["kill_net"]):
            dead = True          # the live bot closes, stops and says KILL
            continue
        if not i_fire and not any(f > t - B.AWAKE_WIN for f in flips):
            continue
        d, slp = sig[0], sig[1]
        e_px = float(sig[2]) if len(sig) > 2 else cl     # the executable entry quote (tl: the line / the open)
        flip = bool(flips) and flips[-1] == t
        if i_fire:
            n_int += 1
        if not flip and not i_fire and not TLMODE:
            lvl = eng.hi_v if d == 1 else eng.lo_v
            if (d == 1 and used_hi == lvl) or (d == -1 and used_lo == lvl):
                continue
            if d == 1:
                used_hi = lvl
            else:
                used_lo = lvl
        nv = 1.0
        if i >= 1440:
            nv = (sorted(rng[i-60:i])[30] / max(sorted(rng[i-1440:i])[720], 1e-9))
            if c.get("nv_live"):
                # 2026-10-25 (fidelity): the live bot reads the feed's vol_now / vol_ref, built from the last 60 / 1440
                # bars INCLUDING the signal bar, each rounded to 0.1, ref floored at 1 (owl_chart_feed.py ~1074). The
                # replay's window stopped one bar earlier: 1.74 / 1.82 where live refused a storm at 1.98 / 1.95.
                _a = sorted(rng[i-59:i+1]); _b = sorted(rng[i-1439:i+1])
                nv = round(_a[len(_a) // 2], 1) / max(round(_b[len(_b) // 2], 1), 1.0)
            mv2 = (bisect.bisect_left(marks, t) - bisect.bisect_left(marks, t - 7200))
            if nv >= float(c["storm"]) or (c["movement"] and mv2 < 1):
                continue
            if c["nerv_gate"] and nv > 1.0:
                blocked += 1
                continue
            if c["nerv_floor"] and nv < float(c["nerv_floor"]):
                blocked += 1
                continue
            _dbt = (debt_led if c["debt_mode"] == "half"
                    else max(0.0, pk - run))
            if c["debt_nerv_gate"] and nv > 1.0 and _dbt > 0.5:
                blocked += 1
                continue
        # ---- the what-if brakes ----
        if c["wait_min"] and last_close_t is not None and t - last_close_t < c["wait_min"] * 60:
            blocked += 1
            continue
        if c["cap_wait"] and day_cap_eff and last_close_t is not None and t - last_close_t < c["cap_wait"] * 60:
            blocked += 1
            continue
        if c["wait_win"] and last_win_t is not None and t - last_win_t < c["wait_win"] * 60:
            blocked += 1
            continue
        if c["ext_pts"] and i >= 61 and abs(closes[i-1] - closes[i-61]) > c["ext_pts"]:
            blocked += 1
            continue
        if c["chase_pts"] and i >= 61 and d * (closes[i-1] - closes[i-61]) > float(c["chase_pts"]):
            blocked += 1
            continue
        if c.get("trade_from") and t < int(c["trade_from"]):     # 2026-10-30 (owl v2 quick test): warm-up bars build structure, no entries
            continue
        if skip_wd and g.weekday() in skip_wd:
            blocked += 1
            continue
        if skip_h and g.hour in skip_h:
            blocked += 1
            continue
        if c["hour_brake_days"] and _hb_stop(hb_log, t, g.hour, c["hour_brake_days"]):
            blocked += 1
            continue
        if DIRGATE is not None and not DIRGATE(t, d):
            blocked += 1
            continue
        debt_now = (debt_led if c["debt_mode"] == "half"
                    else max(0.0, pk - run))
        if flip:
            last_flip_t = t
            cont_left = int(c["n_cont"])
        elif debt_now > 0.5 and c.get("debt_gate", 1):
            if cont_left > 0 and last_flip_t is not None:
                cont_left -= 1
            else:
                continue
        # the live enter() order: after the recovery allowance is consumed;
        # the quote is the ask for a buy, the bid for a sell
        if c["pb_dir_gate"] and not _pb_ok(c, R, i, d, e_px + (spread if d == 1 else 0.0)):
            blocked += 1
            continue
        if DEBTGATE is not None and debt_now > 0.5 and not DEBTGATE(t, d):
            blocked += 1
            continue
        # the daily profit stop, waived while still in the red like the live bot
        if c["max_trades_day"] and day_n >= int(c["max_trades_day"]):
            blocked += 1
            continue
        if day_cap_eff and day_profit >= day_cap_eff and debt_now <= 0.5:
            blocked += 1
            continue
        if c["only_kind"] == "flip" and not flip:
            blocked += 1
            continue
        if c["only_kind"] == "cont" and flip:
            blocked += 1
            continue
        if c["minute_win"] and not (int(c["minute_win"][0]) <= g.minute <= int(c["minute_win"][1])):
            blocked += 1
            continue
        if c["one_per_hour"] and last_hour == t // 3600:
            blocked += 1
            continue
        dist = abs(e_px - slp)
        pos_nosp = False
        if ENTRY_TICKS and BULLET_TICKS is not None:
            # 2026-10-25 (fidelity): the live bot sends its entry a few seconds after the close (median 4 s, p90 19 s:
            # the pullback check takes time) at the ASK (buy) / BID (sell), and sets its target from THAT fill
            # (Valere 10-19 08:39: +28 pts later, target 52 pts higher, not reached -> -7.51 live vs +3.36 replayed)
            _tt, _bd, _ak = BULLET_TICKS
            _j = int(np.searchsorted(_tt, int((t + 60 + ENTRY_LAG_S) * 1000)))
            if 0 <= _j < len(_tt) and abs(int(_tt[_j]) - int((t + 60 + ENTRY_LAG_S) * 1000)) < 120000:
                e_px = float(_ak[_j] if d == 1 else _bd[_j])
                if d * (e_px - float(slp)) > 0:
                    dist = abs(e_px - slp)
                    pos_nosp = True      # the fill already paid the spread; exits trigger on the bid (buy) / ask (sell)
        # 2026-09-29 (owner): the spread is fixed at 7 pts on this broker, but
        # that is 1.2 % of a wide trade and 8.7 % of a tight one - and a market
        # too small to move cannot pay for it at all
        if c["min_range"] and i >= 60 and sorted(rng[i-60:i])[30] < float(c["min_range"]):
            blocked += 1
            continue
        if c["cost_max"] and dist > 0 and (spread / dist) * 100.0 > float(c["cost_max"]):
            blocked += 1
            continue
        lot = LOT * (float(c["size_hot"]) if nv >= 1.0 else 1.0)
        if LADH is not None:
            lot = _RLOT.lot(c["lot_rule"], LADH.names())
        if flip and nv >= 1.0:
            lot *= float(c["flip_hot_size"])
        if not i_fire and i >= 1440 and mv2 == 1:
            lot *= float(c["first_move_size"])
        if not i_fire and i >= 1440 and 1 <= mv2 <= int(c["early_moves_max"]):
            lot *= float(c["early_moves_size"])
        if flip and streak > 0:
            lot *= float(c["flip_loss_size"])
        pos_hs = float(c["hour_size"]) if g.hour in size_h else 1.0
        if streak > 0 and g.hour >= 8:
            pos_hs *= float(c["day_loss_size"])
        lot *= pos_hs
        eq_v = False
        eq_mult = 1.0
        eq_req = 1.0
        bal_now = bal + run            # the balance live reads at the entry decision
        lot_prop = lot                 # the unadjusted (balance-scaled) lot
        if LIM_LIVE and float(c["min_balance"]) and bal_now < float(c["min_balance"]):
            n_minbal += 1
            blocked += 1
            continue
        if EQHOOK is not None:
            _m, eq_v = EQHOOK(eq_all)
            eq_req = float(_m)
            if _m != 1.0:
                _l2 = max(0.01, math.floor(lot * _m / 0.01 + 1e-9) * 0.01)
                eq_mult = _l2 / lot if lot else 1.0
                lot = _l2
        lot_pol = lot                  # after the sizing policy, before the fit
        if dist <= B.S_MIN_DIST:
            continue
        if not LIM_LIVE and dist * LOT > B.MAX_RISK_PCT * 230.0:
            continue
        if DEBT_MAIN_MULT is not None and debt_now > 0.5:
            # 2026-10-10: broker step - floor 0.01 unless the main is a ghost (0)
            lot = 0.0 if float(DEBT_MAIN_MULT) == 0 else max(0.01, math.floor(lot * float(DEBT_MAIN_MULT) / 0.01 + 1e-9) * 0.01)
        if c.get("risk_const") and lot > 0:      # a ghost main (lot 0) stays a ghost
            _rc = max(0.0, bal_ref + run) * float(c["risk_const"]) / 100.0
            lot = max(0.01, math.floor((_rc / dist) / 0.01 + 1e-9) * 0.01)
            if dist * lot > _rc * 1.0001:
                n_rc_over += 1
        _risk = dist * lot
        if c["risk_max"] and _risk > float(c["risk_max"]):
            blocked += 1
            continue
        # NOTE: against the balance the account STARTED with, not the running
        # one. This strategy trades a fixed lot, so the risk per trade does
        # not grow with profit; a cap that did grow would simply stop binding
        # once the account was ahead - which is exactly when the deep holes
        # happen. Tested both ways on 2026-09-29, see lab/CHERCHEUR.md.
        if c["risk_pct"] and _risk > bal_ref * float(c["risk_pct"]) / 100.0:
            blocked += 1
            continue
        if c["bank_mult"] and _risk > (BANK0 + max(0.0, run)) / float(c["bank_mult"]):
            blocked += 1
            continue
        # cap the money by shrinking the lot, keeping the trade
        _fit = 0.0
        if c["risk_fit"]:
            _fit = (bal_now if LIM_LIVE else bal_ref) * float(c["risk_fit"]) / 100.0
        if c["risk_fit_abs"]:
            _a = float(c["risk_fit_abs"])
            _fit = _a if not _fit else min(_fit, _a)
        if _fit and _risk > _fit:
            lot = math.floor((_fit / dist) / 0.01) * 0.01
            if lot < 0.01:
                blocked += 1
                continue
            _risk = dist * lot
        hard_cap = 0.0
        if LIM_LIVE and float(c["hard_cap_pct"]) > 0:
            # live order: the 10% ceiling is checked on the FINAL lot, against
            # the current balance, and refuses the trade (no shrink)
            hard_cap = float(c["hard_cap_pct"]) * bal_now
            if _risk > hard_cap:
                blocked += 1
                continue
        # aim only for what is left of the day's cap, never past rr
        pos_rr = rr
        if c["cap_fit"] and day_cap_eff and debt_now <= 0.5:
            _need = day_cap_eff - day_profit
            if _need > 0:
                pos_rr = min(rr, (_need / lot + spread) / dist)
        tp = e_px + d * pos_rr * dist
        lp_virt = bool(LOSSPAUSE and lp_paused) or bool(eq_v)
        if lp_virt:
            lp_snap = (run, pk, chest, debt_led, streak, wins)
        pos = (d, e_px, float(slp), tp, dist, e_px - d * dist / 2.0, False, lot)
        pos_t_in = t + 60; bullet_fill = None
        pos_hb_t = t
        pos_geo = None
        if TLMODE:
            tl_stats["entries"] += 1
        pos_trailed = False
        last_hour = t // 3600
        n_trades += 1
        day_n += 1
        if TRACE is not None:
            _m = sorted(rng[i-60:i])[30] if i >= 60 else 0.0
            # 2026-10-01: lot and risk recorded so a study can tell whether a
            # money cap BOUND on this trade without reconstructing the lot
            # from the balance and the nervosity. A reconstruction that
            # drifts from this line would quietly mismeasure the cap.
            cur_tr = {"t": t, "d": d, "flip": bool(flip), "dist": round(dist, 1),
                      "lot": round(lot, 2), "risk": round(dist * lot, 2),
                      # review 10: the decision's own ladder - proposed, policy,
                      # fitted lot, the balance read, and each cap in dollars
                      "lot_prop": round(lot_prop, 2), "lot_pol": round(lot_pol, 2),
                      "bal_now": round(bal_now, 2), "fit_cap": round(_fit, 2), "hard_cap": round(hard_cap, 2),
                      # NOMINAL worst-case add capacity (bullet count x half-distance risk)
                      "add_max_risk": round(int(NB * (eq_req if (EQHOOK is not None and EQ_ADDS) else 1.0)) * 0.5 * dist * BLOT, 2),
                      # review 11: requested vs achieved, and the permitted add
                      # count/risk BEFORE and AFTER the policy on this decision
                      "req_mult": eq_req, "ach_mult": round(eq_mult, 4),
                      "add_cnt_before": int(NB), "add_cnt_after": int(NB * (eq_req if (EQHOOK is not None and EQ_ADDS) else 1.0)),
                      "add_permitted_before": round((int(NB) * 0.5 * dist * BLOT) if (debt_now > 0.5 and streak < K) else 0.0, 2),
                      # RULE-PERMITTED contingent budget from facts known at entry: the
                      # package fires adds only in debt and below the loss-streak cap
                      "add_permitted_risk": round((int(NB * (eq_req if (EQHOOK is not None and EQ_ADDS) else 1.0)) * 0.5 * dist * BLOT)
                                                  if (debt_now > 0.5 and streak < K) else 0.0, 2),
                      "tc_entry": t,
                      "med": round(_m, 1), "nerv": round(nv, 2),
                      "power": (round(rng[i] / _m, 2) if _m > 0 else None),
                      "age": int((t - (hi_since if d == 1 else lo_since)) // 60),
                      "touch": (hi_touch if d == 1 else lo_touch),
                      "win": None, "pnl": None, "virt": lp_virt}
            TRACE.append(cur_tr)
        if c.get("delay_main_mid") and debt_now > 0.5:
            # the candidate: in debt the MAIN waits at the recovery midpoint with the
            # ORIGINAL stop and target; no other signal is taken while it waits
            if cur_tr is not None:
                cur_tr.update({"delayed_setup": True, "e0": e_px, "sl": float(slp), "tp": tp, "mid": e_px - d * dist / 2.0})
            pend = {"d": d, "e0": e_px, "sl": float(slp), "tp": tp, "dist": dist, "mid": e_px - d * dist / 2.0, "lot": lot, "t0": t, "trace": cur_tr}
            pos = None; pos_geo = None; cur_tr = None
            n_trades -= 1; day_n -= 1; n_pend += 1
    dd = pk2 = worst = 0.0
    for v in curve:
        pk2 = max(pk2, v)
        dd = min(dd, v - pk2)
        worst = max(worst, pk2 - v)
    # 2026-09-29 (proof page): the daily curve with its dates - `curve[i]`
    # is the running net at the START of day i, so pair it with day keys
    days = []
    if len(R):
        seen = set()
        for r in R:
            k = datetime.fromtimestamp(int(r["time"]), tz=timezone.utc).strftime("%Y-%m-%d")
            if k not in seen:
                seen.add(k)
                days.append(k)
    dated = [[days[i], round(v, 2)] for i, v in enumerate(curve) if i < len(days)]
    if days:
        dated.append([days[-1], round(run, 2)])
    return {"net": round(run, 2), "maxdd": round(dd, 2), "worst_debt": round(worst, 2), "trades": n_trades,
            "wr": round(wins / n_trades * 100, 1) if n_trades else 0.0, "blocked": blocked, "minbal": n_minbal, "rc_over": n_rc_over, "rearm": n_rearm, "internal": n_int, "curve": dated, "pnls": pnls,
            "trailed": n_trail, "trail_exits": n_trail_exit,
            "trail_gain_pts": round(trail_gain, 1),
            "storm_exits": n_storm_exit, "flip_exits": n_flip_exit,
            "virtual": n_virt, "eq_all": len(eq_all),
            "mtm_dd_adverse": round(mtm_dd_adv, 2), "mtm_dd_close": round(mtm_dd_close, 2),
            "cc_dd": round(_cc_dd(pnls), 2),
            "pend": {"setups": n_pend, "filled": n_pend_fill, "missed_win": n_pend_mw, "cancelled_stop_first": n_pend_ml,
                     "ambiguous": n_pend_amb, "ambiguous_kinds": pend_amb_kinds, "favorable_cancels": n_pend_fav_cancel,
                     "still_waiting": 1 if pend is not None else 0},
            "tl": {k: (v if not isinstance(v, list) else {"n": len(v), "median": (sorted(v)[len(v) // 2] if v else None),
                                                           "min": (min(v) if v else None), "max": (max(v) if v else None)})
                   for k, v in tl_stats.items()},
            "tl_events": tl_events}


def _cc_dd(pnls):
    """close-to-close realised drawdown over every closed result (the
    daily-sampled worst_debt misses intraday realised dips)."""
    c = pk = dd = 0.0
    for p in pnls:
        c += p; pk = max(pk, c); dd = max(dd, pk - c)
    return dd


def run_cfg(R, spread, cfg):
    mid = len(R) // 2
    return {"full": simulate(R, spread, cfg), "h1": simulate(R[:mid], spread, cfg), "h2": simulate(R[mid:], spread, cfg)}


def verdict(v, base):
    f, b = v["full"], base["full"]
    dn = f["net"] - b["net"]
    if abs(f["trades"] - b["trades"]) < 3 and abs(dn) < 1.0 and abs(f["worst_debt"] - b["worst_debt"]) < 1.0:
        return "="
    d1 = v["h1"]["net"] - base["h1"]["net"]
    d2 = v["h2"]["net"] - base["h2"]["net"]
    w = f["worst_debt"] - b["worst_debt"]
    w1 = v["h1"]["worst_debt"] - base["h1"]["worst_debt"]
    w2 = v["h2"]["worst_debt"] - base["h2"]["worst_debt"]
    # 2026-09-29: an A must also make more money over the FULL period - the
    # halves are simulated on their own (each starts with no debt), so both
    # can be up while the full run, path-dependent, is down (rr10 tonight:
    # halves +, full -8.53 -> it was called A and a twin started)
    if d1 > 0 and d2 > 0 and dn > 0 and w <= 0.5:
        return "A"
    if (dn >= -0.05 * abs(b["net"]) and w1 < 0 and w2 < 0) or (dn > 0 and (d1 > 0 or d2 > 0) and w <= 0.5):
        return "B"
    return "C"


# ---- 2026-09-29 (owner): two more views on every idea -------------------
# 1) the LONG window: the most M1 history the terminal gives. Its "Max bars
#    in chart" setting caps it (100000 today = ~69 days); raise the setting
#    and this grows by itself. A weaker result here is a caution, never a
#    reason to drop an idea (owner rule 2026-09-29).
# 2) the REAL trades: the entries the bot really took (bos_journal*.csv,
#    deduplicated across accounts), replayed with the idea's rules on the
#    real M1 path after each entry - the same money and exit code as above.
def bars_long():
    u = next(x for x in json.load(open(os.path.join(LIVE, "owl_nest_users.json"), encoding="utf-8")) if x["id"] == "std")
    if not mt5.initialize(path=u["terminal"]):
        return None, None
    sym = "BTCUSD" if mt5.symbol_info("BTCUSD") else "BTCUSDm"
    R = None
    for n in (499000, 299000, 199000, 149000, 99000, 90000, 80000, 70000):
        try:
            R = mt5.copy_rates_from_pos(sym, mt5.TIMEFRAME_M1, 0, n)
        except Exception:
            R = None
        if R is not None and len(R) >= n:
            break
        R = None
    mt5.shutdown()
    return sym, R


# the accounts whose journals count as "the real trades": never touched by
# hand (owner 2026-09-29). Names never leave the server.
REAL_SOURCES = ["bos_journal_valere.csv", "bos_journal_infinity.csv"]   # the demo runs on another broker feed: shown apart


def real_entries(files=None):
    import csv
    uniq = {}
    for f in [os.path.join(LIVE, x) for x in (files or REAL_SOURCES)]:
        try:
            with open(f, encoding="utf-8", errors="replace") as fh:
                for r in csv.DictReader(fh):
                    if r.get("is_add") == "True" or not r.get("exit_time_utc") or not r.get("entry_price"):
                        continue
                    key = (r["entry_time_utc"][:16], r["direction"])
                    if key in uniq:
                        continue
                    t = datetime.fromisoformat(r["entry_time_utc"].replace("Z", "+00:00")).timestamp()
                    e, sl = float(r["entry_price"]), float(r["sl"])
                    dist = float(r.get("dist_pts") or abs(e - sl))
                    uniq[key] = {"t": int(t), "d": 1 if r["direction"] == "BUY" else -1, "e": e, "sl": sl, "dist": dist,
                                 "nerv": float(r.get("nervosity") or 1.0), "flip": r.get("kind") == "FLIP-BOS",
                                 "kind": r.get("kind"), "pnl": float(r.get("profit_usd") or 0),
                                 "internal": (r.get("internal") == "True"),
                                 "move": float(r.get("movement_count") or 0)}
        except Exception:
            continue
    return sorted(uniq.values(), key=lambda x: x["t"])


def simulate_real(T, R, spread, cfg):
    """The idea's rules on the bot's REAL entries: filters decide which of
    them it would have taken, the target and the money rules decide what
    they would have paid, walking the real M1 path after each entry."""
    c = cfg_of(cfg)
    rr, LOT = float(c["rr"]), float(c["lot"])
    # the account's own size: same arithmetic as structure_bos_bot.day_roll()
    bal = float(c["balance"] or 0.0)
    ratio = (bal / float(c["scale_ref"])) if (bal > 0 and float(c["scale_ref"]) > 0) else 1.0
    if bal > 0:
        LOT = max(0.01, math.floor((LOT * ratio) / 0.01) * 0.01)
    day_cap_eff = float(c["day_cap"]) * ratio
    if c["cap_rr"] and day_cap_eff:
        rr = float(c["cap_rr"])     # a capped account's own target
    bal_ref = bal if bal > 0 else BAL0
    NB, K = float(c["bullets"]), int(c["k_streak"])
    LADH = _RLOT.History(200.0) if c.get("lot_rule") else None   # robot_lot: a money with a lot formula
    skip_wd, skip_h = set(c["skip_wd"] or []), set(c["skip_hours"] or [])
    size_h = set(int(h) for h in (c["size_hours"] or []))
    times =[int(r["time"]) for r in R]
    closes = [float(r["close"]) for r in R]
    # This path replays the bot's REAL entries and runs no structure
    # engine of its own, so the trail needs the protected level as it
    # stood BEFORE each bar. Built once, read by index.
    _prot = None
    if c["trail_prot"]:
        _pe = B.Struct()
        _pe.quiet = True
        _prot = []
        for _r in R:
            _prot.append((_pe.trend,
                          _pe.prot_lo[1] if _pe.prot_lo else None,
                          _pe.prot_hi[1] if _pe.prot_hi else None))
            _pe.step(int(_r["time"]), float(_r["open"]),
                     float(_r["high"]), float(_r["low"]),
                     float(_r["close"]))
    run = pk = worst = 0.0
    streak = 0
    last_close_t = last_flip_t = None
    last_win_t = None
    cont_left = 0
    n_trades = wins = blocked = 0
    actual_taken = 0.0        # the real money of exactly the entries taken: like-for-like with `net`
    open_until = -1
    hb_log = []               # hour brake: (entry t, block, money) of every closed trade
    for e in T:
        t = e["t"]
        if not times or t < times[0]:
            continue
        i = bisect.bisect_left(times, t)
        if i >= len(times) or i < open_until:
            continue
        g = datetime.fromtimestamp(t, tz=timezone.utc)
        nv = e["nerv"]
        if e.get("internal") and not int(c.get("internal") or 0):
            blocked += 1          # a kind of trade this replay does not model
            continue
        if nv >= float(c["storm"]):
            continue
        if c["nerv_gate"] and nv > 1.0:
            blocked += 1
            continue
        if c["nerv_floor"] and nv < float(c["nerv_floor"]):
            blocked += 1
            continue
        if c["debt_nerv_gate"] and nv > 1.0 and max(0.0, pk - run) > 0.5:
            blocked += 1
            continue
        if c["wait_min"] and last_close_t is not None and t - last_close_t < c["wait_min"] * 60:
            blocked += 1
            continue
        if c["cap_wait"] and day_cap_eff and last_close_t is not None and t - last_close_t < c["cap_wait"] * 60:
            blocked += 1
            continue
        if c["wait_win"] and last_win_t is not None and t - last_win_t < c["wait_win"] * 60:
            blocked += 1
            continue
        if c["ext_pts"] and i >= 61 and abs(closes[i-1] - closes[i-61]) > c["ext_pts"]:
            blocked += 1
            continue
        if c["chase_pts"] and i >= 61 and e["d"] * (closes[i-1] - closes[i-61]) > float(c["chase_pts"]):
            blocked += 1
            continue
        if skip_wd and g.weekday() in skip_wd:
            blocked += 1
            continue
        if skip_h and g.hour in skip_h:
            blocked += 1
            continue
        if c["hour_brake_days"] and _hb_stop(hb_log, t, g.hour, c["hour_brake_days"]):
            blocked += 1
            continue
        debt_now = max(0.0, pk - run)
        if e["flip"]:
            last_flip_t = t
            cont_left = int(c["n_cont"])
        elif debt_now > 0.5:
            if cont_left > 0 and last_flip_t is not None:
                cont_left -= 1
            else:
                blocked += 1
                continue
        if c["pb_dir_gate"]:
            _ic = bisect.bisect_right(times, t - 60) - 1     # the last bar closed at the entry
            if _ic < 0 or not _pb_ok(c, R, _ic, e["d"], e["e"]):
                blocked += 1
                continue
        d, ent, sl, dist = e["d"], e["e"], e["sl"], e["dist"]
        if c["cost_max"] and dist > 0 and (spread / dist) * 100.0 > float(c["cost_max"]):
            blocked += 1
            continue
        lot = LOT * (float(c["size_hot"]) if nv >= 1.0 else 1.0)
        if LADH is not None:
            lot = _RLOT.lot(c["lot_rule"], LADH.names())
        if e["flip"] and nv >= 1.0:
            lot *= float(c["flip_hot_size"])
        if not e.get("internal") and e.get("move") == 1:
            lot *= float(c["first_move_size"])
        if not e.get("internal") and 1 <= (e.get("move") or 0) <= int(c["early_moves_max"]):
            lot *= float(c["early_moves_size"])
        if e["flip"] and streak > 0:
            lot *= float(c["flip_loss_size"])
        hs = float(c["hour_size"]) if g.hour in size_h else 1.0
        if streak > 0 and g.hour >= 8:
            hs *= float(c["day_loss_size"])
        lot *= hs
        tp =ent + d * rr * dist
        mid = ent - d * dist / 2.0
        hit_mid = False
        win = None
        j = i
        while j < len(R):
            h, l = float(R[j]["high"]), float(R[j]["low"])
            if _prot is not None:
                _tr, _plo, _phi = _prot[j]
                if _tr == d:
                    _lv = _plo if d == 1 else _phi
                    if _lv is not None and d * (_lv - sl) > 0 \
                            and d * (_lv - float(R[j]["open"])) < 0 \
                            and (int(c["trail_prot"]) == 1
                                 or d * (_lv - ent) > 0):
                        sl = _lv
            if not hit_mid and ((l <= mid) if d == 1 else (h >= mid)):
                hit_mid = True
            hit_sl = (l <= sl) if d == 1 else (h >= sl)
            hit_tp = (h >= tp) if d == 1 else (l <= tp)
            if hit_sl or hit_tp:
                win = bool(hit_tp and not hit_sl)
                break
            j += 1
        if win is None:
            continue
        open_until = j
        pts = ((rr * dist - spread) if win
               else ((d * (sl - ent) - spread) if c["trail_prot"]
                     else -(dist + spread)))
        debt = max(0.0, pk - run)
        _before = run
        run += pts * lot
        run -= drag_cost(c, lot)
        if debt > 0.5 and streak < K and hit_mid and NB > 0:
            run += ((1.3 * dist - spread) if win
                    else ((d * (sl - mid) - spread) if c["trail_prot"]
                          else -(dist / 2.0 + spread))) * BLOT * NB * hs
        if c["hour_brake_days"]:
            hb_log.append((t, _hb_block(g.hour), run - _before))
        streak = 0 if win else streak + 1
        if LADH is not None:                # 2026-10-26: the robot's lot formula reads its own history
            LADH.add(run - _before)
        wins += 1 if win else 0
        pk = max(pk, run)
        worst = max(worst, pk - run)
        last_close_t = times[j]
        if win:
            last_win_t = times[j]
        n_trades += 1
        actual_taken += float(e.get("pnl") or 0.0)
    return {"debt_mode_modelled": "hwm",  # this path has no chest, so it cannot run "half"
            "net": round(run, 2), "worst_debt": round(worst, 2), "trades": n_trades,
            "wr": round(wins / n_trades * 100, 1) if n_trades else 0.0, "blocked": blocked, "n_real": len(T),
            "actual": round(actual_taken, 2), "actual_all": round(sum(x["pnl"] for x in T), 2)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rr", type=float)
    ap.add_argument("--trail-prot", type=int,
                    help="move the stop to each new protected level:"
                         " 1 = always, 2 = only past the entry")
    ap.add_argument("--n-cont", type=int)
    ap.add_argument("--wait", type=int, help="minutes after a close")
    ap.add_argument("--wait-win", type=int, help="minutes after a winning close only")
    ap.add_argument("--cap-resume-h4", type=int, help="after the daily cap is hit, resume at the Nth next H4 candle (target counted again); needs a cap; 0 = next UTC day")
    ap.add_argument("--ext", type=float, help="no entry after this many points in the last hour")
    ap.add_argument("--chase", type=float, help="no entry after this many points in the last hour the trade's way")
    ap.add_argument("--skip-wd", type=str, help="weekdays to skip, 0=Mon..6=Sun, comma list")
    ap.add_argument("--skip-hours", type=str, help="UTC hours to skip, e.g. 0-8 or 0,1,2")
    ap.add_argument("--size-hot", type=float, help="lot multiplier when nervosity >= 1.0")
    ap.add_argument("--flip-hot-size", type=float, help="lot multiplier on a change-of-direction trade when nervosity >= 1.0")
    ap.add_argument("--first-move-size", type=float, help="lot multiplier when the entry is the first big move counted in the last 2 hours")
    ap.add_argument("--early-moves-size", type=float, help="lot multiplier when 1 to --early-moves-max big moves were counted in the last 2 hours")
    ap.add_argument("--early-moves-max", type=int, help="most big moves counted in the last 2 hours for --early-moves-size to apply (1-3)")
    ap.add_argument("--hour-size", type=str, help="HOURS:X = lot multiplier X (bullets too) at these UTC entry hours, e.g. 8-24:0.5")
    ap.add_argument("--hour-brake", type=int, help="no entry in a UTC block (01-08, 08-16, 16-21, 21-01) while its trades of the last X days (at least 5) lose in total; 7-28, 0 = off")
    ap.add_argument("--flip-loss-size", type=float, help="lot multiplier on a change-of-direction trade when the previous trade lost")
    ap.add_argument("--day-loss-size", type=float, help="lot multiplier (bullets too) when the previous trade lost and the entry is 08-24 UTC (0.25-1.0)")
    ap.add_argument("--pb-gate", type=int, help="1 = the live pullback-direction filter (the bot's own rule), 0 = off")
    ap.add_argument("--pb-gate-mode", type=str, help="the filter's rule: trend (official), choch, strict")
    ap.add_argument("--nerv-gate", action="store_true")
    ap.add_argument("--nerv-floor", type=float, help="no entry when the market's pace at entry is under X (1.0 = usual)")
    ap.add_argument("--debt-nerv-gate", action="store_true", help="refuse only when still in the red AND nervous")
    ap.add_argument("--bullets", type=float)
    ap.add_argument("--k-streak", type=int)
    ap.add_argument("--cost-max", type=float, help="refuse an entry whose spread is over X %% of the stop distance")
    ap.add_argument("--min-range", type=float, help="refuse an entry when the median 60-min candle range is under X points")
    ap.add_argument("--cap-fit", type=float,
                    help="aim each target only for what is left of a daily cap of $X"
                         " (this replay has no cap of its own); 0 = off")
    ap.add_argument("--cap-rr", type=float,
                    help="on an account with a daily cap, aim for X times the risk instead of rr;"
                         " base and variant both get valere's daily cap (this replay has none); 0 = off")
    ap.add_argument("--cap-wait", type=int,
                    help="on an account with a daily cap, no new trade for X minutes after a close;"
                         " base and variant both get valere's daily cap (this replay has none); 0 = off")
    ap.add_argument("--spread", type=float, default=7.0)
    ap.add_argument("--drag", type=str, help="per-trade cost in $ at 0.02 lot: a number, or 'auto' = last night's measured gap once it rests on 30 trades; default raw")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(_ARGV)
    over = {}
    if a.rr is not None: over["rr"] = a.rr
    if a.n_cont is not None: over["n_cont"] = a.n_cont
    if a.wait is not None: over["wait_min"] = a.wait
    if a.wait_win is not None: over["wait_win"] = a.wait_win
    if a.cap_resume_h4 is not None: over["cap_resume_h4"] = a.cap_resume_h4
    if a.drag is not None: over["drag"] = None if str(a.drag).strip().lower() == "auto" else float(a.drag)
    if a.ext is not None: over["ext_pts"] = a.ext
    if a.chase is not None: over["chase_pts"] = a.chase
    if a.skip_wd: over["skip_wd"] = [int(x) for x in a.skip_wd.split(",") if x.strip()]
    if a.skip_hours:
        hs = set()
        for part in a.skip_hours.split(","):
            if "-" in part:
                lo, hi = part.split("-"); hs.update(range(int(lo), int(hi)))
            elif part.strip():
                hs.add(int(part))
        over["skip_hours"] = sorted(hs)
    if a.size_hot is not None: over["size_hot"] = a.size_hot
    if a.flip_hot_size is not None: over["flip_hot_size"] = a.flip_hot_size
    if a.first_move_size is not None: over["first_move_size"] = a.first_move_size
    if a.early_moves_size is not None: over["early_moves_size"] = a.early_moves_size
    if a.early_moves_max is not None: over["early_moves_max"] = a.early_moves_max
    if a.flip_loss_size is not None: over["flip_loss_size"] = a.flip_loss_size
    if a.day_loss_size is not None: over["day_loss_size"] = a.day_loss_size
    if a.hour_brake is not None: over["hour_brake_days"] = a.hour_brake
    if a.hour_size:
        _hp, _hx = a.hour_size.rsplit(":", 1)
        hs = set()
        for part in _hp.split(","):
            if "-" in part:
                lo, hi = part.split("-"); hs.update(range(int(lo), int(hi)))
            elif part.strip():
                hs.add(int(part))
        over["size_hours"] = sorted(hs)
        over["hour_size"] = float(_hx)
    if a.pb_gate is not None: over["pb_dir_gate"] = bool(a.pb_gate)
    if a.pb_gate_mode: over["pb_gate_mode"] = a.pb_gate_mode
    if a.nerv_gate: over["nerv_gate"] = True
    if a.nerv_floor is not None: over["nerv_floor"] = a.nerv_floor
    if a.debt_nerv_gate: over["debt_nerv_gate"] = True
    if a.bullets is not None: over["bullets"] = a.bullets
    if a.k_streak is not None: over["k_streak"] = a.k_streak
    if a.cost_max is not None: over["cost_max"] = a.cost_max
    if a.min_range is not None: over["min_range"] = a.min_range
    if a.cap_fit:
        over["cap_fit"] = 1
        over["day_cap"] = a.cap_fit
    base_over = {}
    if a.cap_rr:
        over["cap_rr"] = a.cap_rr
        if not over.get("day_cap"):
            over["day_cap"] = base_over["day_cap"] = package_cfg("valere")["day_cap"]
    if a.cap_wait:
        over["cap_wait"] = a.cap_wait
        if not over.get("day_cap"):
            over["day_cap"] = base_over["day_cap"] = package_cfg("valere")["day_cap"]
    sym, R = bars()
    base = run_cfg(R, a.spread, base_over)
    v = run_cfg(R, a.spread, over)
    out = {"symbol": sym, "days": round(len(R) / 1440, 1), "spread": a.spread, "cfg": cfg_of(over),
           "base": base, "variant": v, "verdict": verdict(v, base)}
    if a.json:
        print(json.dumps(out))
    else:
        print(f"{sym} {out['days']} days, spread {a.spread:.0f}  cfg {json.dumps(over)}")
        for k in ("full", "h1", "h2"):
            b, x = base[k], v[k]
            print(f"  {k:4s} base {b['trades']:4d} tr {b['wr']:5.1f}% net {b['net']:8.2f} worst {b['worst_debt']:6.2f} | "
                  f"variant {x['trades']:4d} tr {x['wr']:5.1f}% net {x['net']:8.2f} worst {x['worst_debt']:6.2f}  ({x['net']-b['net']:+.2f} net, {x['worst_debt']-b['worst_debt']:+.2f} worst)")
        print(f"  verdict {out['verdict']}")


if __name__ == "__main__":
    main()

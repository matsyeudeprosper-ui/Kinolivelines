#!/bin/bash
# 2026-12-08 round 5: ONE chain (replaces run_round4.sh - never run both). Round 4 stopped by itself: the day's protected room
# for Kino's own work was reached (eval_allowance.KEEP_USD), so its last steps did nothing. This chain WAITS for that room to
# come back (the next UTC day) before each step - it never touches the protection - and does what is still owed, most useful
# first, inside what is left of the 25 USD:
#   1. the base model judged (round 3 comparison)   2. base vs kino_v4 on harness 2, in pairs of 4 jobs
#   3. learning transfer (ap3) judged               (the earlier versions v1/v2 only if the allowance still has room)
cd "$(dirname "$0")/../.."
E="python -X utf8 review/adaptive_eval/adaptive_eval.py"
IDS=a_qualification,a_helpers_compete,a_unreliable_helper,a_competing_providers,a_multi_agent,a_changing
room() {
  while true; do
    S=$(python review/eval_allowance.py status)
    echo "$S" | grep -q '"ok": true' && return 0
    echo "$S" | grep -q 'allowance used\|no open allowance' && { echo "ALLOWANCE-END before: $1"; python review/eval_allowance.py status; echo CHAIN-DONE; exit 0; }
    sleep 900
  done
}
room "judge ap2_base"; $E judge ap2_base --set applied
for C in a_unknown_api,a_missing_tool,a_unreliable_helper,a_failed_integration \
         a_qualification,a_helpers_compete,a_multi_agent,a_changing \
         a_competing_providers,a_misleading_claim,a_intl_logistics,a_digital_physical; do
  room "r4 base $C"; $E play r4_base base --set applied --lib ap2 --h2 --ids $C
  room "r4 kino_v4 $C"; $E play r4_kino_v4 kino_v4 --set applied --lib ap2 --h2 --ids $C
  room "r4 judge base"; $E judge r4_base --set applied --h2
  room "r4 judge kino_v4"; $E judge r4_kino_v4 --set applied --h2
  if [ "$C" = "a_qualification,a_helpers_compete,a_multi_agent,a_changing" ]; then
    room "judge ap3"; $E judge ap3_kino_v3 --set applied
  fi
done
room "v2"; $E play ap2_kino_v2 kino_v2 --set applied --lib ap2 --ids $IDS; room "v2 judge"; $E judge ap2_kino_v2 --set applied
room "v1"; $E play ap2_kino_v1 kino_v1 --set applied --lib ap2 --ids $IDS; room "v1 judge"; $E judge ap2_kino_v1 --set applied
python review/eval_allowance.py status
echo CHAIN-DONE

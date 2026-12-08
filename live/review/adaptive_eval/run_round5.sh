#!/bin/bash
# 2026-12-08 round 5: ONE chain (replaces run_round4.sh - never run both). Round 4 stopped by itself: the day's protected room
# for Kino's own work was reached (eval_allowance.KEEP_USD), so its last steps did nothing. This chain WAITS for that room to
# come back (the next UTC day) before each step - it never touches the protection - and does what is still owed, most useful
# first, inside what is left of the 25 USD:
#   1. base vs kino_v5 (= v4 + the second look, kino_verify) on harness 2 (14 steps), in pairs of 4 jobs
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
# (the base model on the OLD harness is not judged: old-harness numbers are not compared with harness 2 - owner 08/12)
for C in a_unknown_api,a_missing_tool,a_unreliable_helper,a_failed_integration \
         a_qualification,a_helpers_compete,a_multi_agent,a_changing \
         a_competing_providers,a_misleading_claim,a_intl_logistics,a_digital_physical; do
  room "r4 base $C"; $E play r5_base base --set applied --lib ap2 --h2 --ids $C
  room "r5 kino_v5 $C"; $E play r5_kino_v5 kino_v5 --set applied --lib ap2 --h2 --ids $C
  room "r4 judge base"; $E judge r5_base --set applied --h2
  room "r4 judge kino_v5"; $E judge r5_kino_v5 --set applied --h2
  if [ "$C" = "a_qualification,a_helpers_compete,a_multi_agent,a_changing" ]; then
    room "judge ap3"; $E judge ap3_kino_v3 --set applied
  fi
done
room "v2"; $E play ap2_kino_v2 kino_v2 --set applied --lib ap2 --ids $IDS; room "v2 judge"; $E judge ap2_kino_v2 --set applied
room "v1"; $E play ap2_kino_v1 kino_v1 --set applied --lib ap2 --ids $IDS; room "v1 judge"; $E judge ap2_kino_v1 --set applied
python review/eval_allowance.py status
echo CHAIN-DONE

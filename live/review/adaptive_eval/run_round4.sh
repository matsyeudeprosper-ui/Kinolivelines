#!/bin/bash
# 2026-12-08 round 4: ONE chain (replaces run_round3.sh - never run both). Priority order; every step resumes what exists and
# stops by itself when the allowance says so.
#   1. what round 3 still owes: the two ablations judged, the base model completed and judged
#   2. round 4 = the improved mind (kino_v4 = kino_v3 + kino_work.WORK_DISCIPLINE) against the base model, both on harness 2
#      (--h2: nothing cut for the world or the judge), in pairs of 4 jobs so that a stop leaves complete pairs
#   3. learning transfer (ap3), then the earlier versions on six jobs
cd "$(dirname "$0")/../.."
E="python -X utf8 review/adaptive_eval/adaptive_eval.py"
IDS=a_qualification,a_helpers_compete,a_unreliable_helper,a_competing_providers,a_multi_agent,a_changing
$E judge ap2_abl_nodeep --set applied
$E judge ap2_abl_noroute_nocaps --set applied
$E play ap2_base base --set applied --lib ap2; $E judge ap2_base --set applied
for C in a_unknown_api,a_missing_tool,a_unreliable_helper,a_failed_integration \
         a_qualification,a_helpers_compete,a_multi_agent,a_changing \
         a_competing_providers,a_misleading_claim,a_intl_logistics,a_digital_physical; do
  $E play r4_base base --set applied --lib ap2 --h2 --ids $C
  $E play r4_kino_v4 kino_v4 --set applied --lib ap2 --h2 --ids $C
  $E judge r4_base --set applied --h2; $E judge r4_kino_v4 --set applied --h2
done
$E play ap3_kino_v3 kino_v3 --set applied --lib ap2; $E judge ap3_kino_v3 --set applied
$E play ap2_kino_v2 kino_v2 --set applied --lib ap2 --ids $IDS; $E judge ap2_kino_v2 --set applied
$E play ap2_kino_v1 kino_v1 --set applied --lib ap2 --ids $IDS; $E judge ap2_kino_v1 --set applied
python review/eval_allowance.py status
echo CHAIN-DONE

#!/bin/bash
# 2026-12-08 round 3 measurement: ONE chain (one process at a time - the live Kino shares the plan), priority order.
# Every step resumes what exists and stops by itself when the allowance says so.
cd "$(dirname "$0")/../.."
E="python -X utf8 review/adaptive_eval/adaptive_eval.py"
IDS=a_qualification,a_helpers_compete,a_unreliable_helper,a_competing_providers,a_multi_agent,a_changing
$E judge ap2_abl_nodeep --set applied
$E judge ap2_abl_noroute_nocaps --set applied
$E play ap2_base base --set applied --lib ap2; $E judge ap2_base --set applied
$E play ap3_kino_v3 kino_v3 --set applied --lib ap2; $E judge ap3_kino_v3 --set applied
$E play ap2_kino_v2 kino_v2 --set applied --lib ap2; $E judge ap2_kino_v2 --set applied
$E play ap2_kino_v1 kino_v1 --set applied --lib ap2 --ids $IDS; $E judge ap2_kino_v1 --set applied
python review/eval_allowance.py status
echo CHAIN-DONE

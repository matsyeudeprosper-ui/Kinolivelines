#!/bin/bash
# 2026-12-08 round 2 measurement, in priority order; each step stops by itself when the allowance says so.
# Two chains (each its own process, each inside the brain's hourly call limit): bash run_round2.sh 1 | 2
cd "$(dirname "$0")/../.."
E="python -X utf8 review/adaptive_eval/adaptive_eval.py"
IDS=a_qualification,a_helpers_compete,a_unreliable_helper,a_competing_providers,a_multi_agent,a_changing
run() { $E play $1 $2 --set applied --lib ap2 $3 $4; $E judge $1 --set applied; }
if [ "$1" = "1" ]; then
  run ap2_kino_v3 kino_v3
  run ap3_kino_v3 kino_v3
  run ap2_abl_nodeep kino_v3-nodeep --ids $IDS
else
  run ap2_base base
  run ap2_abl_noroute_nocaps kino_v3-noroute-nocaps --ids $IDS
fi
python review/eval_allowance.py status
echo CHAIN-$1-DONE

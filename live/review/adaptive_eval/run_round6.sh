#!/bin/bash
# 2026-12-08 round 6 - NOT STARTED. The contribution of each faculty (owner: "controlled ablation and combination experiments
# using the corrected evaluation harness ... base model, complete Kino, individual faculties disabled").
# Start it ONLY after run_round5.sh has printed CHAIN-DONE (one chain at a time) AND the owner has opened a new evaluation
# allowance: what is left of the 25 USD goes to round 5. Estimated 15-20 USD plan-equivalent for the whole table.
# Same model, same harness 2 (14 steps), same 4 jobs for every arm; r5_base and r5_kino_v5 (round 5) are the two reference
# arms - they are not replayed. One faculty off per arm, then the two pairs that the first ablations pointed at.
cd "$(dirname "$0")/../.."
E="python -X utf8 review/adaptive_eval/adaptive_eval.py"
C=a_qualification,a_helpers_compete,a_multi_agent,a_changing
room() {
  while true; do
    S=$(python review/eval_allowance.py status)
    echo "$S" | grep -q '"ok": true' && return 0
    echo "$S" | grep -q 'allowance used\|no open allowance' && { echo "ALLOWANCE-END before: $1"; python review/eval_allowance.py status; echo CHAIN-DONE; exit 0; }
    sleep 900
  done
}
# most informative first, so that a short allowance still gives the comparisons that matter
for ARM in nodeep noroute-nocaps noverify nolook noskills nofields noroute nocaps nodeep-noskills; do
  room "r6 $ARM"; $E play r6_$ARM kino_v5-$ARM --set applied --lib ap2 --h2 --ids $C
  room "r6 judge $ARM"; $E judge r6_$ARM --set applied --h2
done
python review/eval_allowance.py status
echo CHAIN-DONE

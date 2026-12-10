#!/bin/sh
# customer_e2e_follow.sh (2026-12-10): every 5 min rewrite the raw transcript from the app; commit + push only when it changed.
cd /c/Projects/KinoliveLines || exit 1
UID_=${2:-kctest998}; OUTD=${3:-customer_e2e_20261210}; WHO=${4:-CAMILLE (customer)}; EVERY=${5:-300}
R=live/review/eval/results/$OUTD
end=$(( $(date +%s) + ${1:-172800} ))
while [ $(date +%s) -lt $end ]; do
  (cd live/review/eval && python -X utf8 customer_e2e_transcript.py --uid $UID_ --out $OUTD --who "$WHO" >/dev/null 2>&1)
  (cd live/review/eval && python -X utf8 customer_e2e_metrics.py --uid $UID_ --out $OUTD >/dev/null 2>&1)
  if ! git diff --quiet -- $R/transcript_raw.json 2>/dev/null || ! git ls-files --error-unmatch $R/transcript_raw.json >/dev/null 2>&1; then
    n=$(python -c "import json;print(len(json.load(open('$R/transcript_raw.json',encoding='utf-8'))['msgs']))")
    git add -f $R/TRANSCRIPT.md $R/transcript_raw.json $R/METRICS.md 2>/dev/null
    git -c user.name=Prosper -c user.email=matsyeudeprosper@gmail.com commit -q -m "E2E customer test $UID_: transcript update ($n messages)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_01XZEcKeQT9DBWuDSoxXeMoG" -- $R/TRANSCRIPT.md $R/transcript_raw.json $R/METRICS.md && git push -q origin HEAD && echo "$(date -u +%H:%M) committed $n messages"
  fi
  sleep $EVERY
done

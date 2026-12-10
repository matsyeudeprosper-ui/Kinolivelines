#!/bin/sh
# customer_e2e_follow.sh (2026-12-10): every 5 min rewrite the raw transcript from the app; commit + push only when it changed.
cd /c/Projects/KinoliveLines || exit 1
R=live/review/eval/results/customer_e2e_20261210
end=$(( $(date +%s) + ${1:-172800} ))
while [ $(date +%s) -lt $end ]; do
  (cd live/review/eval && python -X utf8 customer_e2e_transcript.py --uid kctest998 >/dev/null 2>&1)
  if ! git diff --quiet -- $R/transcript_raw.json; then
    n=$(python -c "import json;print(len(json.load(open('$R/transcript_raw.json',encoding='utf-8'))['msgs']))")
    git add -f $R/TRANSCRIPT.md $R/transcript_raw.json
    git -c user.name=Prosper -c user.email=matsyeudeprosper@gmail.com commit -q -m "E2E customer test: transcript update ($n messages)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_01XZEcKeQT9DBWuDSoxXeMoG" && git push -q origin HEAD && echo "$(date -u +%H:%M) committed $n messages"
  fi
  sleep 300
done

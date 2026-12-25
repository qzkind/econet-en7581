#!/bin/bash
# 后台监控 GitHub Actions run 状态，编译完成即退出
RUN_ID="${1:-51679418963}"
REPO="qzkind/econet-en7581"
API="https://api.github.com/repos/$REPO/actions/runs/$RUN_ID"
TOKEN=$(cat .github_token 2>/dev/null || echo "")
DEADLINE=$(( $(date +%s) + 6*3600 ))   # 最多盯 6 小时

echo "[monitor] watching run $RUN_ID (deadline 6h)"
while [ "$(date +%s)" -lt "$DEADLINE" ]; do
    resp=$(curl -s --noproxy '*' --max-time 25 -H "Authorization: token $TOKEN" "$API")
    status=$(echo "$resp" | python -c "import sys,json;d=json.load(sys.stdin);print(d.get('status','?'))" 2>/dev/null)
    conclusion=$(echo "$resp" | python -c "import sys,json;d=json.load(sys.stdin);print(d.get('conclusion') or '')" 2>/dev/null)
    echo "$(date '+%H:%M:%S') status=$status conclusion=$conclusion"
    if [ "$status" = "completed" ]; then
        echo "[monitor] BUILD_FINISHED conclusion=$conclusion"
        exit 0
    fi
    sleep 120
done
echo "[monitor] TIMEOUT after 6h"
exit 3

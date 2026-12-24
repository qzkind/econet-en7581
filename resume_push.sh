#!/bin/bash
# 明早续跑：把本地 commit 6626ce4（完整版固件 + A0 校准回退）推到 GitHub 触发云编译
# 自适应认证：优先 SSH over 443（网络最稳定），其次 GITHUB_TOKEN（HTTPS）
set -u
cd "$(dirname "$0")"

echo "=== 检查本地待推送提交 ==="
git log --oneline -1
git status -sb | head -3

echo ""
echo "=== 方案 A：检测 SSH key 是否已授权 ==="
if ssh -o BatchMode=yes -o ConnectTimeout=8 -o StrictHostKeyChecking=accept-new -T -p 443 git@ssh.github.com 2>&1 | grep -qi "successfully authenticated"; then
    echo "[OK] SSH key 已授权，改用 SSH over 443 推送（网络稳定）"
    git remote set-url origin ssh://git@ssh.github.com:443/qzkind/econet-en7581.git
    git push origin main
    echo ""
    echo "[DONE] push 成功，GitHub Actions 已自动触发编译。"
    echo "       监控产物： python watch_run.py"
    exit 0
fi
echo "[x] SSH key 尚未授权（expected: Permission denied publickey）"

echo ""
echo "=== 方案 B：检测 GITHUB_TOKEN ==="
if [ -n "${GITHUB_TOKEN:-}" ]; then
    echo "[OK] 检测到 GITHUB_TOKEN，走 HTTPS + token"
    AUTH="$(printf 'x-access-token:%s' "$GITHUB_TOKEN" | base64 -w0)"
    git -c "http.extraheader=AUTHORIZATION: basic $AUTH" push origin main
    echo ""
    echo "[DONE] push 成功，GitHub Actions 已自动触发编译。"
    echo "       监控产物： python watch_run.py"
    exit 0
fi
echo "[x] 未检测到 GITHUB_TOKEN"

echo ""
echo "=== 需要你做二选一（约 1 分钟）==="
echo "  A) 授权 SSH key（推荐，网络最稳）："
echo "     1. 浏览器打开 https://github.com/settings/ssh/new"
echo "     2. Title 随意填，Key 粘贴下面这一整行："
cat "$HOME/.ssh/id_ed25519.pub"
echo "     3. 点 Add SSH key，然后回来重跑本脚本"
echo ""
echo "  B) 提供 token："
echo "     1. 打开 https://github.com/settings/tokens 生成 PAT（勾 repo + workflow）"
echo "     2. 然后： export GITHUB_TOKEN=ghp_xxx && ./resume_push.sh"
exit 1

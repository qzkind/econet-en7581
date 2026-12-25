#!/bin/sh
# Usage (Git Bash):
#   ./push.sh https://github.com/<your-name>/econet-en7581.git
set -eu
[ "$#" -eq 1 ] || { echo "usage: $0 <git-repo-url>" >&2; exit 2; }
cd "$(dirname "$0")"
git init -q
git checkout -q -b main 2>/dev/null || true
git add -A
git -c user.name="ECONET Builder" -c user.email="builder@local" commit -q -m "ECONET EN7581: LuminaWrt firmware patches and cloud build workflow" || true
git remote remove origin 2>/dev/null || true
git remote add origin "$1"
if [ -n "${GITHUB_TOKEN:-}" ]; then
  AUTH="$(printf 'x-access-token:%s' "$GITHUB_TOKEN" | base64 -w0)"
  git -c "http.extraheader=AUTHORIZATION: basic $AUTH" push -u origin main --force
else
  git push -u origin main --force
fi
echo "Pushed. Open Actions -> 'Build ECONET EN7581 (LuminaWrt firmware)' -> Run workflow."

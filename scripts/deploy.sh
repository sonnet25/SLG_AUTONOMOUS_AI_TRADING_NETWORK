#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

echo "=== Verifying .env is not tracked ==="
if git ls-files | grep -E '(^|/)\.env$' >/dev/null 2>&1; then
  echo "ERROR: .env is tracked by git! Remove it before pushing."
  exit 1
fi

git status -s
echo "To push to GitHub:"
echo "  git add ."
echo "  git commit -m 'Deploy SLG Autonomous AI Trading Network'"
echo "  git push -u origin main"

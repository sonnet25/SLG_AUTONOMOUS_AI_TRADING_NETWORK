#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/../backend"
if [ -f .venv/bin/activate ]; then
  # shellcheck disable=SC1091
  source .venv/bin/activate
fi

export APP_ENV=test
python3 -m compileall -q app tests
python3 -m unittest discover -s tests -p "test_*.py" -v

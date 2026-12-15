#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/../backend"
if [ -f .venv/bin/activate ]; then
  # shellcheck disable=SC1091
  source .venv/bin/activate
fi

python3 - << 'EOF'
import json, sys
from app.config.settings import get_settings

s = get_settings()
report = s.validate_startup()
print(json.dumps(report, indent=2))
if not report["valid"]:
    sys.exit(1)
EOF

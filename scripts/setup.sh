#!/usr/bin/env bash
set -euo pipefail

echo "=== SLG AUTONOMOUS AI TRADING NETWORK: TERMUX SETUP ==="
if command -v pkg >/dev/null 2>&1; then
  pkg update -y
  pkg install -y python git ffmpeg openssl clang libffi
fi

cd "$(dirname "$0")/../backend"
python3 -m venv .venv
# shellcheck disable=SC1091
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created backend/.env from .env.example — fill in your API keys before running live."
fi
echo "Setup completed successfully."

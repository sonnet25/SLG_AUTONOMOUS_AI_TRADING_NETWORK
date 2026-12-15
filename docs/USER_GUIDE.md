# SLG AI Command Center — User Guide

## 1. Admin Login
Generate your password hash in Termux:
```bash
cd ~/SLG_AUTONOMOUS_AI_TRADING_NETWORK/backend
source .venv/bin/activate
python3 -m app.security.auth --hash-password "YourStrongPasswordHere"
```
Paste the output into `ADMIN_PASSWORD_HASH` in `.env` or Render. Log in via the **Admin Login** button in the top bar.

## 2. Robotics Engine Visualization
The Robotics panel reflects live backend WebSocket events (`/ws/telemetry`):
- **Green glow (`active`)**: Stage is actively processing.
- **Red border (`error` / `halted` / `rejected`)**: Stage blocked, failed, or emergency-halted.
- **Grey (`idle`)**: Stage waiting for next cycle.

## 3. Telegram Owner Commands
Send commands from your authorized `TELEGRAM_CHAT_ID`:
- `/status` — View active mode, order acceptance, and shutdown state.
- `/positions` — Count open positions.
- `/report` — Trigger daily PnL summary.
- `/approve <decision_id>` — Execute an awaiting-approval trade.
- `/reject <decision_id>` — Reject an awaiting-approval trade.
- `/shutdown` — Trigger immediate emergency shutdown.
- `/resume` — Resume order acceptance after shutdown.

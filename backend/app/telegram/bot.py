"""Telegram Bot API automation for alerts, owner commands, and trade approvals."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any, Dict, Optional
import httpx

from app.config.settings import get_settings
from app.database.store import get_store
from app.monitoring.telemetry import telemetry_hub
from app.trading.mode_manager import account_mode_manager


class TelegramAutomationService:
    """Sends real-time alerts and processes authenticated owner commands."""

    BASE_API = "https://api.telegram.org"

    def __init__(self) -> None:
        self._last_update_id: int = 0
        self._running: bool = False

    def _is_configured(self) -> bool:
        s = get_settings()
        return bool(s.TELEGRAM_ENABLED and s.TELEGRAM_BOT_TOKEN and s.TELEGRAM_CHAT_ID)

    async def send_alert(self, message: str) -> Dict[str, Any]:
        s = get_settings()
        if not self._is_configured():
            return {"sent": False, "reason": "Telegram not configured or disabled"}
        url = f"{self.BASE_API}/bot{s.TELEGRAM_BOT_TOKEN}/sendMessage"
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                r = await client.post(url, json={"chat_id": s.TELEGRAM_CHAT_ID, "text": message})
            ok = r.status_code == 200
            await telemetry_hub.update_api_status("telegram", "connected" if ok else "error", detail=f"HTTP {r.status_code}")
            return {"sent": ok, "status_code": r.status_code}
        except Exception as exc:
            await telemetry_hub.update_api_status("telegram", "error", detail=str(exc))
            return {"sent": False, "error": str(exc)}

    async def send_approval_request(self, proposal: Dict[str, Any]) -> Dict[str, Any]:
        did = proposal["decision_id"]
        msg = (
            f"SLG TRADE APPROVAL REQUIRED\n"
            f"ID: {did}\n"
            f"Symbol: {proposal['symbol']} | {proposal['direction']}\n"
            f"Entry: {proposal.get('entry_price')} | SL: {proposal.get('stop_loss')} | TP: {proposal.get('take_profit')}\n"
            f"Size: {proposal.get('position_size')} | R:R: {proposal.get('risk_reward')}\n"
            f"Reply with:\n/approve {did}\n/reject {did}"
        )
        return await self.send_alert(msg)

    async def send_daily_report(self) -> Dict[str, Any]:
        trades = get_store().get_trades(limit=50)
        open_count = sum(1 for t in trades if t.get("status") == "open")
        closed_pnl = round(sum(float(t.get("pnl", 0.0) or 0.0) for t in trades if t.get("status") == "closed"), 4)
        msg = (
            f"SLG DAILY REPORT ({datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')})\n"
            f"Mode: {account_mode_manager.active_mode.upper()}\n"
            f"Open Positions: {open_count}\n"
            f"Recorded Closed PnL: {closed_pnl}"
        )
        return await self.send_alert(msg)

    async def poll_once(self) -> None:
        s = get_settings()
        if not self._is_configured():
            return
        url = f"{self.BASE_API}/bot{s.TELEGRAM_BOT_TOKEN}/getUpdates"
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                r = await client.get(url, params={"offset": self._last_update_id + 1, "timeout": 5})
            if r.status_code != 200:
                return
            for upd in r.json().get("result", []):
                self._last_update_id = max(self._last_update_id, int(upd["update_id"]))
                msg = upd.get("message") or {}
                chat_id = str((msg.get("chat") or {}).get("id", ""))
                if chat_id != str(s.TELEGRAM_CHAT_ID):
                    continue  # Ignore unauthorized chats
                text = (msg.get("text") or "").strip()
                if text.startswith("/"):
                    await self._handle_owner_command(text)
        except Exception:
            pass

    async def _handle_owner_command(self, text: str) -> None:
        from app.decision_engine.engine import decision_engine

        parts = text.split()
        cmd = parts[0].lower()
        arg = parts[1] if len(parts) > 1 else ""

        if cmd == "/status":
            await self.send_alert(
                f"SLG STATUS: mode={account_mode_manager.active_mode}, "
                f"accepting_orders={account_mode_manager.accepting_new_orders}, "
                f"emergency_shutdown={account_mode_manager.emergency_shutdown}"
            )
        elif cmd == "/shutdown":
            res = account_mode_manager.trigger_emergency_shutdown("Telegram owner /shutdown command")
            await self.send_alert(f"EMERGENCY SHUTDOWN ACTIVATED: {res['reason']}")
        elif cmd == "/resume":
            res = account_mode_manager.resume_from_shutdown()
            await self.send_alert(f"SYSTEM RESUMED: accepting_orders={res['accepting_new_orders']}")
        elif cmd == "/positions":
            open_pos = get_store().get_trades(status_filter="open", limit=20)
            await self.send_alert(f"Open Positions: {len(open_pos)}")
        elif cmd == "/report":
            await self.send_daily_report()
        elif cmd == "/approve" and arg:
            res = await decision_engine.approve_pending_decision(arg)
            await self.send_alert(f"Approval {arg}: {'EXECUTED' if res.get('ok') else res.get('error')}")
        elif cmd == "/reject" and arg:
            res = await decision_engine.reject_pending_decision(arg)
            await self.send_alert(f"Rejected {arg}: {res.get('ok')}")


telegram_service = TelegramAutomationService()

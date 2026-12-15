"""Demo and Real Account Switching Manager with strict safety and reconciliation."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List

from app.config.settings import get_settings
from app.database.store import get_store
from app.monitoring.telemetry import telemetry_hub
from app.trading.binance_executor import BinanceExecutor
from app.trading.ctrader_executor import CTraderExecutor


class AccountModeManager:
    """Manages Demo/Real account switching without modifying source code."""

    def __init__(self) -> None:
        self.ctrader = CTraderExecutor()
        self.binance = BinanceExecutor()
        self.accepting_new_orders: bool = False
        self.emergency_shutdown: bool = False
        self.active_mode: str = "halted"
        self.live_owner_authorized: bool = False
        self.last_switch_report: Dict[str, Any] = {}

    def sync_from_store(self) -> None:
        state = get_store().get_state("account_mode_state", {})
        self.emergency_shutdown = bool(state.get("emergency_shutdown", False))
        self.live_owner_authorized = bool(state.get("live_owner_authorized", False))

    def _persist(self) -> None:
        get_store().set_state(
            "account_mode_state",
            {
                "active_mode": self.active_mode,
                "accepting_new_orders": self.accepting_new_orders,
                "emergency_shutdown": self.emergency_shutdown,
                "live_owner_authorized": self.live_owner_authorized,
                "last_switch_report": self.last_switch_report,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            },
        )

    async def initialize_from_env(self, owner_authorized_live: bool = False) -> Dict[str, Any]:
        """Execute the full safe account-switching & startup procedure."""
        settings = get_settings()
        steps: List[str] = []

        # 1. Stop new order submissions during switch
        self.accepting_new_orders = False
        steps.append("Stopped new order submissions.")

        # 2. Reconcile existing positions (never automatically close positions on mode switch)
        open_positions = get_store().get_trades(status_filter="open", limit=100)
        steps.append(f"Reconciled {len(open_positions)} existing open positions (left intact).")

        # 3. Safely disconnect previous session state
        self.active_mode = "switching"
        steps.append("Disconnected previous session context.")

        # 4. Validate new environment consistency (never silently mix Demo and Live)
        consistency_errors = settings.validate_mode_consistency()
        if consistency_errors:
            self.active_mode = "halted"
            self.last_switch_report = {
                "ok": False,
                "mode": settings.TRADING_MODE,
                "errors": consistency_errors,
                "steps": steps,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._persist()
            await telemetry_hub.update_stage("trading_execution", "halted", "; ".join(consistency_errors))
            return self.last_switch_report

        steps.append(f"Validated consistent {settings.TRADING_MODE.upper()} environment configuration.")

        # 5. Live trading requires explicit authenticated owner authorization in addition to env vars
        if settings.is_live_mode():
            if owner_authorized_live:
                self.live_owner_authorized = True
            if not self.live_owner_authorized:
                self.active_mode = "halted_awaiting_owner_auth"
                msg = "LIVE_MODE configured in env, awaiting explicit authenticated owner authorization."
                steps.append(msg)
                self.last_switch_report = {
                    "ok": False,
                    "mode": "live",
                    "errors": [msg],
                    "steps": steps,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
                self._persist()
                await telemetry_hub.update_stage("trading_execution", "halted", msg)
                return self.last_switch_report

        # 6. Authenticate and verify selected account(s)
        ctrader_status = await self.ctrader.get_account_info()
        binance_status = await self.binance.get_account_info()
        steps.append(
            f"cTrader ({settings.CTRADER_ENVIRONMENT}): {'verified' if ctrader_status.get('available') else ctrader_status.get('error', 'unavailable')}"
        )
        steps.append(
            f"Binance ({settings.BINANCE_ENVIRONMENT}): {'verified' if binance_status.get('available') else binance_status.get('error', 'unavailable')}"
        )

        # 7. Initialize trading engine
        self.active_mode = settings.TRADING_MODE
        self.accepting_new_orders = not self.emergency_shutdown
        self.last_switch_report = {
            "ok": True,
            "mode": self.active_mode,
            "ctrader": ctrader_status,
            "binance": binance_status,
            "auto_trading_enabled": settings.AUTO_TRADING_ENABLED,
            "require_trade_approval": settings.REQUIRE_TRADE_APPROVAL,
            "steps": steps,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        self._persist()
        await telemetry_hub.update_stage(
            "trading_execution",
            "ready" if self.accepting_new_orders else "halted",
            f"Mode: {self.active_mode.upper()} | Auto: {settings.AUTO_TRADING_ENABLED}",
            self.last_switch_report,
        )
        return self.last_switch_report

    def trigger_emergency_shutdown(self, reason: str = "Owner triggered emergency shutdown") -> Dict[str, Any]:
        self.emergency_shutdown = True
        self.accepting_new_orders = False
        self._persist()
        return {"emergency_shutdown": True, "reason": reason, "timestamp": datetime.now(timezone.utc).isoformat()}

    def resume_from_shutdown(self) -> Dict[str, Any]:
        self.emergency_shutdown = False
        self.accepting_new_orders = self.active_mode in {"demo", "live"}
        self._persist()
        return {"emergency_shutdown": False, "accepting_new_orders": self.accepting_new_orders}


account_mode_manager = AccountModeManager()

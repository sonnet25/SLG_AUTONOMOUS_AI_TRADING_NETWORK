"""Unified Trading Execution Router for cTrader and Binance."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict

from app.config.settings import get_settings
from app.database.store import get_store
from app.monitoring.telemetry import telemetry_hub
from app.trading.binance_executor import BinanceExecutor
from app.trading.ctrader_executor import CTraderExecutor
from app.trading.mode_manager import account_mode_manager


class TradingExecutionRouter:
    """Routes verified trade approvals to the active Demo or Live broker."""

    def __init__(self) -> None:
        self.binance = BinanceExecutor()
        self.ctrader = CTraderExecutor()

    def _broker_for_symbol(self, symbol: str) -> str:
        return "binance" if symbol.endswith("USDT") else "ctrader"

    async def get_combined_account_info(self, symbol: str = "BTCUSDT") -> Dict[str, Any]:
        broker = self._broker_for_symbol(symbol)
        if broker == "binance":
            return await self.binance.get_account_info()
        return await self.ctrader.get_account_info()

    async def execute_approved_proposal(self, proposal: Dict[str, Any], risk_audit: Dict[str, Any]) -> Dict[str, Any]:
        settings = get_settings()
        if not account_mode_manager.accepting_new_orders or account_mode_manager.emergency_shutdown:
            return {"executed": False, "error": "Execution halted or emergency shutdown active."}
        if not risk_audit.get("approved") or not risk_audit.get("safety_passed"):
            return {"executed": False, "error": "Proposal did not pass AI Risk & Deterministic Safety."}
        if settings.is_live_mode() and not account_mode_manager.live_owner_authorized:
            return {"executed": False, "error": "Live trading lacks explicit authenticated owner authorization."}

        symbol = proposal["symbol"]
        direction = proposal["direction"]
        qty = float(risk_audit["recommended_size"])
        sl = float(proposal["stop_loss"])
        tp = float(proposal["take_profit"]) if proposal.get("take_profit") is not None else None
        broker = self._broker_for_symbol(symbol)

        await telemetry_hub.update_stage("trading_execution", "active", f"Submitting {direction} {symbol} ({qty}) via {broker}")

        if broker == "binance":
            result = await self.binance.place_order(symbol, direction, qty)
        else:
            result = await self.ctrader.place_order(symbol, direction, qty, stop_loss=sl, take_profit=tp)

        if not result.get("executed"):
            await telemetry_hub.update_stage("trading_execution", "error", f"Execution failed: {result.get('error')}")
            return result

        trade_record = {
            "trade_id": f"trd_{uuid.uuid4().hex[:12]}",
            "decision_id": proposal.get("decision_id"),
            "broker": broker,
            "broker_order_id": result.get("order_id"),
            "account_mode": settings.TRADING_MODE,
            "symbol": symbol,
            "direction": direction,
            "quantity": result.get("executed_qty", qty),
            "entry_price": result.get("fill_price") or proposal.get("entry_price"),
            "stop_loss": sl,
            "take_profit": tp,
            "pnl": 0.0,
            "status": "open",
            "break_even_applied": False,
            "partial_closed": False,
            "opened_at": datetime.now(timezone.utc).isoformat(),
        }
        get_store().save_trade(trade_record)
        await telemetry_hub.update_stage("trading_execution", "completed", f"Executed {direction} {symbol} @ {trade_record['entry_price']}")
        return {"executed": True, "trade": trade_record}


trading_router = TradingExecutionRouter()

"""Intelligent Trade Management — Break Even, Trailing Stop, Partial TP, Reversal Exit."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List

from app.config.settings import get_settings
from app.database.store import get_store
from app.market_data.service import market_data_service
from app.trading.ctrader_executor import CTraderExecutor


class IntelligentTradeManager:
    """Monitors open positions and manages Break Even, Trailing Stop, Partial Close, and Reversals."""

    def __init__(self) -> None:
        self.ctrader = CTraderExecutor()

    async def manage_open_positions(self) -> List[Dict[str, Any]]:
        settings = get_settings()
        open_trades = get_store().get_trades(status_filter="open", limit=100)
        actions: List[Dict[str, Any]] = []

        for trade in open_trades:
            symbol = trade["symbol"]
            bundle = market_data_service.latest_bundles.get(symbol)
            if not bundle or bundle.ticker.data_status != "live" or bundle.ticker.last is None:
                continue

            current_price = float(bundle.ticker.last)
            entry = float(trade["entry_price"])
            sl = float(trade["stop_loss"])
            tp = float(trade["take_profit"]) if trade.get("take_profit") is not None else None
            direction = trade["direction"]
            qty = float(trade["quantity"])

            risk_dist = abs(entry - sl)
            if risk_dist <= 0:
                continue

            # Compute current R-multiple and unrealized PnL
            move = (current_price - entry) if direction == "BUY" else (entry - current_price)
            r_multiple = move / risk_dist
            trade["pnl"] = round(move * qty, 4)

            # 1. Automatic Break Even at >= 1.0 R
            if settings.ENABLE_BREAK_EVEN and not trade.get("break_even_applied") and r_multiple >= 1.0:
                new_sl = entry
                if trade.get("broker") == "ctrader" and trade.get("broker_order_id"):
                    await self.ctrader.modify_position_sl_tp(trade["broker_order_id"], stop_loss=new_sl, take_profit=tp)
                trade["stop_loss"] = new_sl
                trade["break_even_applied"] = True
                actions.append({"trade_id": trade["trade_id"], "action": "break_even", "new_sl": new_sl})

            # 2. Trailing Stop Loss at >= 1.5 R (lock 0.5R behind current price)
            if settings.ENABLE_TRAILING_STOP and r_multiple >= 1.5:
                trail_sl = (current_price - 0.5 * risk_dist) if direction == "BUY" else (current_price + 0.5 * risk_dist)
                should_update = (trail_sl > trade["stop_loss"]) if direction == "BUY" else (trail_sl < trade["stop_loss"])
                if should_update:
                    trail_sl = round(trail_sl, 6)
                    if trade.get("broker") == "ctrader" and trade.get("broker_order_id"):
                        await self.ctrader.modify_position_sl_tp(trade["broker_order_id"], stop_loss=trail_sl, take_profit=tp)
                    trade["stop_loss"] = trail_sl
                    actions.append({"trade_id": trade["trade_id"], "action": "trailing_stop", "new_sl": trail_sl})

            # 3. Partial Take Profit at >= 1.5 R (close 50%)
            if settings.ENABLE_PARTIAL_CLOSE and not trade.get("partial_closed") and r_multiple >= 1.5:
                partial_qty = round(qty * 0.5, 6)
                if partial_qty > 0 and trade.get("broker") == "ctrader" and trade.get("broker_order_id"):
                    await self.ctrader.close_position(trade["broker_order_id"], volume=partial_qty)
                trade["quantity"] = round(qty - partial_qty, 6)
                trade["partial_closed"] = True
                actions.append({"trade_id": trade["trade_id"], "action": "partial_take_profit", "closed_qty": partial_qty})

            # 4. Reversal Detection (regime flips strongly against open direction)
            regime = bundle.condition.regime
            reversal = (direction == "BUY" and regime == "trending_down" and r_multiple < -0.7) or (
                direction == "SELL" and regime == "trending_up" and r_multiple < -0.7
            )
            if reversal:
                if trade.get("broker") == "ctrader" and trade.get("broker_order_id"):
                    await self.ctrader.close_position(trade["broker_order_id"])
                trade["status"] = "closed"
                trade["exit_price"] = current_price
                trade["close_reason"] = "reversal_exit"
                trade["closed_at"] = datetime.now(timezone.utc).isoformat()
                actions.append({"trade_id": trade["trade_id"], "action": "reversal_exit", "exit_price": current_price})

            get_store().save_trade(trade)

        return actions


trade_manager = IntelligentTradeManager()

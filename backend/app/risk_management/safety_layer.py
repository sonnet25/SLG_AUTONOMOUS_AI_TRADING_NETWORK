"""Deterministic Safety Layer — cannot be bypassed by any AI agent."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class SafetyCheckResult:
    passed: bool
    reasons: List[str] = field(default_factory=list)


class DeterministicSafetyLayer:
    """Enforces hard, deterministic execution invariants on every trade proposal."""

    BROKER_CONSTRAINTS: Dict[str, Dict[str, float]] = {
        "BTCUSDT": {"min_qty": 0.0001, "max_qty": 100.0},
        "ETHUSDT": {"min_qty": 0.001, "max_qty": 1000.0},
        "EURUSD": {"min_qty": 0.01, "max_qty": 50.0},
        "GBPUSD": {"min_qty": 0.01, "max_qty": 50.0},
        "XAUUSD": {"min_qty": 0.01, "max_qty": 50.0},
        "USOIL": {"min_qty": 0.01, "max_qty": 50.0},
    }

    def validate(
        self,
        proposal: Dict[str, Any],
        recommended_size: float,
        account_info: Dict[str, Any],
        open_positions: List[Dict[str, Any]],
        emergency_shutdown: bool,
        trading_suspended: bool,
    ) -> SafetyCheckResult:
        reasons: List[str] = []

        if emergency_shutdown:
            reasons.append("Emergency shutdown is active.")
        if trading_suspended:
            reasons.append("AI Risk Engine has suspended trading.")

        if not account_info or not account_info.get("available"):
            reasons.append("Account information is unavailable; cannot validate margin or permissions.")
            return SafetyCheckResult(passed=False, reasons=reasons)

        if not account_info.get("trading_permitted", False):
            reasons.append("Broker account does not have trading permission.")

        direction = str(proposal.get("direction", "")).upper()
        if direction not in {"BUY", "SELL"}:
            reasons.append(f"Invalid trade direction '{direction}'.")

        symbol = str(proposal.get("symbol", ""))
        entry = proposal.get("entry_price")
        sl = proposal.get("stop_loss")
        tp = proposal.get("take_profit")

        if entry is None or not math.isfinite(float(entry)) or float(entry) <= 0:
            reasons.append("Invalid or missing entry price.")
        if sl is None or not math.isfinite(float(sl)) or float(sl) <= 0:
            reasons.append("Protective Stop Loss is mandatory (no unprotected positions).")
        elif entry is not None and math.isfinite(float(entry)):
            e_val, sl_val = float(entry), float(sl)
            if direction == "BUY" and sl_val >= e_val:
                reasons.append("Invalid BUY Stop Loss: SL must be strictly below entry price.")
            if direction == "SELL" and sl_val <= e_val:
                reasons.append("Invalid SELL Stop Loss: SL must be strictly above entry price.")

        if tp is not None and math.isfinite(float(tp)) and entry is not None and math.isfinite(float(entry)):
            e_val, tp_val = float(entry), float(tp)
            if direction == "BUY" and tp_val <= e_val:
                reasons.append("Invalid BUY Take Profit: TP must be above entry price.")
            if direction == "SELL" and tp_val >= e_val:
                reasons.append("Invalid SELL Take Profit: TP must be below entry price.")

        if not math.isfinite(recommended_size) or recommended_size <= 0:
            reasons.append("Position size must be a positive finite number.")
        else:
            bounds = self.BROKER_CONSTRAINTS.get(symbol, {"min_qty": 0.0001, "max_qty": 100.0})
            if recommended_size < bounds["min_qty"] or recommended_size > bounds["max_qty"]:
                reasons.append(
                    f"Position size {recommended_size} outside broker constraints [{bounds['min_qty']}, {bounds['max_qty']}] for {symbol}."
                )

        available_margin = float(account_info.get("available_margin", 0.0) or 0.0)
        if available_margin <= 0:
            reasons.append("Insufficient available margin.")

        # Duplicate order & anti-Martingale / uncontrolled averaging down check
        same_symbol_positions = [p for p in open_positions if p.get("symbol") == symbol and p.get("status") == "open"]
        for p in same_symbol_positions:
            if p.get("direction") == direction:
                reasons.append(f"Duplicate/averaging-down blocked: open {direction} position already exists on {symbol}.")
                break

        return SafetyCheckResult(passed=len(reasons) == 0, reasons=reasons)


deterministic_safety_layer = DeterministicSafetyLayer()

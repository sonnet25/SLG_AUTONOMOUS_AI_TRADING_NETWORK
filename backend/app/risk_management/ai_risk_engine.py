"""SLG Autonomous AI Risk Management Engine — adaptive AI risk control without hardcoded limits."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List

from app.ai_agents.providers import AIProviderClient
from app.ai_agents.agents import _extract_json
from app.database.store import get_store
from app.monitoring.telemetry import telemetry_hub
from app.risk_management.safety_layer import deterministic_safety_layer


class SLGAutonomousAIRiskEngine:
    """Independently evaluates portfolio, market, and macro risk using AI + deterministic validation."""

    SYSTEM_PROMPT = (
        "You are the SLG AUTONOMOUS AI RISK MANAGEMENT ENGINE. "
        "You have full authority over position sizing, risk allocation, exposure management, "
        "entry approval/rejection, capital protection, trading suspension, and recovery conditions. "
        "Evaluate account equity, available margin, drawdown, volatility, liquidity, spread, slippage, "
        "correlation, open positions, strategy performance, recent results, and fundamental/news risk. "
        "Never use Martingale or uncontrolled averaging down. Reject weak or dangerous setups. "
        "Output JSON with keys: decision (APPROVE|REJECT|REDUCE|SUSPEND_TRADING), "
        "recommended_position_size (number), risk_allocation_pct (number), "
        "suspend_trading (bool), recovery_conditions (string), reason (string)."
    )

    def __init__(self) -> None:
        self.ai_client = AIProviderClient()
        self.trading_suspended: bool = False
        self.suspension_reason: str = ""
        self.recovery_conditions: str = ""

    def sync_from_store(self) -> None:
        state = get_store().get_state("risk_engine_state", {})
        self.trading_suspended = bool(state.get("trading_suspended", False))
        self.suspension_reason = str(state.get("suspension_reason", ""))
        self.recovery_conditions = str(state.get("recovery_conditions", ""))

    def _persist_state(self) -> None:
        get_store().set_state(
            "risk_engine_state",
            {
                "trading_suspended": self.trading_suspended,
                "suspension_reason": self.suspension_reason,
                "recovery_conditions": self.recovery_conditions,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            },
        )

    async def evaluate_proposal(
        self,
        proposal: Dict[str, Any],
        account_info: Dict[str, Any],
        market_condition: Dict[str, Any],
        open_positions: List[Dict[str, Any]],
        recent_trades: List[Dict[str, Any]],
        emergency_shutdown: bool,
    ) -> Dict[str, Any]:
        await telemetry_hub.update_stage("risk_validation", "active", f"Evaluating risk for {proposal.get('symbol')}")
        audit_id = f"risk_{uuid.uuid4().hex[:12]}"

        # If account info is unavailable, immediately reject without risking capital
        if not account_info or not account_info.get("available"):
            audit = self._build_audit(
                audit_id=audit_id,
                proposal=proposal,
                approved=False,
                recommended_size=0.0,
                safety_passed=False,
                safety_reasons=["Account information unavailable"],
                reason="Rejected: account equity and margin data unavailable.",
                ai_raw={},
            )
            get_store().save_risk_audit(audit)
            await telemetry_hub.update_stage("risk_validation", "rejected", audit["reason"])
            return audit

        risk_context = {
            "proposal": proposal,
            "account_info": account_info,
            "market_condition": market_condition,
            "open_positions": open_positions,
            "recent_trades_count": len(recent_trades),
            "recent_trades_sample": recent_trades[:10],
            "currently_suspended": self.trading_suspended,
        }

        # Call AI Risk Engine (OpenAI primary, Anthropic/Gemini fallback)
        ai_resp = None
        for prov in ("openai", "anthropic", "gemini"):
            res = await self.ai_client.call(prov, self.SYSTEM_PROMPT, json.dumps(risk_context, default=str))
            if res.ok:
                ai_resp = res
                break

        if ai_resp is None or not ai_resp.ok:
            # Fail-closed: if AI risk calculations fail, reject new orders
            audit = self._build_audit(
                audit_id=audit_id,
                proposal=proposal,
                approved=False,
                recommended_size=0.0,
                safety_passed=False,
                safety_reasons=["AI risk calculation failed or AI providers unavailable"],
                reason="Fail-closed rejection: AI Risk Engine could not complete risk assessment.",
                ai_raw={},
            )
            get_store().save_risk_audit(audit)
            await telemetry_hub.update_stage("risk_validation", "rejected", audit["reason"])
            return audit

        parsed = _extract_json(ai_resp.content)
        decision = str(parsed.get("decision", "REJECT")).upper()
        recommended_size = float(parsed.get("recommended_position_size", 0.0) or 0.0)
        suspend = bool(parsed.get("suspend_trading", False)) or decision == "SUSPEND_TRADING"

        if suspend:
            self.trading_suspended = True
            self.suspension_reason = str(parsed.get("reason", "Abnormal risk conditions detected"))
            self.recovery_conditions = str(parsed.get("recovery_conditions", "Volatility and spread normalize"))
            self._persist_state()
        elif self.trading_suspended and decision in {"APPROVE", "REDUCE"}:
            self.trading_suspended = False
            self.suspension_reason = ""
            self._persist_state()

        # Pass through un-bypassable Deterministic Safety Layer
        safety = deterministic_safety_layer.validate(
            proposal=proposal,
            recommended_size=recommended_size,
            account_info=account_info,
            open_positions=open_positions,
            emergency_shutdown=emergency_shutdown,
            trading_suspended=self.trading_suspended,
        )

        approved = decision in {"APPROVE", "REDUCE"} and safety.passed and not suspend
        reason = str(parsed.get("reason", ""))
        if not safety.passed:
            reason = f"{reason} | Safety blocked: {'; '.join(safety.reasons)}".strip(" |")

        audit = self._build_audit(
            audit_id=audit_id,
            proposal=proposal,
            approved=approved,
            recommended_size=recommended_size if approved else 0.0,
            safety_passed=safety.passed,
            safety_reasons=safety.reasons,
            reason=reason,
            ai_raw=parsed,
        )
        get_store().save_risk_audit(audit)
        await telemetry_hub.update_stage(
            "risk_validation",
            "approved" if approved else "rejected",
            f"{proposal.get('symbol')}: {'APPROVED' if approved else 'REJECTED'} ({audit_id})",
        )
        return audit

    @staticmethod
    def _build_audit(
        audit_id: str,
        proposal: Dict[str, Any],
        approved: bool,
        recommended_size: float,
        safety_passed: bool,
        safety_reasons: List[str],
        reason: str,
        ai_raw: Dict[str, Any],
    ) -> Dict[str, Any]:
        return {
            "audit_id": audit_id,
            "decision_id": proposal.get("decision_id", ""),
            "symbol": proposal.get("symbol", ""),
            "approved": approved,
            "recommended_size": recommended_size,
            "safety_passed": safety_passed,
            "safety_reasons": safety_reasons,
            "reason": reason,
            "ai_assessment": ai_raw,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }


risk_engine = SLGAutonomousAIRiskEngine()

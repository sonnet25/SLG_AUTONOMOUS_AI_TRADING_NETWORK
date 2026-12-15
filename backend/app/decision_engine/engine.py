"""Central AI Decision Engine orchestrating data, multi-agent AI, risk, and execution."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List

from app.ai_agents.router import ai_router
from app.config.settings import get_settings
from app.database.store import get_store
from app.market_data.service import market_data_service
from app.monitoring.telemetry import telemetry_hub
from app.risk_management.ai_risk_engine import risk_engine
from app.telegram.bot import telegram_service
from app.trading.mode_manager import account_mode_manager
from app.trading.router import trading_router


class CentralDecisionEngine:
    """Executes the end-to-end autonomous trading decision pipeline."""

    async def evaluate_symbol(self, symbol: str) -> Dict[str, Any]:
        settings = get_settings()
        bundle = market_data_service.latest_bundles.get(symbol)
        if not bundle:
            return {"status": "skipped", "symbol": symbol, "reason": "No market bundle collected yet."}

        if bundle.ticker.data_status != "live" or not bundle.condition.quality_ok:
            return {
                "status": "no_trade",
                "symbol": symbol,
                "reason": f"Market data quality check failed or unavailable ({bundle.ticker.data_status}).",
            }

        await telemetry_hub.update_stage("decision_processing", "active", f"Evaluating {symbol} ({bundle.condition.regime})")

        candles_15m = [c.dict() for c in bundle.candles_by_tf.get("15m", [])[-25:]]
        candles_1h = [c.dict() for c in bundle.candles_by_tf.get("1h", [])[-25:]]
        market_context = {
            "symbol": symbol,
            "asset_class": bundle.asset_class,
            "ticker": bundle.ticker.dict(),
            "condition": bundle.condition.dict(),
            "candles_15m_recent": candles_15m,
            "candles_1h_recent": candles_1h,
            "news": [n.dict() for n in bundle.news],
        }

        pipeline = await ai_router.run_selective_pipeline(symbol, market_context)
        central_parsed = (pipeline.get("central") or {}).get("parsed", {})
        action = str(central_parsed.get("action", "NO_TRADE")).upper()

        decision_id = f"dec_{uuid.uuid4().hex[:12]}"
        entry = central_parsed.get("entry_price") or bundle.ticker.last
        sl = central_parsed.get("stop_loss")
        tp = central_parsed.get("take_profit")

        rr = 0.0
        if entry and sl and tp:
            risk = abs(float(entry) - float(sl))
            reward = abs(float(tp) - float(entry))
            rr = round(reward / risk, 2) if risk > 0 else 0.0

        proposal: Dict[str, Any] = {
            "decision_id": decision_id,
            "symbol": symbol,
            "direction": action if action in {"BUY", "SELL"} else "NO_TRADE",
            "entry_price": float(entry) if entry is not None else None,
            "stop_loss": float(sl) if sl is not None else None,
            "take_profit": float(tp) if tp is not None else None,
            "position_size": 0.0,
            "risk_assessment": central_parsed.get("risk_assessment", "Pending AI Risk Engine"),
            "risk_reward": rr,
            "strategy": central_parsed.get("strategy", "Multi-Agent SMC + Macro"),
            "timeframe": central_parsed.get("timeframe", "15m"),
            "ai_analysis_summary": central_parsed.get("summary", "No actionable setup."),
            "supporting_evidence": central_parsed.get("supporting_evidence", []),
            "agreement_summary": central_parsed.get("agreement_summary", ""),
            "decision_timestamp": datetime.now(timezone.utc).isoformat(),
            "status": "no_trade" if action not in {"BUY", "SELL"} else "proposed",
        }

        if proposal["direction"] == "NO_TRADE":
            get_store().save_decision(proposal)
            await telemetry_hub.update_stage("decision_processing", "idle", f"{symbol}: NO_TRADE")
            return proposal

        # Send proposal to SLG Autonomous AI Risk Management Engine
        account_info = await trading_router.get_combined_account_info(symbol)
        open_positions = get_store().get_trades(status_filter="open", limit=100)
        recent_trades = get_store().get_trades(limit=25)

        risk_audit = await risk_engine.evaluate_proposal(
            proposal=proposal,
            account_info=account_info,
            market_condition=bundle.condition.dict(),
            open_positions=open_positions,
            recent_trades=recent_trades,
            emergency_shutdown=account_mode_manager.emergency_shutdown,
        )
        proposal["position_size"] = risk_audit.get("recommended_size", 0.0)
        proposal["risk_audit"] = risk_audit

        if not risk_audit.get("approved"):
            proposal["status"] = "rejected_by_risk"
            get_store().save_decision(proposal)
            await telegram_service.send_alert(
                f"RISK REJECTED: {symbol} {proposal['direction']}\nReason: {risk_audit.get('reason')}"
            )
            return proposal

        if settings.REQUIRE_TRADE_APPROVAL or not settings.AUTO_TRADING_ENABLED:
            proposal["status"] = "awaiting_approval"
            get_store().save_decision(proposal)
            await telegram_service.send_approval_request(proposal)
            await telemetry_hub.emit_event("approval_required", proposal)
            return proposal

        # Execute automatically when AUTO_TRADING_ENABLED=true and REQUIRE_TRADE_APPROVAL=false
        exec_res = await trading_router.execute_approved_proposal(proposal, risk_audit)
        proposal["status"] = "executed" if exec_res.get("executed") else "execution_failed"
        proposal["execution"] = exec_res
        get_store().save_decision(proposal)
        if exec_res.get("executed"):
            await telegram_service.send_alert(
                f"TRADE EXECUTED ({settings.TRADING_MODE.upper()}): {proposal['direction']} {symbol}\n"
                f"Entry: {proposal['entry_price']} | SL: {proposal['stop_loss']} | TP: {proposal['take_profit']} | Size: {proposal['position_size']}"
            )
        return proposal

    async def approve_pending_decision(self, decision_id: str) -> Dict[str, Any]:
        decisions = get_store().get_decisions(limit=100)
        target = next((d for d in decisions if d.get("decision_id") == decision_id), None)
        if not target:
            return {"ok": False, "error": "Decision not found"}
        if target.get("status") != "awaiting_approval":
            return {"ok": False, "error": f"Decision status is '{target.get('status')}', not awaiting_approval"}

        risk_audit = target.get("risk_audit") or {}
        exec_res = await trading_router.execute_approved_proposal(target, risk_audit)
        target["status"] = "executed" if exec_res.get("executed") else "execution_failed"
        target["execution"] = exec_res
        get_store().save_decision(target)
        return {"ok": exec_res.get("executed", False), "decision": target}

    async def reject_pending_decision(self, decision_id: str, reason: str = "Rejected by owner") -> Dict[str, Any]:
        decisions = get_store().get_decisions(limit=100)
        target = next((d for d in decisions if d.get("decision_id") == decision_id), None)
        if not target:
            return {"ok": False, "error": "Decision not found"}
        target["status"] = "rejected_by_owner"
        target["rejection_reason"] = reason
        get_store().save_decision(target)
        return {"ok": True, "decision": target}


decision_engine = CentralDecisionEngine()

"""AI Agent Router managing selective routing, availability, and API cost monitoring."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any, Dict, List

from app.ai_agents.agents import (
    ClaudeMarketStructureAgent,
    DeepSeekVerificationAgent,
    GeminiFundamentalAgent,
    GPTCentralDecisionAgent,
    GroqFastAnalysisAgent,
)
from app.ai_agents.providers import AIProviderClient
from app.config.settings import get_settings
from app.database.store import get_store
from app.monitoring.telemetry import telemetry_hub


class AIRouter:
    """Routes analysis tasks selectively across the 5 AI agents."""

    def __init__(self) -> None:
        self.client = AIProviderClient()
        self.agent_fast = GroqFastAnalysisAgent(self.client)
        self.agent_structure = ClaudeMarketStructureAgent(self.client)
        self.agent_fundamental = GeminiFundamentalAgent(self.client)
        self.agent_verify = DeepSeekVerificationAgent(self.client)
        self.agent_central = GPTCentralDecisionAgent(self.client)

    def get_agent_availability(self) -> List[Dict[str, Any]]:
        s = get_settings()
        agents = [
            ("AGENT_01", "GPT CENTRAL DECISION AI", "openai", s.OPENAI_MODEL, bool(s.OPENAI_API_KEY)),
            ("AGENT_02", "CLAUDE MARKET STRUCTURE AI", "anthropic", s.ANTHROPIC_MODEL, bool(s.ANTHROPIC_API_KEY)),
            ("AGENT_03", "GEMINI FUNDAMENTAL AI", "gemini", s.GEMINI_MODEL, bool(s.GEMINI_API_KEY)),
            ("AGENT_04", "GROQ FAST ANALYSIS AI", "groq", s.GROQ_MODEL, bool(s.GROQ_API_KEY)),
            ("AGENT_05", "DEEPSEEK VERIFICATION AI", "deepseek", s.DEEPSEEK_MODEL, bool(s.DEEPSEEK_API_KEY)),
        ]
        return [
            {
                "agent_id": aid,
                "name": name,
                "provider": prov,
                "model": model,
                "configured": configured,
                "status": "ready" if configured else "unconfigured",
            }
            for aid, name, prov, model, configured in agents
        ]

    def get_cost_summary(self) -> Dict[str, Any]:
        logs = get_store().get_ai_logs(limit=200)
        total_cost = sum(float(x.get("estimated_cost_usd", 0.0) or 0.0) for x in logs)
        by_provider: Dict[str, float] = {}
        for x in logs:
            p = x.get("provider", "unknown")
            by_provider[p] = round(by_provider.get(p, 0.0) + float(x.get("estimated_cost_usd", 0.0) or 0.0), 6)
        return {
            "total_estimated_cost_usd": round(total_cost, 6),
            "calls_recorded": len(logs),
            "by_provider": by_provider,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }

    async def run_selective_pipeline(self, symbol: str, market_context: Dict[str, Any]) -> Dict[str, Any]:
        """Selectively invoke agents: fast screen first, escalate only when warranted."""
        await telemetry_hub.update_stage("agent_availability", "active", f"Checking AI agents for {symbol}")
        await telemetry_hub.update_stage("ai_analysis", "active", f"Agent 04 screening {symbol}")

        fast_report = await self.agent_fast.analyze(symbol, market_context)
        fast_parsed = fast_report.get("parsed", {})
        should_escalate = bool(fast_parsed.get("should_escalate", False))

        # If fast agent is unavailable, fall back to quantitative condition check before escalating
        if fast_report.get("status") != "completed":
            regime = (market_context.get("condition") or {}).get("regime", "unknown")
            should_escalate = regime in {"trending_up", "trending_down"}

        if not should_escalate:
            await telemetry_hub.update_stage(
                "ai_analysis",
                "idle",
                f"Fast screen skipped deep escalation for {symbol}",
                {"symbol": symbol, "escalated": False},
            )
            return {
                "symbol": symbol,
                "escalated": False,
                "reports": {"fast": fast_report},
                "central": {
                    "parsed": {"action": "NO_TRADE", "summary": "Preliminary screening did not warrant full multi-agent escalation."},
                    "status": "skipped",
                },
            }

        await telemetry_hub.update_stage("ai_analysis", "active", f"Running Structure & Fundamental agents on {symbol}")
        structure_report, fundamental_report = await asyncio.gather(
            self.agent_structure.analyze(symbol, market_context),
            self.agent_fundamental.analyze(symbol, {"symbol": symbol, "news": market_context.get("news", [])}),
        )

        verify_context = {
            "symbol": symbol,
            "condition": market_context.get("condition"),
            "fast_report": fast_report.get("parsed"),
            "structure_report": structure_report.get("parsed"),
            "fundamental_report": fundamental_report.get("parsed"),
        }
        verify_report = await self.agent_verify.analyze(symbol, verify_context)

        central_context = {
            **verify_context,
            "verification_report": verify_report.get("parsed"),
            "ticker": market_context.get("ticker"),
        }
        central_report = await self.agent_central.analyze(symbol, central_context)

        await telemetry_hub.update_stage(
            "ai_analysis",
            "completed",
            f"Multi-agent synthesis completed for {symbol}",
            {"symbol": symbol, "escalated": True},
        )
        return {
            "symbol": symbol,
            "escalated": True,
            "reports": {
                "fast": fast_report,
                "structure": structure_report,
                "fundamental": fundamental_report,
                "verification": verify_report,
            },
            "central": central_report,
        }


ai_router = AIRouter()

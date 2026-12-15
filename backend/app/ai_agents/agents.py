"""Five independent specialized AI agents for SLG Autonomous AI Trading Network."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any, Dict, List

from app.ai_agents.providers import AIProviderClient, ProviderResponse
from app.database.store import get_store


def _extract_json(text: str) -> Dict[str, Any]:
    """Parse JSON from model output even if wrapped in markdown fences."""
    if not text:
        return {}
    cleaned = text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1)
    else:
        brace_match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if brace_match:
            cleaned = brace_match.group(0)
    try:
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


class BaseTradingAgent:
    agent_id: str
    agent_name: str
    primary_provider: str
    fallback_providers: List[str]
    system_prompt: str

    def __init__(self, client: AIProviderClient) -> None:
        self.client = client

    async def analyze(self, symbol: str, context: Dict[str, Any]) -> Dict[str, Any]:
        user_prompt = (
            f"Analyze {symbol} using ONLY the verified market and news data below. "
            f"Return valid JSON only. Never treat AI confidence as guaranteed profit probability.\n\n"
            f"{json.dumps(context, default=str)}"
        )
        providers_to_try = [self.primary_provider] + list(self.fallback_providers)
        response: ProviderResponse | None = None
        used_fallback = False

        for idx, prov in enumerate(providers_to_try):
            res = await self.client.call(prov, self.system_prompt, user_prompt)
            if res.ok:
                response = res
                used_fallback = idx > 0
                break
            response = res

        parsed = _extract_json(response.content) if (response and response.ok) else {}
        record = {
            "agent_id": self.agent_id,
            "agent_name": self.agent_name,
            "provider": response.provider if response else self.primary_provider,
            "model": response.model if response else "",
            "used_fallback": used_fallback,
            "symbol": symbol,
            "status": "completed" if (response and response.ok) else "unavailable",
            "latency_ms": response.latency_ms if response else 0.0,
            "estimated_cost_usd": response.estimated_cost_usd if response else 0.0,
            "error": None if (response and response.ok) else (response.error if response else "No provider available"),
            "parsed": parsed,
            "summary": parsed.get("summary") or (response.content[:300] if response and response.content else "Agent unavailable"),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        get_store().log_ai_analysis(record)
        return record


class GroqFastAnalysisAgent(BaseTradingAgent):
    agent_id = "AGENT_04"
    agent_name = "GROQ FAST ANALYSIS AI"
    primary_provider = "groq"
    fallback_providers = ["gemini", "openai"]
    system_prompt = (
        "You are AGENT 04 — GROQ FAST ANALYSIS AI. Perform rapid signal processing, "
        "market condition classification, and preliminary setup screening. "
        "Output JSON with keys: market_condition, setup_detected (bool), bias (bullish|bearish|neutral), "
        "urgency (low|medium|high), should_escalate (bool), summary."
    )


class ClaudeMarketStructureAgent(BaseTradingAgent):
    agent_id = "AGENT_02"
    agent_name = "CLAUDE MARKET STRUCTURE AI"
    primary_provider = "anthropic"
    fallback_providers = ["openai", "deepseek"]
    system_prompt = (
        "You are AGENT 02 — CLAUDE MARKET STRUCTURE AI. Perform institutional SMC/ICT analysis: "
        "BOS, CHoCH, liquidity sweeps, Fair Value Gaps (FVG), Order Blocks, Support & Resistance, "
        "multi-timeframe alignment, and breakout/retest structure. "
        "Output JSON with keys: structure_bias (bullish|bearish|neutral), bos_choch, liquidity_notes, "
        "key_levels (object with support, resistance, entry_zone, invalidation), suggested_sl, suggested_tp, "
        "timeframe, clarity_score (0-100), summary."
    )


class GeminiFundamentalAgent(BaseTradingAgent):
    agent_id = "AGENT_03"
    agent_name = "GEMINI FUNDAMENTAL AI"
    primary_provider = "gemini"
    fallback_providers = ["openai", "anthropic"]
    system_prompt = (
        "You are AGENT 03 — GEMINI FUNDAMENTAL AI. Analyze global financial news, Federal Reserve policy, "
        "interest rates, USD & DXY drivers, Crude Oil & OPEC, Gold fundamentals, economic events, and geopolitics. "
        "Output JSON with keys: macro_bias (bullish|bearish|neutral), event_risk (low|medium|high|extreme), "
        "key_drivers (array), caution_flags (array), summary."
    )


class DeepSeekVerificationAgent(BaseTradingAgent):
    agent_id = "AGENT_05"
    agent_name = "DEEPSEEK VERIFICATION AI"
    primary_provider = "deepseek"
    fallback_providers = ["anthropic", "openai"]
    system_prompt = (
        "You are AGENT 05 — DEEPSEEK VERIFICATION AI. Independently verify proposed setups, "
        "detect contradictory analysis between technicals and fundamentals, identify weak setups, "
        "issue risk warnings, and provide an alternative market interpretation. "
        "Output JSON with keys: verification_status (confirmed|contested|weak_setup), contradictions (array), "
        "risk_warnings (array), alternative_view, summary."
    )


class GPTCentralDecisionAgent(BaseTradingAgent):
    agent_id = "AGENT_01"
    agent_name = "GPT CENTRAL DECISION AI"
    primary_provider = "openai"
    fallback_providers = ["anthropic", "gemini"]
    system_prompt = (
        "You are AGENT 01 — GPT CENTRAL DECISION AI. Coordinate and synthesize independent reports from "
        "Market Structure, Fundamental, Fast Screening, and Verification agents. "
        "If market conditions are unclear or agents strongly disagree, you MUST return NO_TRADE. "
        "Output JSON with keys: action (BUY|SELL|NO_TRADE), entry_price (number or null), "
        "stop_loss (number or null), take_profit (number or null), strategy, timeframe, "
        "agreement_summary, supporting_evidence (array), risk_assessment, summary."
    )

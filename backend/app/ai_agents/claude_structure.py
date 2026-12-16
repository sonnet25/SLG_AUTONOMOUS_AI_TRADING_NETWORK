import json
import time
from typing import Any
import httpx

from app.ai_agents.base import BaseAIAgent
from app.config.settings import get_settings


class ClaudeStructureAgent(BaseAIAgent):
    provider_name = "anthropic"
    role_name = "Institutional Market Structure Analyst (SMC/ICT)"

    def __init__(self) -> None:
        super().__init__(max_rpm=15, cache_ttl_seconds=120)
        self.settings = get_settings()

    def is_configured(self) -> bool:
        return bool(self.settings.ANTHROPIC_API_KEY)

    async def analyze(self, task_payload: dict[str, Any]) -> dict[str, Any]:
        if not self.is_available():
            return {"provider": self.provider_name, "unavailable": True, "status": self.status}

        key = self._cache_key(task_payload)
        cached = self._get_cached(key)
        if cached:
            return cached

        system_prompt = (
            "You are Anthropic Claude, Institutional Market Structure Analyst (SMC & ICT). "
            "Analyze BSL/SSL liquidity sweeps, BOS, CHoCH, MSS, displacement, FVGs, Order Blocks, "
            "Breaker Blocks, Premium/Discount zones, and inducement across D1/H4/H1/M15/M5. "
            "Output strictly valid JSON with keys: structural_bias (BULLISH|BEARISH|NEUTRAL), "
            "liquidity_assessment, smc_confluences (list), key_levels (dict), invalidation_level (number|null), "
            "confidence (0-100), summary."
        )
        t0 = time.monotonic()
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    "https://api.anthropic.com/v1/messages",
                    headers={
                        "x-api-key": self.settings.ANTHROPIC_API_KEY,
                        "anthropic-version": "2026-10-21",
                        "content-type": "application/json",
                    },
                    json={
                        "model": self.settings.ANTHROPIC_MODEL,
                        "max_tokens": 1024,
                        "system": system_prompt,
                        "messages": [
                            {"role": "user", "content": json.dumps(task_payload, default=str)}
                        ],
                    },
                )
            latency = int((time.monotonic() - t0) * 1000)
            if resp.status_code == 429:
                self._record_failure("Rate limited (429)", rate_limited=True)
                return {"provider": self.provider_name, "unavailable": True, "status": self.status}
            resp.raise_for_status()
            blocks = resp.json().get("content", [])
            text = "\n".join(b.get("text", "") for b in blocks if b.get("type") == "text")
            parsed = self.parse_json_response(text)
            parsed["provider"] = self.provider_name
            parsed["model"] = self.settings.ANTHROPIC_MODEL
            parsed["latency_ms"] = latency
            self._record_success(latency)
            self._set_cached(key, parsed)
            return parsed
        except Exception as exc:
            self._record_failure(str(exc))
            return {"provider": self.provider_name, "error": str(exc), "unavailable": True}

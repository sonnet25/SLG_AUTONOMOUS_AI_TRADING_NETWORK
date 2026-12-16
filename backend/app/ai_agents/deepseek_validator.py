import json
import time
from typing import Any
import httpx

from app.ai_agents.base import BaseAIAgent
from app.config.settings import get_settings


class DeepSeekValidatorAgent(BaseAIAgent):
    provider_name = "deepseek"
    role_name = "Independent Strategy Validation Analyst"

    def __init__(self) -> None:
        super().__init__(max_rpm=20, cache_ttl_seconds=90)
        self.settings = get_settings()

    def is_configured(self) -> bool:
        return bool(self.settings.DEEPSEEK_API_KEY)

    async def analyze(self, task_payload: dict[str, Any]) -> dict[str, Any]:
        if not self.is_available():
            return {"provider": self.provider_name, "unavailable": True, "status": self.status}

        key = self._cache_key(task_payload)
        cached = self._get_cached(key)
        if cached:
            return cached

        system_prompt = (
            "You are DeepSeek, Independent Strategy Validation & Adversarial Analyst. "
            "Critically challenge the proposed intraday setup: detect false breakouts, liquidity traps, "
            "weak confirmation, conflicting timeframes, and invalidation flaws. "
            "Respond strictly as valid JSON with keys: verdict (APPROVE|CHALLENGE|REJECT), "
            "contradictory_evidence (list), false_breakout_risk (LOW|MEDIUM|HIGH), "
            "alternative_scenario, invalidation_conditions, validation_summary."
        )
        t0 = time.monotonic()
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    "https://api.deepseek.com/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self.settings.DEEPSEEK_API_KEY}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": self.settings.DEEPSEEK_MODEL,
                        "response_format": {"type": "json_object"},
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": json.dumps(task_payload, default=str)},
                        ],
                    },
                )
            latency = int((time.monotonic() - t0) * 1000)
            if resp.status_code == 429:
                self._record_failure("Rate limited (429)", rate_limited=True)
                return {"provider": self.provider_name, "unavailable": True, "status": self.status}
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
            parsed = self.parse_json_response(content)
            parsed["provider"] = self.provider_name
            parsed["model"] = self.settings.DEEPSEEK_MODEL
            parsed["latency_ms"] = latency
            self._record_success(latency)
            self._set_cached(key, parsed)
            return parsed
        except Exception as exc:
            self._record_failure(str(exc))
            return {"provider": self.provider_name, "error": str(exc), "unavailable": True}

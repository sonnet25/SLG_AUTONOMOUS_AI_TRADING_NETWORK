import json
import time
from typing import Any
import httpx

from app.ai_agents.base import BaseAIAgent
from app.config.settings import get_settings


class GroqScannerAgent(BaseAIAgent):
    provider_name = "groq"
    role_name = "Rapid Market Intelligence Analyst"

    def __init__(self) -> None:
        super().__init__(max_rpm=25, cache_ttl_seconds=45)
        self.settings = get_settings()

    def is_configured(self) -> bool:
        return bool(self.settings.GROQ_API_KEY)

    async def analyze(self, task_payload: dict[str, Any]) -> dict[str, Any]:
        if not self.is_available():
            return {"provider": self.provider_name, "unavailable": True, "status": self.status}

        key = self._cache_key(task_payload)
        cached = self._get_cached(key)
        if cached:
            return cached

        system_prompt = (
            "You are Groq Rapid Market Intelligence Analyst. Perform fast intraday momentum, "
            "volatility regime, session timing, and spread quality screening. "
            "Respond strictly as valid JSON with keys: momentum_direction (BULLISH|BEARISH|NEUTRAL), "
            "volatility_state, candidate_setup (bool), setup_urgency (HIGH|MEDIUM|LOW), "
            "recommended_strategies (list), summary."
        )
        t0 = time.monotonic()
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self.settings.GROQ_API_KEY}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": self.settings.GROQ_MODEL,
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
            parsed["model"] = self.settings.GROQ_MODEL
            parsed["latency_ms"] = latency
            self._record_success(latency)
            self._set_cached(key, parsed)
            return parsed
        except Exception as exc:
            self._record_failure(str(exc))
            return {"provider": self.provider_name, "error": str(exc), "unavailable": True}

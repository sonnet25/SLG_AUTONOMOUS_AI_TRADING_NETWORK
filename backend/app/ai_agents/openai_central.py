import json
import time
from typing import Any
import httpx

from app.ai_agents.base import BaseAIAgent
from app.config.settings import get_settings


class OpenAICentralAgent(BaseAIAgent):
    provider_name = "openai"
    role_name = "Central Intelligence"

    def __init__(self) -> None:
        super().__init__(max_rpm=20, cache_ttl_seconds=60)
        self.settings = get_settings()

    def is_configured(self) -> bool:
        return bool(self.settings.OPENAI_API_KEY)

    async def analyze(self, task_payload: dict[str, Any]) -> dict[str, Any]:
        if not self.is_available():
            return {"provider": self.provider_name, "unavailable": True, "status": self.status}

        key = self._cache_key(task_payload)
        cached = self._get_cached(key)
        if cached:
            return cached

        system_prompt = (
            "You are the Central Intelligence Coordinator of SLG Autonomous AI Trading Network. "
            "Evaluate all analyst findings, technical evidence, macro context, and validation critiques. "
            "Specialize strictly in INTRADAY trading (no overnight holding). "
            "If evidence is weak or contradictory, return action='NO_TRADE'. "
            "Respond strictly as valid JSON with keys: action (BUY|SELL|NO_TRADE), selected_strategy, "
            "entry_price (number|null), stop_loss (number|null), take_profit (number|null), "
            "analytical_confidence (0-100), technical_explanation, fundamental_explanation, "
            "liquidity_confirmation, market_structure_confirmation, invalidating_conditions, "
            "expected_holding_period, reasoning_summary."
        )
        t0 = time.monotonic()
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self.settings.OPENAI_API_KEY}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": self.settings.OPENAI_MODEL,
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
            parsed["model"] = self.settings.OPENAI_MODEL
            parsed["latency_ms"] = latency
            self._record_success(latency)
            self._set_cached(key, parsed)
            return parsed
        except Exception as exc:
            self._record_failure(str(exc))
            return {"provider": self.provider_name, "error": str(exc), "unavailable": True}

    async def raw_json_call(self, system_prompt: str, payload: dict[str, Any]) -> dict[str, Any]:
        if not self.is_available():
            return {"provider": self.provider_name, "unavailable": True, "status": self.status}
        t0 = time.monotonic()
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self.settings.OPENAI_API_KEY}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": self.settings.OPENAI_MODEL,
                        "response_format": {"type": "json_object"},
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": json.dumps(payload, default=str)},
                        ],
                    },
                )
            latency = int((time.monotonic() - t0) * 1000)
            if resp.status_code == 429:
                self._record_failure("Rate limited (429)", rate_limited=True)
                return {"provider": self.provider_name, "unavailable": True}
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
            parsed = self.parse_json_response(content)
            self._record_success(latency)
            return parsed
        except Exception as exc:
            self._record_failure(str(exc))
            return {"provider": self.provider_name, "error": str(exc), "unavailable": True}

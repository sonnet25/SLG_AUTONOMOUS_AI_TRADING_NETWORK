import json
import time
from typing import Any
import httpx

from app.ai_agents.base import BaseAIAgent
from app.config.settings import get_settings


class GeminiMacroAgent(BaseAIAgent):
    provider_name = "gemini"
    role_name = "Fundamental & Macro Analyst"

    def __init__(self) -> None:
        super().__init__(max_rpm=15, cache_ttl_seconds=180)
        self.settings = get_settings()

    def is_configured(self) -> bool:
        return bool(self.settings.GEMINI_API_KEY)

    async def analyze(self, task_payload: dict[str, Any]) -> dict[str, Any]:
        if not self.is_available():
            return {"provider": self.provider_name, "unavailable": True, "status": self.status}

        key = self._cache_key(task_payload)
        cached = self._get_cached(key)
        if cached:
            return cached

        prompt = (
            "You are Google Gemini, Global Macro & Fundamental Analyst. Evaluate Fed policy, inflation, "
            "employment, interest rates, DXY/USD, OPEC crude-oil dynamics, geopolitical risks, and "
            "news-driven intraday volatility for the requested instrument. "
            "Respond strictly as valid JSON with keys: macro_bias (BULLISH|BEARISH|NEUTRAL), "
            "usd_dxy_impact, event_volatility_risk (LOW|MODERATE|HIGH|EXTREME), "
            "fundamental_drivers (list), caution_window_active (bool), summary.\n\n"
            f"DATA:\n{json.dumps(task_payload, default=str)}"
        )
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.settings.GEMINI_MODEL}:generateContent"
        )
        t0 = time.monotonic()
        try:
            async with httpx.AsyncClient(timeout=25.0) as client:
                resp = await client.post(
                    url,
                    params={"key": self.settings.GEMINI_API_KEY},
                    json={
                        "contents": [{"parts": [{"text": prompt}]}],
                        "generationConfig": {"responseMimeType": "application/json"},
                    },
                )
            latency = int((time.monotonic() - t0) * 1000)
            if resp.status_code == 429:
                self._record_failure("Rate limited (429)", rate_limited=True)
                return {"provider": self.provider_name, "unavailable": True, "status": self.status}
            resp.raise_for_status()
            candidates = resp.json().get("candidates", [])
            text = ""
            if candidates:
                parts = (candidates[0].get("content") or {}).get("parts", [])
                text = "\n".join(p.get("text", "") for p in parts)
            parsed = self.parse_json_response(text)
            parsed["provider"] = self.provider_name
            parsed["model"] = self.settings.GEMINI_MODEL
            parsed["latency_ms"] = latency
            self._record_success(latency)
            self._set_cached(key, parsed)
            return parsed
        except Exception as exc:
            self._record_failure(str(exc))
            return {"provider": self.provider_name, "error": str(exc), "unavailable": True}

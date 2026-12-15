"""Async HTTP clients for OpenAI, Anthropic Claude, Google Gemini, Groq, and DeepSeek."""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import Any, Dict, Optional
import httpx

from app.config.settings import get_settings
from app.monitoring.telemetry import telemetry_hub


@dataclass
class ProviderResponse:
    ok: bool
    provider: str
    model: str
    content: str = ""
    latency_ms: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_cost_usd: float = 0.0
    error: Optional[str] = None


# Approximate per-1M token pricing for cost monitoring (USD)
COST_PER_1M_TOKENS: Dict[str, tuple[float, float]] = {
    "openai": (2.50, 10.00),
    "anthropic": (3.00, 15.00),
    "gemini": (0.10, 0.40),
    "groq": (0.59, 0.79),
    "deepseek": (0.14, 0.28),
}


def _estimate_cost(provider: str, in_tok: int, out_tok: int) -> float:
    in_rate, out_rate = COST_PER_1M_TOKENS.get(provider, (1.0, 2.0))
    return round((in_tok / 1_000_000.0) * in_rate + (out_tok / 1_000_000.0) * out_rate, 6)


class AIProviderClient:
    """Unified async caller with timeout, retries, and cost/availability tracking."""

    def __init__(self, timeout_seconds: float = 25.0, max_retries: int = 2) -> None:
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries

    async def call(self, provider: str, system_prompt: str, user_prompt: str, temperature: float = 0.1) -> ProviderResponse:
        settings = get_settings()
        model_map = {
            "openai": (settings.OPENAI_API_KEY, settings.OPENAI_MODEL),
            "anthropic": (settings.ANTHROPIC_API_KEY, settings.ANTHROPIC_MODEL),
            "gemini": (settings.GEMINI_API_KEY, settings.GEMINI_MODEL),
            "groq": (settings.GROQ_API_KEY, settings.GROQ_MODEL),
            "deepseek": (settings.DEEPSEEK_API_KEY, settings.DEEPSEEK_MODEL),
        }
        api_key, model = model_map.get(provider, ("", ""))
        if not api_key:
            await telemetry_hub.update_api_status(f"ai_{provider}", "unconfigured", None, "API key missing")
            return ProviderResponse(ok=False, provider=provider, model=model, error=f"{provider} API key not configured")

        last_error = ""
        for attempt in range(self.max_retries + 1):
            t0 = time.perf_counter()
            try:
                resp = await self._dispatch(provider, api_key, model, system_prompt, user_prompt, temperature)
                resp.latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                if resp.ok:
                    resp.estimated_cost_usd = _estimate_cost(provider, resp.input_tokens, resp.output_tokens)
                    await telemetry_hub.update_api_status(f"ai_{provider}", "connected", resp.latency_ms, model)
                    return resp
                last_error = resp.error or "Unknown provider error"
            except Exception as exc:
                last_error = str(exc)
            if attempt < self.max_retries:
                await asyncio.sleep(0.8 * (2 ** attempt))

        await telemetry_hub.update_api_status(f"ai_{provider}", "error", None, last_error)
        return ProviderResponse(ok=False, provider=provider, model=model, error=last_error)

    async def _dispatch(
        self,
        provider: str,
        api_key: str,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
    ) -> ProviderResponse:
        if provider in {"openai", "groq", "deepseek"}:
            endpoint_map = {
                "openai": "https://api.openai.com/v1/chat/completions",
                "groq": "https://api.groq.com/openai/v1/chat/completions",
                "deepseek": "https://api.deepseek.com/v1/chat/completions",
            }
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                r = await client.post(
                    endpoint_map[provider],
                    headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                    json={
                        "model": model,
                        "temperature": temperature,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                    },
                )
            if r.status_code != 200:
                return ProviderResponse(ok=False, provider=provider, model=model, error=f"HTTP {r.status_code}: {r.text[:200]}")
            data = r.json()
            text = data["choices"][0]["message"]["content"]
            usage = data.get("usage", {})
            return ProviderResponse(
                ok=True,
                provider=provider,
                model=model,
                content=text,
                input_tokens=int(usage.get("prompt_tokens", 0) or 0),
                output_tokens=int(usage.get("completion_tokens", 0) or 0),
            )

        if provider == "anthropic":
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                r = await client.post(
                    "https://api.anthropic.com/v1/messages",
                    headers={
                        "x-api-key": api_key,
                        "anthropic-version": "2023-06-01",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": model,
                        "max_tokens": 1200,
                        "temperature": temperature,
                        "system": system_prompt,
                        "messages": [{"role": "user", "content": user_prompt}],
                    },
                )
            if r.status_code != 200:
                return ProviderResponse(ok=False, provider=provider, model=model, error=f"HTTP {r.status_code}: {r.text[:200]}")
            data = r.json()
            blocks = data.get("content", [])
            text = "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
            usage = data.get("usage", {})
            return ProviderResponse(
                ok=True,
                provider=provider,
                model=model,
                content=text,
                input_tokens=int(usage.get("input_tokens", 0) or 0),
                output_tokens=int(usage.get("output_tokens", 0) or 0),
            )

        if provider == "gemini":
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                r = await client.post(
                    url,
                    params={"key": api_key},
                    headers={"Content-Type": "application/json"},
                    json={
                        "systemInstruction": {"parts": [{"text": system_prompt}]},
                        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                        "generationConfig": {"temperature": temperature, "maxOutputTokens": 1200},
                    },
                )
            if r.status_code != 200:
                return ProviderResponse(ok=False, provider=provider, model=model, error=f"HTTP {r.status_code}: {r.text[:200]}")
            data = r.json()
            candidates = data.get("candidates", [])
            parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
            text = "".join(p.get("text", "") for p in parts)
            usage = data.get("usageMetadata", {})
            return ProviderResponse(
                ok=True,
                provider=provider,
                model=model,
                content=text,
                input_tokens=int(usage.get("promptTokenCount", 0) or 0),
                output_tokens=int(usage.get("candidatesTokenCount", 0) or 0),
            )

        return ProviderResponse(ok=False, provider=provider, model=model, error=f"Unsupported provider: {provider}")

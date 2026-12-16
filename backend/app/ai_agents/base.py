import hashlib
import json
import time
from collections import deque
from typing import Any

from app.monitoring.health_monitor import health_monitor


class BaseAIAgent:
    provider_name: str = "base"
    role_name: str = "Analyst"

    def __init__(self, max_rpm: int = 20, cache_ttl_seconds: int = 90) -> None:
        self.max_rpm = max_rpm
        self.cache_ttl_seconds = cache_ttl_seconds
        self._call_timestamps: deque[float] = deque()
        self._cache: dict[str, tuple[float, dict[str, Any]]] = {}
        self.cooldown_until: float = 0.0
        self.last_latency_ms: int | None = None
        self.status: str = "INIT"

    def is_configured(self) -> bool:
        return False

    def is_available(self) -> bool:
        if not self.is_configured():
            self.status = "UNCONFIGURED"
            return False
        now = time.time()
        if now < self.cooldown_until:
            self.status = "RATE_LIMITED"
            return False
        while self._call_timestamps and (now - self._call_timestamps[0]) > 60:
            self._call_timestamps.popleft()
        if len(self._call_timestamps) >= self.max_rpm:
            self.status = "THROTTLED"
            return False
        return True

    def _cache_key(self, prompt_payload: dict[str, Any]) -> str:
        raw = json.dumps(prompt_payload, sort_keys=True, default=str)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def _get_cached(self, key: str) -> dict[str, Any] | None:
        entry = self._cache.get(key)
        if not entry:
            return None
        ts, data = entry
        if time.time() - ts <= self.cache_ttl_seconds:
            return data
        self._cache.pop(key, None)
        return None

    def _set_cached(self, key: str, data: dict[str, Any]) -> None:
        self._cache[key] = (time.time(), data)

    def _record_success(self, latency_ms: int) -> None:
        self._call_timestamps.append(time.time())
        self.last_latency_ms = latency_ms
        self.status = "ONLINE"
        health_monitor.update_status(f"ai_{self.provider_name}", "ONLINE", f"{latency_ms}ms")

    def _record_failure(self, err: str, rate_limited: bool = False) -> None:
        if rate_limited:
            self.cooldown_until = time.time() + 60
            self.status = "RATE_LIMITED"
        else:
            self.status = "DEGRADED"
        health_monitor.update_status(f"ai_{self.provider_name}", self.status, err[:160])

    @staticmethod
    def parse_json_response(text: str) -> dict[str, Any]:
        cleaned = text.strip()
        if cleaned.startswith("```"):
            lines = cleaned.splitlines()
            lines = [ln for ln in lines if not ln.strip().startswith("```")]
            cleaned = "\n".join(lines).strip()
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            start = cleaned.find("{")
            end = cleaned.rfind("}")
            if start != -1 and end != -1 and end > start:
                return json.loads(cleaned[start : end + 1])
            return {"raw_text": text, "parse_error": True}

    def operational_info(self) -> dict[str, Any]:
        if not self.is_configured():
            self.status = "UNCONFIGURED"
        elif self.status == "INIT":
            self.status = "READY"
        return {
            "provider": self.provider_name,
            "role": self.role_name,
            "configured": self.is_configured(),
            "available": self.is_available(),
            "status": self.status,
            "last_latency_ms": self.last_latency_ms,
        }

    async def analyze(self, task_payload: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError

"""cTrader Open API client for Forex, Gold (XAUUSD), and Crude Oil (WTI/USOIL)."""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
import httpx

from app.config.settings import get_settings
from app.market_data.models import Candle, TickerSnapshot
from app.monitoring.telemetry import telemetry_hub


class CTraderMarketClient:
    """Connects to cTrader Open API (Demo or Live) with OAuth token refresh."""

    DEMO_REST_BASE = "https://demo.ctraderapi.com"
    LIVE_REST_BASE = "https://live.ctraderapi.com"
    OAUTH_TOKEN_URL = "https://openapi.ctrader.com/apps/token"

    def __init__(self, timeout: float = 10.0) -> None:
        self.timeout = timeout

    def _base_url(self) -> str:
        env = get_settings().CTRADER_ENVIRONMENT
        return self.LIVE_REST_BASE if env == "live" else self.DEMO_REST_BASE

    async def refresh_access_token(self) -> Dict[str, Any]:
        settings = get_settings()
        if not (settings.CTRADER_CLIENT_ID and settings.CTRADER_CLIENT_SECRET and settings.CTRADER_REFRESH_TOKEN):
            return {"ok": False, "error": "cTrader OAuth credentials not configured"}
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.post(
                    self.OAUTH_TOKEN_URL,
                    params={
                        "grant_type": "refresh_token",
                        "refresh_token": settings.CTRADER_REFRESH_TOKEN,
                        "client_id": settings.CTRADER_CLIENT_ID,
                        "client_secret": settings.CTRADER_CLIENT_SECRET,
                    },
                )
            if resp.status_code != 200:
                return {"ok": False, "error": f"Token refresh HTTP {resp.status_code}"}
            return {"ok": True, "data": resp.json()}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    async def verify_account(self) -> Dict[str, Any]:
        settings = get_settings()
        if not (settings.CTRADER_ACCESS_TOKEN and settings.CTRADER_ACCOUNT_ID):
            await telemetry_hub.update_api_status("ctrader", "unconfigured", None, "Missing cTrader token or account ID")
            return {"connected": False, "environment": settings.CTRADER_ENVIRONMENT, "error": "Missing cTrader credentials"}
        t0 = time.perf_counter()
        url = f"{self._base_url()}/v2/accounts/{settings.CTRADER_ACCOUNT_ID}"
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.get(url, headers={"Authorization": f"Bearer {settings.CTRADER_ACCESS_TOKEN}"})
            latency_ms = (time.perf_counter() - t0) * 1000.0
            if resp.status_code == 200:
                data = resp.json()
                await telemetry_hub.update_api_status("ctrader", "connected", latency_ms, settings.CTRADER_ENVIRONMENT)
                return {"connected": True, "environment": settings.CTRADER_ENVIRONMENT, "account": data}
            await telemetry_hub.update_api_status("ctrader", "error", latency_ms, f"HTTP {resp.status_code}")
            return {"connected": False, "environment": settings.CTRADER_ENVIRONMENT, "error": f"HTTP {resp.status_code}"}
        except Exception as exc:
            latency_ms = (time.perf_counter() - t0) * 1000.0
            await telemetry_hub.update_api_status("ctrader", "error", latency_ms, str(exc))
            return {"connected": False, "environment": settings.CTRADER_ENVIRONMENT, "error": str(exc)}

    async def get_ticker(self, symbol: str, asset_class: str) -> TickerSnapshot:
        settings = get_settings()
        if not (settings.CTRADER_ACCESS_TOKEN and settings.CTRADER_ACCOUNT_ID):
            return TickerSnapshot(
                symbol=symbol,
                asset_class=asset_class,  # type: ignore[arg-type]
                source=f"ctrader:{settings.CTRADER_ENVIRONMENT}",
                data_status="unavailable",
                error="cTrader credentials not configured",
            )
        t0 = time.perf_counter()
        url = f"{self._base_url()}/v2/accounts/{settings.CTRADER_ACCOUNT_ID}/symbols/{symbol}/quote"
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.get(url, headers={"Authorization": f"Bearer {settings.CTRADER_ACCESS_TOKEN}"})
            latency_ms = (time.perf_counter() - t0) * 1000.0
            if resp.status_code != 200:
                await telemetry_hub.update_api_status("ctrader", "degraded", latency_ms, f"{symbol} HTTP {resp.status_code}")
                return TickerSnapshot(
                    symbol=symbol,
                    asset_class=asset_class,  # type: ignore[arg-type]
                    source=f"ctrader:{settings.CTRADER_ENVIRONMENT}",
                    data_status="unavailable",
                    error=f"cTrader HTTP {resp.status_code}",
                )
            data = resp.json()
            bid = float(data.get("bid", 0.0) or 0.0)
            ask = float(data.get("ask", 0.0) or 0.0)
            mid = (bid + ask) / 2.0 if (bid and ask) else None
            spread = round(ask - bid, 6) if (bid and ask) else None
            spread_bps = round(((ask - bid) / mid) * 10000.0, 2) if mid else None
            await telemetry_hub.update_api_status("ctrader", "connected", latency_ms, settings.CTRADER_ENVIRONMENT)
            return TickerSnapshot(
                symbol=symbol,
                asset_class=asset_class,  # type: ignore[arg-type]
                source=f"ctrader:{settings.CTRADER_ENVIRONMENT}",
                bid=bid,
                ask=ask,
                last=mid,
                spread=spread,
                spread_bps=spread_bps,
                data_status="live",
            )
        except Exception as exc:
            latency_ms = (time.perf_counter() - t0) * 1000.0
            await telemetry_hub.update_api_status("ctrader", "error", latency_ms, str(exc))
            return TickerSnapshot(
                symbol=symbol,
                asset_class=asset_class,  # type: ignore[arg-type]
                source=f"ctrader:{settings.CTRADER_ENVIRONMENT}",
                data_status="unavailable",
                error=str(exc),
            )

    async def get_candles(self, symbol: str, timeframe: str = "M15", limit: int = 100) -> Tuple[List[Candle], str]:
        settings = get_settings()
        if not (settings.CTRADER_ACCESS_TOKEN and settings.CTRADER_ACCOUNT_ID):
            return [], "cTrader credentials not configured"
        url = f"{self._base_url()}/v2/accounts/{settings.CTRADER_ACCOUNT_ID}/symbols/{symbol}/trendbars"
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.get(
                    url,
                    params={"period": timeframe, "count": limit},
                    headers={"Authorization": f"Bearer {settings.CTRADER_ACCESS_TOKEN}"},
                )
            if resp.status_code != 200:
                return [], f"HTTP {resp.status_code}"
            rows = resp.json().get("data", [])
            candles = [
                Candle(
                    timestamp=datetime.fromtimestamp(int(r["timestamp"]) / 1000.0, tz=timezone.utc),
                    open=float(r["open"]),
                    high=float(r["high"]),
                    low=float(r["low"]),
                    close=float(r["close"]),
                    volume=float(r.get("volume", 0.0) or 0.0),
                )
                for r in rows
            ]
            return candles, ""
        except Exception as exc:
            return [], str(exc)

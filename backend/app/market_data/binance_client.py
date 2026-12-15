"""Binance REST client for live/testnet cryptocurrency market data."""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import List, Tuple
import httpx

from app.config.settings import get_settings
from app.market_data.models import Candle, TickerSnapshot
from app.monitoring.telemetry import telemetry_hub


class BinanceMarketClient:
    """Fetches real market prices, orderbook spread, and OHLC candles from Binance."""

    def __init__(self, timeout: float = 10.0) -> None:
        self.timeout = timeout

    def _base_url(self) -> str:
        return get_settings().effective_binance_base_url

    async def get_ticker(self, symbol: str) -> TickerSnapshot:
        url = f"{self._base_url()}/api/v3/ticker/bookTicker"
        stats_url = f"{self._base_url()}/api/v3/ticker/24hr"
        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                book_resp, stats_resp = await client.get(url, params={"symbol": symbol}), await client.get(
                    stats_url, params={"symbol": symbol}
                )
            latency_ms = (time.perf_counter() - t0) * 1000.0
            if book_resp.status_code != 200:
                await telemetry_hub.update_api_status("binance_market", "degraded", latency_ms, f"HTTP {book_resp.status_code}")
                return TickerSnapshot(
                    symbol=symbol,
                    asset_class="crypto",
                    source=f"binance:{get_settings().BINANCE_ENVIRONMENT}",
                    data_status="unavailable",
                    error=f"Binance HTTP {book_resp.status_code}",
                )
            book = book_resp.json()
            bid = float(book["bidPrice"])
            ask = float(book["askPrice"])
            mid = (bid + ask) / 2.0 if (bid and ask) else None
            spread = round(ask - bid, 8) if (bid and ask) else None
            spread_bps = round(((ask - bid) / mid) * 10000.0, 2) if mid else None
            vol_24h = None
            last_price = mid
            if stats_resp.status_code == 200:
                st = stats_resp.json()
                vol_24h = float(st.get("volume", 0.0) or 0.0)
                last_price = float(st.get("lastPrice", mid or 0.0) or 0.0)

            await telemetry_hub.update_api_status("binance_market", "connected", latency_ms, get_settings().BINANCE_ENVIRONMENT)
            return TickerSnapshot(
                symbol=symbol,
                asset_class="crypto",
                source=f"binance:{get_settings().BINANCE_ENVIRONMENT}",
                bid=bid,
                ask=ask,
                last=last_price,
                spread=spread,
                spread_bps=spread_bps,
                volume_24h=vol_24h,
                data_status="live",
            )
        except Exception as exc:
            latency_ms = (time.perf_counter() - t0) * 1000.0
            await telemetry_hub.update_api_status("binance_market", "error", latency_ms, str(exc))
            return TickerSnapshot(
                symbol=symbol,
                asset_class="crypto",
                source=f"binance:{get_settings().BINANCE_ENVIRONMENT}",
                data_status="unavailable",
                error=str(exc),
            )

    async def get_candles(self, symbol: str, interval: str = "15m", limit: int = 100) -> Tuple[List[Candle], str]:
        url = f"{self._base_url()}/api/v3/klines"
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.get(url, params={"symbol": symbol, "interval": interval, "limit": limit})
            if resp.status_code != 200:
                return [], f"HTTP {resp.status_code}"
            rows = resp.json()
            candles = [
                Candle(
                    timestamp=datetime.fromtimestamp(int(r[0]) / 1000.0, tz=timezone.utc),
                    open=float(r[1]),
                    high=float(r[2]),
                    low=float(r[3]),
                    close=float(r[4]),
                    volume=float(r[5]),
                )
                for r in rows
            ]
            return candles, ""
        except Exception as exc:
            return [], str(exc)

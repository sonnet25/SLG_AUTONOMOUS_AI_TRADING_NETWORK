"""Unified Market Data Network coordinating Binance, cTrader, NewsAPI, and quality checks."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Dict, List

from app.market_data.binance_client import BinanceMarketClient
from app.market_data.ctrader_client import CTraderMarketClient
from app.market_data.indicators import classify_market_condition
from app.market_data.models import MarketBundle, NewsItem, TickerSnapshot
from app.market_data.news_client import NewsAPIClient
from app.monitoring.telemetry import telemetry_hub


WATCHLIST: List[Dict[str, str]] = [
    {"symbol": "EURUSD", "asset_class": "forex", "provider": "ctrader"},
    {"symbol": "GBPUSD", "asset_class": "forex", "provider": "ctrader"},
    {"symbol": "XAUUSD", "asset_class": "gold", "provider": "ctrader"},
    {"symbol": "USOIL", "asset_class": "oil", "provider": "ctrader"},
    {"symbol": "BTCUSDT", "asset_class": "crypto", "provider": "binance"},
    {"symbol": "ETHUSDT", "asset_class": "crypto", "provider": "binance"},
]


class MarketDataService:
    """Collects real market data, verifies quality/freshness, and never fabricates prices."""

    def __init__(self) -> None:
        self.binance = BinanceMarketClient()
        self.ctrader = CTraderMarketClient()
        self.news_client = NewsAPIClient()
        self.latest_bundles: Dict[str, MarketBundle] = {}
        self.latest_news: List[NewsItem] = []
        self.last_scan_at: str | None = None

    async def collect_symbol(self, symbol: str, asset_class: str, provider: str) -> MarketBundle:
        if provider == "binance":
            ticker = await self.binance.get_ticker(symbol)
            c15, _ = await self.binance.get_candles(symbol, "15m", 100)
            c1h, _ = await self.binance.get_candles(symbol, "1h", 100)
            candles_by_tf = {"15m": c15, "1h": c1h}
        else:
            ticker = await self.ctrader.get_ticker(symbol, asset_class)
            c15, _ = await self.ctrader.get_candles(symbol, "M15", 100)
            c1h, _ = await self.ctrader.get_candles(symbol, "H1", 100)
            candles_by_tf = {"15m": c15, "1h": c1h}

        primary_candles = candles_by_tf.get("15m") or candles_by_tf.get("1h") or []
        condition = classify_market_condition(symbol, "15m", primary_candles, ticker)
        bundle = MarketBundle(
            symbol=symbol,
            asset_class=asset_class,
            ticker=ticker,
            candles_by_tf=candles_by_tf,
            condition=condition,
            news=self.latest_news[:5],
        )
        self.latest_bundles[symbol] = bundle
        return bundle

    async def scan_all_markets(self) -> Dict[str, MarketBundle]:
        await telemetry_hub.update_stage("market_data_collection", "active", "Scanning Forex, Gold, Oil, and Crypto feeds")
        self.latest_news = await self.news_client.fetch_market_news(limit=10)
        tasks = [
            self.collect_symbol(item["symbol"], item["asset_class"], item["provider"])
            for item in WATCHLIST
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        live_count = 0
        for res in results:
            if isinstance(res, MarketBundle) and res.ticker.data_status == "live":
                live_count += 1
        self.last_scan_at = datetime.now(timezone.utc).isoformat()
        status = "active" if live_count > 0 else "degraded"
        await telemetry_hub.update_stage(
            "market_data_collection",
            status,
            f"Scan complete: {live_count}/{len(WATCHLIST)} live feeds",
            {"live_feeds": live_count, "total_feeds": len(WATCHLIST), "news_count": len(self.latest_news)},
        )
        return self.latest_bundles

    def get_scanner_summary(self) -> Dict[str, object]:
        items = []
        for sym, bundle in self.latest_bundles.items():
            items.append({
                "symbol": sym,
                "asset_class": bundle.asset_class,
                "source": bundle.ticker.source,
                "bid": bundle.ticker.bid,
                "ask": bundle.ticker.ask,
                "last": bundle.ticker.last,
                "spread_bps": bundle.ticker.spread_bps,
                "data_status": bundle.ticker.data_status,
                "regime": bundle.condition.regime,
                "rsi": bundle.condition.rsi,
                "atr": bundle.condition.atr,
                "error": bundle.ticker.error,
                "fetched_at": bundle.ticker.fetched_at.isoformat(),
            })
        return {
            "last_scan_at": self.last_scan_at,
            "markets": items,
            "news": [n.dict() for n in self.latest_news[:8]],
        }


market_data_service = MarketDataService()

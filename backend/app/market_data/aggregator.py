from typing import Any

from app.market_data.binance_client import BinanceMarketClient
from app.market_data.finnhub_client import FinnhubClient
from app.market_data.newsapi_client import NewsAPIClient
from app.market_data.normalizer import is_stale
from app.market_data.twelvedata_client import TwelveDataClient

SUPPORTED_INSTRUMENTS: dict[str, dict[str, str]] = {
    "EURUSD": {"market_class": "Forex", "binance": ""},
    "GBPUSD": {"market_class": "Forex", "binance": ""},
    "USDJPY": {"market_class": "Forex", "binance": ""},
    "XAUUSD": {"market_class": "Gold", "binance": ""},
    "USOIL": {"market_class": "Crude Oil", "binance": ""},
    "BTCUSDT": {"market_class": "Cryptocurrency", "binance": "BTCUSDT"},
    "ETHUSDT": {"market_class": "Cryptocurrency", "binance": "ETHUSDT"},
}


class MarketDataAggregator:
    def __init__(self, ctrader_client: Any = None) -> None:
        self.ctrader = ctrader_client
        self.binance = BinanceMarketClient()
        self.twelvedata = TwelveDataClient()
        self.finnhub = FinnhubClient()
        self.newsapi = NewsAPIClient()

    async def get_candles(self, instrument: str, timeframe: str, limit: int = 120) -> list[dict[str, Any]]:
        inst = instrument.upper()
        info = SUPPORTED_INSTRUMENTS.get(inst, {"market_class": "Forex", "binance": ""})
        if info["market_class"] == "Cryptocurrency" and info["binance"]:
            candles = await self.binance.get_klines(info["binance"], timeframe, limit)
            if candles:
                return candles

        if self.ctrader and self.ctrader.connected:
            candles = await self.ctrader.get_trendbars(inst, timeframe, limit)
            if candles:
                return candles

        return await self.twelvedata.get_candles(inst, timeframe, limit)

    async def get_live_quote(self, instrument: str) -> dict[str, Any] | None:
        inst = instrument.upper()
        info = SUPPORTED_INSTRUMENTS.get(inst, {"market_class": "Forex", "binance": ""})

        if info["market_class"] == "Cryptocurrency" and info["binance"]:
            tick = self.binance.live_ticks.get(info["binance"])
            if tick and not is_stale(tick["timestamp_ms"], 15):
                return tick
            return await self.binance.get_book_ticker(info["binance"])

        if self.ctrader and self.ctrader.connected:
            tick = self.ctrader.live_ticks.get(inst)
            if tick and not is_stale(tick["timestamp_ms"], 15):
                return tick

        return await self.twelvedata.get_quote(inst)

    async def get_multi_timeframe_bundle(self, instrument: str) -> dict[str, Any]:
        tfs = ["D1", "H4", "H1", "M15", "M5"]
        bundle: dict[str, list[dict[str, Any]]] = {}
        for tf in tfs:
            bundle[tf] = await self.get_candles(instrument, tf, 100)
        quote = await self.get_live_quote(instrument)
        return {"instrument": instrument.upper(), "quote": quote, "timeframes": bundle}

    async def get_news_and_macro(self) -> dict[str, Any]:
        news = await self.newsapi.get_macro_headlines()
        fh_forex = await self.finnhub.get_market_news("forex")
        fh_crypto = await self.finnhub.get_market_news("crypto")
        calendar = await self.finnhub.get_economic_calendar()
        combined = news + fh_forex + fh_crypto
        return {"articles": combined[:35], "economic_calendar": calendar}

from datetime import datetime, timezone
from typing import Any
import httpx

from app.config.settings import get_settings
from app.market_data.normalizer import filter_and_sort_candles, normalize_candle
from app.monitoring.health_monitor import health_monitor

SYMBOL_MAP = {
    "EURUSD": "EUR/USD",
    "GBPUSD": "GBP/USD",
    "USDJPY": "USD/JPY",
    "XAUUSD": "XAU/USD",
    "USOIL": "WTI/USD",
    "WTI": "WTI/USD",
    "BTCUSD": "BTC/USD",
    "ETHUSD": "ETH/USD",
}
TF_MAP = {"M5": "5min", "M15": "15min", "H1": "1h", "H4": "4h", "D1": "1day"}


class TwelveDataClient:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.base_url = "https://api.twelvedata.com"

    @property
    def configured(self) -> bool:
        return bool(self.settings.TWELVEDATA_API_KEY)

    async def get_candles(self, instrument: str, timeframe: str = "M15", outputsize: int = 120) -> list[dict[str, Any]]:
        if not self.configured:
            health_monitor.update_status("twelvedata", "UNCONFIGURED", "API key not set")
            return []
        td_symbol = SYMBOL_MAP.get(instrument.upper(), instrument)
        interval = TF_MAP.get(timeframe, "15min")
        try:
            async with httpx.AsyncClient(timeout=12.0) as client:
                r = await client.get(
                    f"{self.base_url}/time_series",
                    params={
                        "symbol": td_symbol,
                        "interval": interval,
                        "outputsize": outputsize,
                        "apikey": self.settings.TWELVEDATA_API_KEY,
                    },
                )
                data = r.json()
                if "values" not in data:
                    msg = data.get("message", "No values returned")
                    health_monitor.update_status("twelvedata", "DEGRADED", msg)
                    return []
                candles = []
                for row in data["values"]:
                    dt_str = row["datetime"]
                    fmt = "%Y-%m-%d %H:%M:%S" if " " in dt_str else "%Y-%m-%d"
                    ts_ms = int(datetime.strptime(dt_str, fmt).replace(tzinfo=timezone.utc).timestamp() * 1000)
                    candles.append(
                        normalize_candle(
                            ts_ms,
                            float(row["open"]),
                            float(row["high"]),
                            float(row["low"]),
                            float(row["close"]),
                            float(row.get("volume") or 0.0),
                            "twelvedata",
                        )
                    )
                health_monitor.update_status("twelvedata", "ONLINE", f"Fetched {td_symbol} {interval}")
                return filter_and_sort_candles(candles)
        except Exception as exc:
            health_monitor.update_status("twelvedata", "ERROR", str(exc))
            return []

    async def get_quote(self, instrument: str) -> dict[str, Any] | None:
        if not self.configured:
            return None
        td_symbol = SYMBOL_MAP.get(instrument.upper(), instrument)
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                r = await client.get(
                    f"{self.base_url}/price",
                    params={"symbol": td_symbol, "apikey": self.settings.TWELVEDATA_API_KEY},
                )
                d = r.json()
                if "price" not in d:
                    return None
                price = float(d["price"])
                now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
                return {
                    "symbol": instrument.upper(),
                    "bid": price,
                    "ask": price,
                    "mid": price,
                    "spread": 0.0,
                    "timestamp_ms": now_ms,
                    "source": "twelvedata",
                }
        except Exception:
            return None

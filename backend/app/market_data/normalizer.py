from datetime import datetime, timezone
from typing import Any


def normalize_candle(
    ts_ms: int,
    open_p: float,
    high_p: float,
    low_p: float,
    close_p: float,
    volume: float,
    source: str,
) -> dict[str, Any]:
    return {
        "timestamp_ms": int(ts_ms),
        "timestamp_iso": datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc).isoformat(),
        "open": float(open_p),
        "high": float(high_p),
        "low": float(low_p),
        "close": float(close_p),
        "volume": float(volume),
        "source": source,
    }


def filter_and_sort_candles(candles: list[dict[str, Any]]) -> list[dict[str, Any]]:
    dedup: dict[int, dict[str, Any]] = {}
    for c in candles:
        if c["high"] < c["low"] or c["close"] <= 0 or c["open"] <= 0:
            continue
        dedup[c["timestamp_ms"]] = c
    return [dedup[k] for k in sorted(dedup.keys())]


def is_stale(timestamp_ms: int, max_age_seconds: int) -> bool:
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    return (now_ms - timestamp_ms) > (max_age_seconds * 1000)

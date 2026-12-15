"""Quantitative technical indicators and market condition classification."""

from __future__ import annotations

from typing import List, Optional, Tuple
import numpy as np

from app.market_data.models import Candle, MarketCondition, TickerSnapshot


def compute_ema(closes: List[float], period: int) -> Optional[float]:
    if len(closes) < period or period <= 0:
        return None
    arr = np.asarray(closes, dtype=float)
    alpha = 2.0 / (period + 1.0)
    ema = float(arr[0])
    for val in arr[1:]:
        ema = alpha * float(val) + (1.0 - alpha) * ema
    return round(ema, 6)


def compute_rsi(closes: List[float], period: int = 14) -> Optional[float]:
    if len(closes) <= period:
        return None
    arr = np.asarray(closes, dtype=float)
    deltas = np.diff(arr)
    gains = np.where(deltas > 0, deltas, 0.0)
    losses = np.where(deltas < 0, -deltas, 0.0)
    avg_gain = float(np.mean(gains[:period]))
    avg_loss = float(np.mean(losses[:period]))
    for i in range(period, len(deltas)):
        avg_gain = (avg_gain * (period - 1) + float(gains[i])) / period
        avg_loss = (avg_loss * (period - 1) + float(losses[i])) / period
    if avg_loss == 0.0:
        return 100.0 if avg_gain > 0 else 50.0
    rs = avg_gain / avg_loss
    return round(100.0 - (100.0 / (1.0 + rs)), 2)


def compute_atr(candles: List[Candle], period: int = 14) -> Optional[float]:
    if len(candles) <= period:
        return None
    trs: List[float] = []
    for i in range(1, len(candles)):
        prev_close = candles[i - 1].close
        c = candles[i]
        tr = max(c.high - c.low, abs(c.high - prev_close), abs(c.low - prev_close))
        trs.append(tr)
    if len(trs) < period:
        return None
    return round(float(np.mean(trs[-period:])), 6)


def verify_candle_quality(candles: List[Candle], max_age_seconds: int = 3600) -> Tuple[bool, List[str]]:
    notes: List[str] = []
    if not candles:
        return False, ["No candle data available"]
    for idx, c in enumerate(candles[-20:]):
        if any(v <= 0 or not np.isfinite(v) for v in (c.open, c.high, c.low, c.close)):
            notes.append(f"Invalid non-positive or non-finite OHLC at index {idx}")
            return False, notes
        if c.high < c.low:
            notes.append(f"Corrupted candle high < low at index {idx}")
            return False, notes
    return True, notes


def classify_market_condition(
    symbol: str,
    timeframe: str,
    candles: List[Candle],
    ticker: TickerSnapshot,
) -> MarketCondition:
    if ticker.data_status == "unavailable" or not candles:
        return MarketCondition(
            symbol=symbol,
            timeframe=timeframe,
            regime="unknown",
            quality_ok=False,
            quality_notes=["Market data unavailable"],
            data_status=ticker.data_status,
        )

    quality_ok, notes = verify_candle_quality(candles)
    closes = [c.close for c in candles]
    atr = compute_atr(candles, 14)
    rsi = compute_rsi(closes, 14)
    ema_fast = compute_ema(closes, 9)
    ema_slow = compute_ema(closes, 21)

    last_close = closes[-1] if closes else None
    volatility_pct = round((atr / last_close) * 100.0, 4) if atr and last_close else None

    spread_bps = ticker.spread_bps
    if spread_bps is not None and spread_bps > 50.0:
        notes.append(f"Elevated spread: {spread_bps} bps")

    regime = "ranging"
    if not quality_ok:
        regime = "unknown"
    elif spread_bps is not None and spread_bps > 80.0:
        regime = "illiquid"
    elif volatility_pct is not None and volatility_pct > 2.5:
        regime = "high_volatility"
    elif ema_fast is not None and ema_slow is not None:
        diff_pct = abs(ema_fast - ema_slow) / ema_slow * 100.0 if ema_slow else 0.0
        if diff_pct > 0.15:
            regime = "trending_up" if ema_fast > ema_slow else "trending_down"

    return MarketCondition(
        symbol=symbol,
        timeframe=timeframe,
        regime=regime,
        atr=atr,
        rsi=rsi,
        ema_fast=ema_fast,
        ema_slow=ema_slow,
        volatility_pct=volatility_pct,
        spread_bps=spread_bps,
        quality_ok=quality_ok,
        quality_notes=notes,
        data_status=ticker.data_status,
    )

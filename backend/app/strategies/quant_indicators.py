from typing import Any
import numpy as np


def compute_ema(values: list[float], period: int) -> float | None:
    if len(values) < period:
        return None
    arr = np.array(values, dtype=float)
    alpha = 2.0 / (period + 1)
    ema = arr[0]
    for price in arr[1:]:
        ema = alpha * price + (1.0 - alpha) * ema
    return float(ema)


def compute_rsi(closes: list[float], period: int = 14) -> float | None:
    if len(closes) <= period:
        return None
    deltas = np.diff(np.array(closes, dtype=float))
    gains = np.where(deltas > 0, deltas, 0.0)
    losses = np.where(deltas < 0, -deltas, 0.0)
    avg_gain = np.mean(gains[:period])
    avg_loss = np.mean(losses[:period])
    for i in range(period, len(gains)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return float(100.0 - (100.0 / (1.0 + rs)))


def compute_atr(candles: list[dict[str, Any]], period: int = 14) -> float | None:
    if len(candles) <= period:
        return None
    trs = []
    for i in range(1, len(candles)):
        h = candles[i]["high"]
        l = candles[i]["low"]
        pc = candles[i - 1]["close"]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    return float(np.mean(trs[-period:]))


def compute_vwap(candles: list[dict[str, Any]]) -> float | None:
    if not candles:
        return None
    pv_sum = 0.0
    v_sum = 0.0
    for c in candles[-48:]:
        tp = (c["high"] + c["low"] + c["close"]) / 3.0
        vol = max(c["volume"], 1e-9)
        pv_sum += tp * vol
        v_sum += vol
    return float(pv_sum / v_sum) if v_sum > 0 else None


def analyze_quant(candles: list[dict[str, Any]]) -> dict[str, Any]:
    if len(candles) < 30:
        return {"sufficient_data": False}
    closes = [c["close"] for c in candles]
    volumes = [c["volume"] for c in candles]
    ema_20 = compute_ema(closes, 20)
    ema_50 = compute_ema(closes, 50)
    rsi_14 = compute_rsi(closes, 14)
    atr_14 = compute_atr(candles, 14)
    vwap = compute_vwap(candles)
    last_close = closes[-1]
    avg_vol = float(np.mean(volumes[-20:])) if any(v > 0 for v in volumes[-20:]) else 0.0
    vol_ratio = (volumes[-1] / avg_vol) if avg_vol > 0 else None

    atr_pct = (atr_14 / last_close * 100.0) if atr_14 and last_close > 0 else 0.0
    regime = "HIGH_VOL" if atr_pct > 0.6 else ("LOW_VOL" if atr_pct < 0.12 else "NORMAL_VOL")
    trend = "BULLISH" if (ema_20 and ema_50 and ema_20 > ema_50) else (
        "BEARISH" if (ema_20 and ema_50 and ema_20 < ema_50) else "NEUTRAL"
    )
    return {
        "sufficient_data": True,
        "last_close": last_close,
        "ema_20": round(ema_20, 6) if ema_20 else None,
        "ema_50": round(ema_50, 6) if ema_50 else None,
        "rsi_14": round(rsi_14, 2) if rsi_14 else None,
        "atr_14": round(atr_14, 6) if atr_14 else None,
        "vwap": round(vwap, 6) if vwap else None,
        "volume_ratio": round(vol_ratio, 2) if vol_ratio is not None else None,
        "volatility_regime": regime,
        "ema_trend": trend,
    }

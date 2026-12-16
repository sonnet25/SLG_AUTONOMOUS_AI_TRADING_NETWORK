from typing import Any
import numpy as np


def detect_swings(candles: list[dict[str, Any]], lookback: int = 3) -> tuple[list[dict], list[dict]]:
    highs, lows = [], []
    for i in range(lookback, len(candles) - lookback):
        h = candles[i]["high"]
        l = candles[i]["low"]
        if all(h >= candles[j]["high"] for j in range(i - lookback, i + lookback + 1) if j != i):
            highs.append({"index": i, "price": h, "ts": candles[i]["timestamp_iso"]})
        if all(l <= candles[j]["low"] for j in range(i - lookback, i + lookback + 1) if j != i):
            lows.append({"index": i, "price": l, "ts": candles[i]["timestamp_iso"]})
    return highs, lows


def analyze_smc_ict(candles: list[dict[str, Any]]) -> dict[str, Any]:
    if len(candles) < 35:
        return {"sufficient_data": False}
    highs, lows = detect_swings(candles, lookback=3)
    last_close = candles[-1]["close"]

    # Structure BOS / CHoCH
    structure = "RANGING"
    bos = None
    choch = None
    if len(highs) >= 2 and len(lows) >= 2:
        hh = highs[-1]["price"] > highs[-2]["price"]
        hl = lows[-1]["price"] > lows[-2]["price"]
        lh = highs[-1]["price"] < highs[-2]["price"]
        ll = lows[-1]["price"] < lows[-2]["price"]
        if hh and hl:
            structure = "BULLISH_HH_HL"
        elif lh and ll:
            structure = "BEARISH_LH_LL"
        if last_close > highs[-1]["price"]:
            bos = "BULLISH_BOS"
            if lh:
                choch = "BULLISH_CHOCH"
        elif last_close < lows[-1]["price"]:
            bos = "BEARISH_BOS"
            if hl:
                choch = "BEARISH_CHOCH"

    # Liquidity Sweeps (recent wick beyond swing high/low with close back inside)
    bsl_sweep = False
    ssl_sweep = False
    recent = candles[-5:]
    if highs:
        ref_high = highs[-1]["price"]
        bsl_sweep = any(c["high"] > ref_high and c["close"] < ref_high for c in recent)
    if lows:
        ref_low = lows[-1]["price"]
        ssl_sweep = any(c["low"] < ref_low and c["close"] > ref_low for c in recent)

    # Fair Value Gaps (last 20 bars)
    fvgs = []
    for i in range(max(2, len(candles) - 20), len(candles)):
        c0, c2 = candles[i - 2], candles[i]
        if c2["low"] > c0["high"]:
            fvgs.append({"type": "BULLISH_FVG", "low": c0["high"], "high": c2["low"]})
        elif c2["high"] < c0["low"]:
            fvgs.append({"type": "BEARISH_FVG", "low": c2["high"], "high": c0["low"]})

    # Institutional Displacement
    bodies = [abs(c["close"] - c["open"]) for c in candles[-20:]]
    avg_body = float(np.mean(bodies[:-1])) if len(bodies) > 1 else 0.0
    displacement = "NONE"
    if avg_body > 0 and bodies[-1] > 1.8 * avg_body:
        displacement = "BULLISH" if candles[-1]["close"] > candles[-1]["open"] else "BEARISH"

    # Premium / Discount Zone across recent swing range
    range_high = max(c["high"] for c in candles[-40:])
    range_low = min(c["low"] for c in candles[-40:])
    eq = (range_high + range_low) / 2.0
    zone = "DISCOUNT" if last_close < eq else "PREMIUM"

    return {
        "sufficient_data": True,
        "structure": structure,
        "bos": bos,
        "choch": choch,
        "bsl_sweep": bsl_sweep,
        "ssl_sweep": ssl_sweep,
        "recent_fvgs": fvgs[-3:],
        "displacement": displacement,
        "equilibrium": round(eq, 6),
        "premium_discount_zone": zone,
        "range_high": round(range_high, 6),
        "range_low": round(range_low, 6),
    }

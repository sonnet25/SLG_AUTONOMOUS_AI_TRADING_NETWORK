from typing import Any


def analyze_price_action(candles: list[dict[str, Any]]) -> dict[str, Any]:
    if len(candles) < 25:
        return {"sufficient_data": False}
    last = candles[-1]
    prev = candles[-2]
    body = abs(last["close"] - last["open"])
    total_range = max(last["high"] - last["low"], 1e-9)
    upper_wick = last["high"] - max(last["open"], last["close"])
    lower_wick = min(last["open"], last["close"]) - last["low"]

    rejection = "NONE"
    if lower_wick > 2.0 * body and lower_wick / total_range > 0.5:
        rejection = "BULLISH_REJECTION_PIN"
    elif upper_wick > 2.0 * body and upper_wick / total_range > 0.5:
        rejection = "BEARISH_REJECTION_PIN"

    engulfing = "NONE"
    if last["close"] > last["open"] and prev["close"] < prev["open"] and last["close"] > prev["open"] and last["open"] <= prev["close"]:
        engulfing = "BULLISH_ENGULFING"
    elif last["close"] < last["open"] and prev["close"] > prev["open"] and last["close"] < prev["open"] and last["open"] >= prev["close"]:
        engulfing = "BEARISH_ENGULFING"

    res_level = max(c["high"] for c in candles[-25:-1])
    sup_level = min(c["low"] for c in candles[-25:-1])
    breakout = "NONE"
    if last["close"] > res_level:
        breakout = "RESISTANCE_BREAKOUT"
    elif last["close"] < sup_level:
        breakout = "SUPPORT_BREAKDOWN"

    return {
        "sufficient_data": True,
        "support": round(sup_level, 6),
        "resistance": round(res_level, 6),
        "rejection_pattern": rejection,
        "engulfing_pattern": engulfing,
        "breakout": breakout,
    }

from typing import Any


def detect_false_signals(dossier: dict[str, Any], macro_articles: list[dict[str, Any]]) -> dict[str, Any]:
    warnings: list[str] = []
    tfs = dossier.get("timeframes", {})
    quote = dossier.get("quote") or {}

    h4_smc = (tfs.get("H4") or {}).get("smc_ict", {})
    h1_smc = (tfs.get("H1") or {}).get("smc_ict", {})
    m15_quant = (tfs.get("M15") or {}).get("quant", {})
    m15_pa = (tfs.get("M15") or {}).get("price_action", {})
    m5_quant = (tfs.get("M5") or {}).get("quant", {})

    # 1. Conflicting timeframe structure
    if h4_smc.get("structure") == "BULLISH_HH_HL" and h1_smc.get("structure") == "BEARISH_LH_LL":
        warnings.append("HTF H4 bullish structure conflicts with H1 bearish intraday structure.")
    elif h4_smc.get("structure") == "BEARISH_LH_LL" and h1_smc.get("structure") == "BULLISH_HH_HL":
        warnings.append("HTF H4 bearish structure conflicts with H1 bullish intraday structure.")

    # 2. Weak volume breakout check
    if m15_pa.get("breakout") != "NONE":
        vr = m15_quant.get("volume_ratio")
        if vr is not None and vr < 0.8:
            warnings.append(f"Low-volume breakout detected on M15 (volume_ratio={vr}). Possible fakeout.")

    # 3. Sudden spread expansion relative to ATR
    atr = m15_quant.get("atr_14")
    spread = quote.get("spread", 0.0)
    if atr and atr > 0 and spread > 0.35 * atr:
        warnings.append(f"Abnormal spread expansion detected (spread={spread} vs M15 ATR={atr}).")

    # 4. Liquidity trap / stop-hunt wick
    if h1_smc.get("bsl_sweep") and m15_pa.get("rejection_pattern") == "BEARISH_REJECTION_PIN":
        warnings.append("Potential buy-side liquidity trap / stop-hunt above swing high.")
    if h1_smc.get("ssl_sweep") and m15_pa.get("rejection_pattern") == "BULLISH_REJECTION_PIN":
        warnings.append("Potential sell-side liquidity sweep / stop-hunt below swing low.")

    # 5. Missing quote or insufficient data
    if not quote or m5_quant.get("sufficient_data") is False:
        warnings.append("Insufficient or missing real-time quote / M5 candle data.")

    quality = "POOR" if len(warnings) >= 2 else ("CAUTION" if len(warnings) == 1 else "CLEAN")
    return {
        "market_quality": quality,
        "warnings": warnings,
        "news_headline_count": len(macro_articles),
    }

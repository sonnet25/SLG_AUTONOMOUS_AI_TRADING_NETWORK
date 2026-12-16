from typing import Any
from app.strategies.price_action import analyze_price_action
from app.strategies.quant_indicators import analyze_quant
from app.strategies.smc_ict import analyze_smc_ict


def build_technical_dossier(mtf_bundle: dict[str, Any]) -> dict[str, Any]:
    tfs = mtf_bundle.get("timeframes", {})
    dossier: dict[str, Any] = {
        "instrument": mtf_bundle.get("instrument"),
        "quote": mtf_bundle.get("quote"),
        "timeframes": {},
    }
    for tf, candles in tfs.items():
        dossier["timeframes"][tf] = {
            "candle_count": len(candles),
            "quant": analyze_quant(candles),
            "smc_ict": analyze_smc_ict(candles),
            "price_action": analyze_price_action(candles),
        }
    return dossier

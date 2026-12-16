import asyncio
import logging
from typing import Any
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import AIDecisionRecord
from app.orchestration.router import DynamicTaskRouter
from app.probability_engine.calibrator import ProbabilityCalibrator
from app.signal_engine.false_signal_detector import detect_false_signals
from app.strategies.selector import build_technical_dossier

logger = logging.getLogger("slg.coordinator")


class AnalystNetworkCoordinator:
    def __init__(self, market_aggregator: Any) -> None:
        self.market = market_aggregator
        self.router = DynamicTaskRouter()
        self.calibrator = ProbabilityCalibrator()

    async def analyze_instrument(
        self,
        db: AsyncSession,
        instrument: str,
        market_class: str,
        macro_data: dict[str, Any],
    ) -> dict[str, Any]:
        bundle = await self.market.get_multi_timeframe_bundle(instrument)
        dossier = build_technical_dossier(bundle)
        articles = macro_data.get("articles", [])
        false_signal = detect_false_signals(dossier, articles)

        groq_scan: dict[str, Any] = {"skipped": True}
        if self.router.groq.is_available():
            groq_scan = await self.router.groq.analyze(
                {
                    "instrument": instrument,
                    "market_class": market_class,
                    "quote": bundle.get("quote"),
                    "m15": (dossier["timeframes"].get("M15") or {}),
                    "m5": (dossier["timeframes"].get("M5") or {}),
                    "false_signal_screen": false_signal,
                }
            )

        plan = self.router.select_analysts_for_cycle(
            instrument=instrument,
            market_quality=false_signal["market_quality"],
            macro_headline_count=len(articles),
            groq_scan=groq_scan,
        )

        tasks: dict[str, asyncio.Future | asyncio.Task] = {}
        if plan["run_claude_structure"]:
            tasks["claude"] = asyncio.create_task(
                self.router.claude.analyze({"instrument": instrument, "dossier": dossier})
            )
        if plan["run_gemini_macro"]:
            tasks["gemini"] = asyncio.create_task(
                self.router.gemini.analyze(
                    {
                        "instrument": instrument,
                        "market_class": market_class,
                        "headlines": articles[:12],
                        "economic_calendar": macro_data.get("economic_calendar", [])[:10],
                    }
                )
            )

        specialist_results: dict[str, Any] = {"groq": groq_scan}
        for name, task in tasks.items():
            specialist_results[name] = await task

        if plan["run_deepseek_validator"]:
            specialist_results["deepseek"] = await self.router.deepseek.analyze(
                {
                    "instrument": instrument,
                    "dossier": dossier,
                    "false_signal_screen": false_signal,
                    "specialist_findings": specialist_results,
                }
            )

        central_payload = {
            "instrument": instrument,
            "market_class": market_class,
            "intraday_only": True,
            "quote": bundle.get("quote"),
            "dossier": dossier,
            "false_signal_screen": false_signal,
            "specialists": specialist_results,
            "routing_notes": plan["fallback_notes"],
        }

        if plan["run_openai_central"]:
            decision = await self.router.openai.analyze(central_payload)
        elif self.router.deepseek.is_available():
            decision = await self.router.deepseek.analyze(
                {**central_payload, "act_as_fallback_central": True}
            )
            decision.setdefault("action", "NO_TRADE")
        else:
            decision = {
                "action": "NO_TRADE",
                "selected_strategy": "NONE",
                "analytical_confidence": 0.0,
                "reasoning_summary": "Central AI coordinator and fallback providers unavailable.",
            }

        if specialist_results.get("deepseek", {}).get("verdict") == "REJECT":
            decision["action"] = "NO_TRADE"
            decision["invalidating_conditions"] = (
                f"{decision.get('invalidating_conditions', '')} | Rejected by DeepSeek Validator"
            ).strip(" |")

        action = str(decision.get("action", "NO_TRADE")).upper()
        if action not in ("BUY", "SELL", "NO_TRADE"):
            action = "NO_TRADE"

        m15_regime = (
            (dossier["timeframes"].get("M15") or {}).get("quant", {}).get("volatility_regime", "NORMAL_VOL")
        )
        strategy_family = str(decision.get("selected_strategy") or "MULTI_CONFLUENCE")
        confidence = float(decision.get("analytical_confidence") or 0.0)

        prob_report = await self.calibrator.evaluate(
            db=db,
            instrument=instrument,
            strategy_family=strategy_family,
            volatility_regime=m15_regime,
            analytical_confidence=confidence,
        )

        entry = decision.get("entry_price")
        sl = decision.get("stop_loss")
        tp = decision.get("take_profit")
        rr = None
        try:
            if entry and sl and tp and abs(float(entry) - float(sl)) > 0:
                rr = round(abs(float(tp) - float(entry)) / abs(float(entry) - float(sl)), 2)
        except Exception:
            rr = None

        record = AIDecisionRecord(
            instrument=instrument,
            market_class=market_class,
            action=action,
            entry_price=float(entry) if entry else None,
            stop_loss=float(sl) if sl else None,
            take_profit=float(tp) if tp else None,
            risk_reward=rr,
            analytical_confidence=confidence,
            calibrated_probability=prob_report["calibrated_win_probability_pct"],
            probability_calibrated=prob_report["calibrated"],
            selected_strategy=strategy_family,
            technical_summary=str(decision.get("technical_explanation", "")),
            fundamental_summary=str(decision.get("fundamental_explanation", "")),
            invalidating_conditions=str(decision.get("invalidating_conditions", "")),
            expected_holding_period=str(decision.get("expected_holding_period", "Intraday")),
            agent_outputs={"specialists": specialist_results, "central": decision, "false_signal": false_signal},
        )
        db.add(record)
        await db.commit()
        await db.refresh(record)

        return {
            "decision_id": record.id,
            "instrument": instrument,
            "market_class": market_class,
            "action": action,
            "entry_price": record.entry_price,
            "stop_loss": record.stop_loss,
            "take_profit": record.take_profit,
            "risk_reward": rr,
            "probability": prob_report,
            "selected_strategy": strategy_family,
            "technical_explanation": record.technical_summary,
            "fundamental_explanation": record.fundamental_summary,
            "liquidity_confirmation": decision.get("liquidity_confirmation", ""),
            "market_structure_confirmation": decision.get("market_structure_confirmation", ""),
            "invalidating_conditions": record.invalidating_conditions,
            "expected_holding_period": record.expected_holding_period,
            "false_signal_screen": false_signal,
            "routing_plan": plan,
            "volatility_regime": m15_regime,
        }

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import CalibrationOutcome

MIN_CALIBRATION_SAMPLES = 20


class ProbabilityCalibrator:
    async def evaluate(
        self,
        db: AsyncSession,
        instrument: str,
        strategy_family: str,
        volatility_regime: str,
        analytical_confidence: float,
    ) -> dict:
        stmt = select(CalibrationOutcome).where(
            CalibrationOutcome.instrument == instrument.upper(),
            CalibrationOutcome.strategy_family == strategy_family,
        )
        res = await db.execute(stmt)
        rows = list(res.scalars().all())
        n = len(rows)

        if n < MIN_CALIBRATION_SAMPLES:
            return {
                "calibrated": False,
                "sample_size": n,
                "required_samples": MIN_CALIBRATION_SAMPLES,
                "calibrated_win_probability_pct": None,
                "analytical_confidence_pct": round(max(0.0, min(100.0, analytical_confidence)), 1),
                "label": f"UNCALIBRATED (n={n}/{MIN_CALIBRATION_SAMPLES})",
            }

        wins = sum(1 for r in rows if r.won)
        # Laplace-smoothed empirical frequency blended with regime-filtered outcomes
        regime_rows = [r for r in rows if r.volatility_regime == volatility_regime]
        if len(regime_rows) >= 10:
            r_wins = sum(1 for r in regime_rows if r.won)
            prob = ((r_wins + 1.0) / (len(regime_rows) + 2.0)) * 100.0
        else:
            prob = ((wins + 1.0) / (n + 2.0)) * 100.0

        return {
            "calibrated": True,
            "sample_size": n,
            "required_samples": MIN_CALIBRATION_SAMPLES,
            "calibrated_win_probability_pct": round(prob, 1),
            "analytical_confidence_pct": round(max(0.0, min(100.0, analytical_confidence)), 1),
            "label": f"CALIBRATED (n={n})",
        }

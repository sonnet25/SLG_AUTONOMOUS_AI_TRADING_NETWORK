from typing import Any


class AIRiskManager:
    def __init__(self, openai_agent: Any, deepseek_agent: Any) -> None:
        self.openai = openai_agent
        self.deepseek = deepseek_agent

    async def evaluate_risk(
        self,
        setup: dict[str, Any],
        money_plan: dict[str, Any],
        account_info: dict[str, Any],
        open_positions: list[dict[str, Any]],
    ) -> dict[str, Any]:
        system_prompt = (
            "You are the AI Risk Management Authority of SLG Autonomous AI Trading Network. "
            "Evaluate market volatility, stop-loss placement validity, correlated market exposure across "
            "open positions, news-related risk, liquidity/spread conditions, and account margin conditions. "
            "Approve or reject the trade and refine stop_loss or proposed_volume_lots if risk is excessive. "
            "Respond strictly as valid JSON with keys: approved (bool), adjusted_stop_loss (number|null), "
            "adjusted_volume_lots (number|null), risk_level (LOW|MODERATE|HIGH|UNACCEPTABLE), "
            "correlation_assessment, adverse_scenario_notes, rejection_reason."
        )
        payload = {
            "setup": setup,
            "money_management_plan": money_plan,
            "account": account_info,
            "open_positions": open_positions,
        }
        if self.deepseek.is_available():
            res = await self.deepseek.analyze({"role": "AI Risk Management", "instruction": system_prompt, **payload})
            if not res.get("unavailable"):
                return res

        if self.openai.is_available():
            res = await self.openai.raw_json_call(system_prompt, payload)
            if not res.get("unavailable"):
                return res

        return {
            "approved": False,
            "risk_level": "UNACCEPTABLE",
            "rejection_reason": "AI Risk Management providers unavailable; trade blocked.",
        }

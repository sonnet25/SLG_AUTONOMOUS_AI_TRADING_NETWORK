from typing import Any


class AIMoneyManager:
    def __init__(self, openai_agent: Any, deepseek_agent: Any) -> None:
        self.openai = openai_agent
        self.deepseek = deepseek_agent

    async def evaluate_allocation(
        self,
        setup: dict[str, Any],
        account_info: dict[str, Any],
        open_positions: list[dict[str, Any]],
        instrument_spec: dict[str, Any],
    ) -> dict[str, Any]:
        system_prompt = (
            "You are the AI Money Management Lead of SLG Autonomous AI Trading Network. "
            "Independently evaluate account balance, equity, free margin, open position exposure, "
            "instrument contract specifications (min_volume_lots, max_volume_lots, step_volume_lots), "
            "and setup quality to propose an exact position size and intraday trade-management plan. "
            "Do not use arbitrary static rules—reason from real account capacity and instrument characteristics. "
            "Respond strictly as valid JSON with keys: approved (bool), proposed_volume_lots (number), "
            "capital_allocation_rationale, break_even_trigger_r (number|null), "
            "partial_close_trigger_r (number|null), partial_close_fraction (number|null), "
            "trailing_stop_guidance."
        )
        payload = {
            "setup": setup,
            "account": account_info,
            "open_positions": open_positions,
            "instrument_spec": instrument_spec,
        }
        if self.openai.is_available():
            res = await self.openai.raw_json_call(system_prompt, payload)
            if not res.get("unavailable"):
                return res

        if self.deepseek.is_available():
            res = await self.deepseek.analyze({"role": "AI Money Management", "instruction": system_prompt, **payload})
            if not res.get("unavailable"):
                return res

        return {
            "approved": False,
            "proposed_volume_lots": 0.0,
            "capital_allocation_rationale": "AI Money Management providers unavailable; order withheld for capital safety.",
        }

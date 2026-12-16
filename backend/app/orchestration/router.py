from typing import Any

from app.ai_agents.claude_structure import ClaudeStructureAgent
from app.ai_agents.deepseek_validator import DeepSeekValidatorAgent
from app.ai_agents.gemini_macro import GeminiMacroAgent
from app.ai_agents.groq_scanner import GroqScannerAgent
from app.ai_agents.openai_central import OpenAICentralAgent


class DynamicTaskRouter:
    def __init__(self) -> None:
        self.openai = OpenAICentralAgent()
        self.claude = ClaudeStructureAgent()
        self.gemini = GeminiMacroAgent()
        self.groq = GroqScannerAgent()
        self.deepseek = DeepSeekValidatorAgent()

    def all_statuses(self) -> list[dict[str, Any]]:
        return [
            self.openai.operational_info(),
            self.claude.operational_info(),
            self.gemini.operational_info(),
            self.groq.operational_info(),
            self.deepseek.operational_info(),
        ]

    def select_analysts_for_cycle(
        self,
        instrument: str,
        market_quality: str,
        macro_headline_count: int,
        groq_scan: dict[str, Any] | None,
    ) -> dict[str, Any]:
        """
        Dynamically assigns analytical tasks based on instrument, market quality,
        provider availability, and scan urgency—never forcing unnecessary calls.
        """
        plan = {
            "run_claude_structure": False,
            "run_gemini_macro": False,
            "run_deepseek_validator": False,
            "run_openai_central": False,
            "fallback_notes": [],
        }

        candidate = True
        if groq_scan and not groq_scan.get("unavailable"):
            candidate = bool(groq_scan.get("candidate_setup", True))

        if market_quality == "POOR" and not candidate:
            plan["fallback_notes"].append("Skipped deep specialists: poor market quality & no Groq candidate.")
            return plan

        if self.claude.is_available():
            plan["run_claude_structure"] = True
        else:
            plan["fallback_notes"].append("Claude unavailable; Central/DeepSeek will evaluate SMC structure.")

        macro_sensitive = any(k in instrument.upper() for k in ("USD", "XAU", "OIL", "WTI"))
        if (macro_headline_count > 0 or macro_sensitive) and self.gemini.is_available():
            plan["run_gemini_macro"] = True
        elif not self.gemini.is_available():
            plan["fallback_notes"].append("Gemini unavailable; macro context passed directly to Central Intelligence.")

        if self.deepseek.is_available():
            plan["run_deepseek_validator"] = True
        else:
            plan["fallback_notes"].append("DeepSeek unavailable; Central Intelligence applies strict false-signal check.")

        if self.openai.is_available():
            plan["run_openai_central"] = True
        else:
            plan["fallback_notes"].append("OpenAI Central unavailable; fallback synthesis will use available specialists.")

        return plan

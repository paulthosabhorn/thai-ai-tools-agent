from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from agent.utils import DATA_DIR, current_month_key, iso_now_bkk, load_json, now_bkk, save_json


@dataclass
class BudgetDecision:
    allowed: bool
    reason: str
    estimated_thb: float


class BudgetGuard:
    """Hard spending cap enforcer so AI API calls never exceed the configured THB budget."""

    def __init__(self, agent_config: dict[str, Any], ledger_path: Path | None = None) -> None:
        budget_cfg = agent_config.get("budget", {})
        provider_cfg = agent_config.get("ai_provider", {})

        self.monthly_cap_thb = float(budget_cfg.get("monthly_cap_thb", 100.0))
        self.thb_per_usd = float(budget_cfg.get("thb_per_usd", 35.0))
        self.free_tier_only = bool(budget_cfg.get("free_tier_only", True))
        self.max_ai_calls_per_run = int(budget_cfg.get("max_ai_calls_per_run", 5))
        self.max_ai_calls_per_day = int(budget_cfg.get("max_ai_calls_per_day", 15))
        self.max_ai_calls_per_month = int(budget_cfg.get("max_ai_calls_per_month", 200))
        self.usd_per_1m_in = float(provider_cfg.get("estimated_usd_per_1m_input_tokens", 0.30))
        self.usd_per_1m_out = float(provider_cfg.get("estimated_usd_per_1m_output_tokens", 2.50))

        self.ledger_path = ledger_path or (DATA_DIR / "budget_ledger.json")
        self.calls_this_run = 0
        self.ledger = self._load_ledger()

    def _load_ledger(self) -> dict[str, Any]:
        data = load_json(self.ledger_path, default={})
        if not isinstance(data, dict):
            data = {}
        data.setdefault("months", {})
        month = current_month_key()
        data["months"].setdefault(
            month,
            {
                "calls": 0,
                "input_tokens": 0,
                "output_tokens": 0,
                "estimated_usd": 0.0,
                "estimated_thb": 0.0,
                "free_tier_calls": 0,
                "paid_calls": 0,
                "daily_calls": {},
                "worst_case_if_billed_thb": 0.0,
                "recent_events": [],
            },
        )
        return data

    def _current_month(self) -> dict[str, Any]:
        return self.ledger["months"][current_month_key()]

    def estimate_cost_thb(
        self, input_tokens: int, output_tokens: int, is_free_tier: bool = True
    ) -> tuple[float, float]:
        if is_free_tier:
            return 0.0, 0.0
        usd = (input_tokens / 1_000_000.0) * self.usd_per_1m_in + (
            output_tokens / 1_000_000.0
        ) * self.usd_per_1m_out
        return usd, usd * self.thb_per_usd

    def can_call_ai(
        self,
        estimated_input_tokens: int = 1200,
        estimated_output_tokens: int = 700,
        is_free_tier: bool = True,
    ) -> BudgetDecision:
        month = self._current_month()

        if self.free_tier_only and not is_free_tier:
            return BudgetDecision(
                allowed=False,
                reason="ระบบตั้งค่า free_tier_only=true จึงไม่อนุญาตให้เรียก API แบบเสียเงิน",
                estimated_thb=0.0,
            )

        if self.calls_this_run >= self.max_ai_calls_per_run:
            return BudgetDecision(
                allowed=False,
                reason=f"ครบโควต้าการเรียก AI สูงสุดต่อรอบแล้ว ({self.max_ai_calls_per_run} ครั้ง/รอบ)",
                estimated_thb=0.0,
            )

        today_key = now_bkk().strftime("%Y-%m-%d")
        daily_calls = int((month.get("daily_calls") or {}).get(today_key, 0))
        if daily_calls >= self.max_ai_calls_per_day:
            return BudgetDecision(
                allowed=False,
                reason=f"ครบโควต้าการเรียก AI สูงสุดต่อวันแล้ว ({self.max_ai_calls_per_day} ครั้ง/วัน)",
                estimated_thb=0.0,
            )

        if month["calls"] >= self.max_ai_calls_per_month:
            return BudgetDecision(
                allowed=False,
                reason=f"ครบโควต้าการเรียก AI สูงสุดต่อเดือนแล้ว ({self.max_ai_calls_per_month} ครั้ง/เดือน)",
                estimated_thb=0.0,
            )

        _, est_thb = self.estimate_cost_thb(
            estimated_input_tokens, estimated_output_tokens, is_free_tier=is_free_tier
        )
        projected_thb = float(month["estimated_thb"]) + est_thb
        if projected_thb > self.monthly_cap_thb:
            return BudgetDecision(
                allowed=False,
                reason=(
                    f"ป้องกันงบเกินเพดาน: ใช้ไปแล้ว {month['estimated_thb']:.2f} บาท "
                    f"+ รอบนี้ ~{est_thb:.2f} บาท > เพดาน {self.monthly_cap_thb:.2f} บาท/เดือน"
                ),
                estimated_thb=est_thb,
            )

        return BudgetDecision(allowed=True, reason="OK", estimated_thb=est_thb)

    def record_usage(
        self,
        provider: str,
        model: str,
        input_tokens: int,
        output_tokens: int,
        is_free_tier: bool = True,
        note: str = "",
    ) -> None:
        month = self._current_month()
        usd, thb = self.estimate_cost_thb(input_tokens, output_tokens, is_free_tier=is_free_tier)
        _, worst_thb = self.estimate_cost_thb(input_tokens, output_tokens, is_free_tier=False)
        today_key = now_bkk().strftime("%Y-%m-%d")
        self.calls_this_run += 1
        month["calls"] += 1
        daily_map = month.setdefault("daily_calls", {})
        daily_map[today_key] = int(daily_map.get(today_key, 0)) + 1
        month["input_tokens"] += max(0, int(input_tokens))
        month["output_tokens"] += max(0, int(output_tokens))
        month["estimated_usd"] = round(float(month["estimated_usd"]) + usd, 6)
        month["estimated_thb"] = round(float(month["estimated_thb"]) + thb, 4)
        month["worst_case_if_billed_thb"] = round(float(month.get("worst_case_if_billed_thb", 0.0)) + worst_thb, 4)
        if is_free_tier:
            month["free_tier_calls"] += 1
        else:
            month["paid_calls"] += 1

        events = month.setdefault("recent_events", [])
        events.append(
            {
                "at": iso_now_bkk(),
                "provider": provider,
                "model": model,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "estimated_thb": round(thb, 4),
                "is_free_tier": is_free_tier,
                "note": note[:120],
            }
        )
        month["recent_events"] = events[-50:]
        self.save()

    def save(self) -> None:
        self.ledger["monthly_cap_thb"] = self.monthly_cap_thb
        self.ledger["free_tier_only"] = self.free_tier_only
        self.ledger["updated_at"] = iso_now_bkk()
        save_json(self.ledger_path, self.ledger)

    def get_summary(self) -> dict[str, Any]:
        month = self._current_month()
        spent_thb = round(float(month["estimated_thb"]), 2)
        remaining_thb = round(max(0.0, self.monthly_cap_thb - spent_thb), 2)
        return {
            "month": current_month_key(),
            "monthly_cap_thb": self.monthly_cap_thb,
            "spent_thb": spent_thb,
            "remaining_thb": remaining_thb,
            "free_tier_only": self.free_tier_only,
            "calls_this_month": int(month["calls"]),
            "max_calls_per_month": self.max_ai_calls_per_month,
            "calls_this_run": self.calls_this_run,
        }

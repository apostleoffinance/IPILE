from datetime import date as Date
from typing import Any

from pydantic import BaseModel

from app.schemas.money import MoneySigned


class CashFlowDayOut(BaseModel):
    date: Date
    income: MoneySigned
    expenses: MoneySigned
    giving: MoneySigned
    transfers_net: MoneySigned
    net: MoneySigned
    closing_cash: MoneySigned


class CashFlowOut(BaseModel):
    period_start: Date
    period_end: Date
    opening_cash: MoneySigned
    closing_cash: MoneySigned
    income: MoneySigned
    expenses: MoneySigned
    giving: MoneySigned
    transfers_net: MoneySigned
    surplus: MoneySigned
    daily: list[CashFlowDayOut]


class CashFlowForecastOut(BaseModel):
    source: str
    currency: str
    as_of: Date
    horizon_days: int
    horizon_end: Date
    opening_cash: MoneySigned
    opening_safe_to_spend: MoneySigned
    projected_closing_cash: MoneySigned
    projected_closing_safe_to_spend: MoneySigned
    projected_closing_after_minimum_buffer: MoneySigned
    lowest_projected_cash: MoneySigned
    lowest_projected_safe_to_spend: MoneySigned
    lowest_projected_after_minimum_buffer: MoneySigned
    funding_shortfall: bool
    minimum_buffer_breached: bool
    event_count: int
    event_totals: dict[str, MoneySigned]
    monthly: list[dict[str, Any]]
    timeline: list[dict[str, Any]]
    timeline_truncated: bool
    safe_to_spend_context: dict[str, Any]
    contributions: dict[str, Any]
    coverage: dict[str, Any]
    warnings: list[str]
    read_only: bool
    persisted: bool

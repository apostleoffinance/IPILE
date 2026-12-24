"""Read-only, deterministic financial intelligence payload for the governed assistant."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.household import Household
from app.money import format_money, quantize_money
from app.services.allocations import period_bounds
from app.services.health import compute_household_health, gather_period_activity, serialize_health


def build_financial_intelligence(
    db: Session, household: Household, *, today: date | None = None
) -> dict:
    """Return verified household health and cash-flow facts without persisting snapshots."""
    today = today or date.today()
    start, end = period_bounds(household, today)
    health_result, health_start, health_end = compute_household_health(db, household, today)
    activity = gather_period_activity(db, household, start, end)
    income = quantize_money(activity["income"])
    surplus = quantize_money(activity["surplus"])
    surplus_ratio = (
        quantize_money(surplus / income) if income > Decimal("0.00") else None
    )
    if income <= Decimal("0.00"):
        status = "no_recognized_income"
    elif surplus < Decimal("0.00"):
        status = "negative"
    elif surplus == Decimal("0.00"):
        status = "break_even"
    else:
        status = "positive"

    return {
        "currency": household.base_currency,
        "as_of": today.isoformat(),
        "financial_health": {
            **serialize_health(health_result, health_start, health_end),
            "source": "IPILE_deterministic_health_engine",
        },
        "cash_flow": {
            "period_start": start.isoformat(),
            "period_end": end.isoformat(),
            "income": format_money(income),
            "expenses": format_money(activity["expenses"]),
            "giving": format_money(activity["giving"]),
            "debt_reduction": format_money(activity["debt_reduction"]),
            "surplus": format_money(surplus),
            "savings": format_money(activity["savings"]),
            "investments": format_money(activity["investments"]),
            "surplus_ratio": format_money(surplus_ratio) if surplus_ratio is not None else None,
            "status": status,
            "source": "IPILE_period_activity_engine",
        },
        "calculation_policy": {
            "financial_values_are_deterministic": True,
            "llm_calculations_are_authoritative": False,
            "read_only": True,
            "persisted": False,
        },
    }

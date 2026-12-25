from uuid import UUID

from pydantic import BaseModel, field_validator

from app.schemas.money import MoneyAmount, MoneySigned


class SafeToSpendComponents(BaseModel):
    liquid_cash: MoneySigned
    expected_income: MoneySigned
    expected_contributions: MoneySigned
    committed_obligations: MoneySigned
    upcoming_bills: MoneySigned
    sinking_fund_requirements: MoneySigned
    protected_savings: MoneySigned
    protected_cash_held: MoneySigned
    remaining_mandatory_allocations: MoneySigned
    future_unfunded_obligations: MoneySigned
    horizon_unfunded_obligations: MoneySigned
    horizon_sinking_fund_requirements: MoneySigned
    horizon_upcoming_bills: MoneySigned
    pending_transactions: MoneySigned


class SafeToSpendOut(BaseModel):
    currency: str
    current: MoneySigned
    period: MoneySigned
    forecast: MoneySigned
    horizon_days: int
    minimum_buffer_amount: MoneyAmount
    components: SafeToSpendComponents


class PurchaseCheckIn(BaseModel):
    amount: MoneyAmount
    category_id: UUID | None = None
    account_id: UUID | None = None

    @field_validator("amount")
    @classmethod
    def amount_must_be_positive(cls, value):
        if value <= 0:
            raise ValueError("Purchase amount must be greater than zero.")
        return value


class PurchaseCheckImpact(BaseModel):
    current_sts_before: MoneySigned
    current_sts_after: MoneySigned
    period_sts_after: MoneySigned
    forecast_sts_after: MoneySigned
    minimum_buffer: MoneyAmount
    expected_contributions_excluded_from_current: MoneySigned


class PurchaseCheckOut(BaseModel):
    amount: MoneyAmount
    affordable: bool
    severity: str
    decision: str
    reasons: list[str]
    impact: PurchaseCheckImpact
    remaining_current_sts: MoneySigned
    obligations_affected: list[str]
    buffer_breached: bool
    recommended_action: str

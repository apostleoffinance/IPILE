from decimal import Decimal, InvalidOperation
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.money import MoneySigned


class SimulationIn(BaseModel):
    name: str = Field(default="Scenario", min_length=1, max_length=100)
    monthly_income: MoneySigned | None = None
    income_change_rate: str = "0"
    contribution_change_rate: str = "0"
    annual_income_growth_rate: str = "0"
    annual_expense_inflation_rate: str = "0"
    annual_investment_return_rate: str = "0"
    debt_strategy: Literal["snowball", "avalanche"] = "avalanche"
    debt_extra_payment: MoneySigned = Decimal("0.00")
    expense_category_deltas: dict[str, str] = Field(default_factory=dict)
    obligation_deltas: dict[str, str] = Field(default_factory=dict)
    investment_override: MoneySigned | None = None
    unexpected_expense: MoneySigned | None = None
    unexpected_expense_month: int = Field(default=1, ge=1, le=120)
    horizon_months: int = Field(default=12, ge=1, le=120)

    @model_validator(mode="after")
    def shock_month_must_fit_horizon(self):
        if (
            self.unexpected_expense is not None
            and self.unexpected_expense_month > self.horizon_months
        ):
            raise ValueError("Unexpected expense month must be within the projection horizon.")
        return self

    @field_validator(
        "monthly_income",
        "investment_override",
        "unexpected_expense",
        "debt_extra_payment",
    )
    @classmethod
    def hypothetical_amounts_must_be_non_negative(cls, value):
        if value is not None and value < 0:
            raise ValueError("Scenario amounts cannot be negative.")
        return value

    @field_validator(
        "income_change_rate",
        "contribution_change_rate",
        "annual_income_growth_rate",
        "annual_expense_inflation_rate",
        "annual_investment_return_rate",
    )
    @classmethod
    def validate_income_change_rates(cls, value):
        try:
            rate = Decimal(value)
        except InvalidOperation as exc:
            raise ValueError("Income change rates must be decimals.") from exc
        if not rate.is_finite() or rate < -1 or rate > 1:
            raise ValueError("Rates must be finite and between -1 and 1.")
        return value

    @field_validator("expense_category_deltas", "obligation_deltas")
    @classmethod
    def validate_scenario_deltas(cls, values):
        for key, raw in values.items():
            try:
                rate = Decimal(raw)
            except InvalidOperation as exc:
                raise ValueError(f"Scenario delta for {key} must be a decimal.") from exc
            if not rate.is_finite() or rate < -1:
                raise ValueError("Scenario deltas cannot reduce amounts below zero.")
        return values


class MonthOut(BaseModel):
    month_index: int
    income: MoneySigned
    contributions: MoneySigned
    debt_payments: MoneySigned
    debt_interest: MoneySigned
    expenses: MoneySigned = Decimal("0.00")
    debt_balance: MoneySigned = Decimal("0.00")
    surplus: MoneySigned
    cash: MoneySigned
    emergency: MoneySigned
    investments: MoneySigned
    net_worth: MoneySigned
    forecast_sts: MoneySigned
    cash_flow: str
    obligations: str
    emergency_fund: str
    investments_status: str
    safe_to_spend: str
    net_worth_delta: MoneySigned


class SimulationRunOut(BaseModel):
    id: UUID
    household_id: UUID
    name: str
    parameters: dict
    status: str
    months: list[MonthOut]
    baseline_months: list[MonthOut]
    summary: MonthOut
    baseline_summary: MonthOut

    model_config = {"from_attributes": True}

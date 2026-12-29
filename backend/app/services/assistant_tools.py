"""Allowlisted, read-only tools for the governed IPÌLẸ̀ assistant.

The model may propose a tool name and JSON arguments. This module validates the
name, role and arguments before dispatch. It never accepts arbitrary callables,
SQL, URLs, shell commands or model-provided identifiers as executable code.
"""
from __future__ import annotations

from datetime import date
import json
from decimal import Decimal, InvalidOperation
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.orm import Session

from app.api.deps import HouseholdContext
from app.money import format_money, quantize_money
from app.services.allocation_engine import AllocationResult
from app.services.allocations import active_rules, compute_allocation, period_bounds
from app.services.assistant_scenario_simulation import simulate_time_aware_safe_to_spend
from app.services.cash_flow_forecast import build_cash_flow_forecast, build_cash_flow_forecast_analysis_input
from app.services.forecast_intelligence import analyze_forecast_intelligence
from app.services.financial_context import build_financial_context, build_provider_context
from app.services.financial_intelligence_context import build_financial_intelligence
from app.services.safe_to_spend import compute_safe_to_spend
from app.services.privacy_gateway import (
    PrivacyPolicyError,
    authorize_context,
    sanitize_provider_context,
)

MAX_HYPOTHETICAL_INCOME = Decimal("1000000000000.00")
MAX_HYPOTHETICAL_EXPENSE = Decimal("1000000000000.00")
MAX_ALLOCATION_RULES = 50

SECTION_TO_TOOL = {
    "get_financial_summary": "summary",
    "get_financial_intelligence": "summary",
    "get_cash_flow_forecast": "summary",
    "get_forecast_intelligence": "summary",
    "get_safe_to_spend": "summary",
    "get_budgets": "budgets",
    "get_upcoming_obligations": "obligations",
    "get_savings_funds_and_goals": "savings_goals",
    "get_allocation_rules": "allocations",
    "get_visible_accounts": "accounts",
    "get_valid_transaction_categories": "categories",
}

OWNER_PARTNER_TOOLS = frozenset({
    "get_safe_to_spend",
    "get_allocation_rules",
    "get_financial_intelligence",
    "get_cash_flow_forecast",
    "get_forecast_intelligence",
    "get_financial_health",
    "simulate_safe_to_spend",
    "preview_allocation",
})


class EmptyArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SafeToSpendSimulationArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_type: Literal["expense", "income"]
    amount: str = Field(min_length=1, max_length=32)
    effective_date: date | None = None
    recurrence: Literal["once", "weekly", "monthly", "yearly"] = "once"
    recurrence_count: int = Field(default=1, ge=1, le=24)


class CashFlowForecastArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")

    horizon_days: Literal[7, 30, 60, 90, 180, 365] = 90


class ForecastIntelligenceArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")

    horizon_days: Literal[7, 30, 60, 90, 180, 365] = 90
    include_trends: bool = True
    include_recommendations: bool = True


class AllocationPreviewArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")

    income_mode: Literal["recognized", "hypothetical"] = "recognized"
    hypothetical_income: str | None = Field(default=None, max_length=32)


TOOL_NAMES = frozenset(
    (*SECTION_TO_TOOL, "get_financial_health", "simulate_safe_to_spend", "preview_allocation")
)


def _tool_parameters(name: str) -> dict[str, Any]:
    """Return the provider schema for one allowlisted assistant tool."""
    if name == "preview_allocation":
        return {
            "type": "object",
            "properties": {
                "income_mode": {
                    "type": "string",
                    "enum": ["recognized", "hypothetical"],
                },
                "hypothetical_income": {
                    "type": ["string", "null"],
                    "description": "Required only when income_mode is hypothetical.",
                },
            },
            "additionalProperties": False,
        }
    if name == "get_forecast_intelligence":
        return {
            "type": "object",
            "properties": {
                "horizon_days": {"type": "integer", "enum": [7, 30, 60, 90, 180, 365]},
                "include_trends": {"type": "boolean"},
                "include_recommendations": {"type": "boolean"},
            },
            "additionalProperties": False,
        }
    if name == "get_cash_flow_forecast":
        return {
            "type": "object",
            "properties": {
                "horizon_days": {
                    "type": "integer",
                    "enum": [7, 30, 60, 90, 180, 365],
                }
            },
            "additionalProperties": False,
        }
    if name == "simulate_safe_to_spend":
        return {
            "type": "object",
            "properties": {
                "scenario_type": {
                    "type": "string",
                    "enum": ["expense", "income"],
                },
                "amount": {
                    "type": "string",
                    "description": (
                        "Non-negative decimal amount per occurrence in household base currency."
                    ),
                },
                "effective_date": {
                    "type": "string",
                    "format": "date",
                    "description": (
                        "Optional ISO date when the first scenario event occurs; defaults to today."
                    ),
                },
                "recurrence": {
                    "type": "string",
                    "enum": ["once", "weekly", "monthly", "yearly"],
                    "description": "Frequency of the hypothetical event.",
                },
                "recurrence_count": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 24,
                    "description": (
                        "Number of occurrences, including the first; recurring scenarios require at least two."
                    ),
                },
            },
            "required": ["scenario_type", "amount"],
            "additionalProperties": False,
        }
    return {"type": "object", "properties": {}, "additionalProperties": False}


def tool_catalog() -> list[dict[str, Any]]:
    """Return the fixed tool contract suitable for provider tool/function schemas."""
    descriptions = {
        "get_financial_summary": "Read verified household or member-visible financial summary.",
        "get_financial_intelligence": (
            "Read deterministic household financial health and "
            "current-period cash-flow intelligence."
        ),
        "get_forecast_intelligence": (
            "Read deterministic forecast risks, evidence-linked explanations, coverage limitations and optional recommendations. "
            "Owner/partner only, read-only, no financial execution."
        ),
        "get_cash_flow_forecast": (
            "Read a dated household cash-flow forecast with recurring income, bills, obligations, "
            "contribution schedules, monthly rollups, projected cash and Safe-to-Spend. "
            "Read-only; undated income run-rates are not assigned invented dates."
        ),
        "get_financial_health": (
            "Read the complete deterministic household financial health score, rating, period, "
            "every weighted component, component status, reason, inputs and assessment coverage."
        ),
        "simulate_safe_to_spend": (
            "Run a date-aware read-only hypothetical income or expense scenario. Supports "
            "immediate or future-dated one-off and recurring events, applies known household "
            "obligations and scheduled bills chronologically, and never changes live records."
        ),
        "get_safe_to_spend": (
            "Read deterministic current, period and 90-day Safe-to-Spend with its verified cash, "
            "protection, pending outflow, obligation, bill, allocation and fund components."
        ),
        "get_budgets": "Read budgets visible to the authenticated household role.",
        "get_upcoming_obligations": "Read obligations visible to the authenticated household role.",
        "get_savings_funds_and_goals": "Read visible savings funds and goals.",
        "get_allocation_rules": "Read active household allocation rules and latest run.",
        "get_visible_accounts": "Read accounts visible to the authenticated household role.",
        "get_valid_transaction_categories": "Read household transaction categories.",
        "preview_allocation": "Run a deterministic, non-persisting allocation preview.",
    }
    return [
        {
            "name": name,
            "description": descriptions[name],
            "parameters": _tool_parameters(name),
        }
        for name in sorted(TOOL_NAMES)
    ]

def _parse_hypothetical_income(raw: str | None) -> Decimal:
    if raw is None:
        raise ValueError("Provide a hypothetical income amount to preview this allocation.")
    try:
        amount = Decimal(raw)
    except (InvalidOperation, TypeError) as exc:
        raise ValueError("Hypothetical income must be a valid decimal amount.") from exc
    if not amount.is_finite() or amount < 0 or amount > MAX_HYPOTHETICAL_INCOME:
        raise ValueError("Hypothetical income must be between 0 and 1,000,000,000,000.")
    return quantize_money(amount)


def _serialize_allocation(result: AllocationResult, start: date, end: date, currency: str) -> dict:
    return {
        "period_start": start.isoformat(),
        "period_end": end.isoformat(),
        "currency": currency,
        "recognized_income": format_money(result.recognized_income),
        "total_allocated": format_money(result.total_allocated),
        "surplus": format_money(result.surplus),
        "lines": [
            {
                "name": line.name,
                "requested": format_money(line.requested),
                "allocated": format_money(line.amount),
                "destination_type": line.destination_type,
                "mandatory": line.mandatory,
                "funded": line.funded,
            }
            for line in result.lines
        ],
        "unfunded_mandatory": [
            {
                "name": line.name,
                "requested": format_money(line.requested),
                "allocated": format_money(line.amount),
            }
            for line in result.unfunded_mandatory
        ],
        "calculation": "IPILE_allocation_engine",
        "persisted": False,
    }


def _verify_caller(ctx: HouseholdContext) -> None:
    """Fail closed if the supplied context is not a live household membership."""
    if (
        ctx.member is None
        or ctx.user is None
        or ctx.member.household_id != ctx.household.id
        or ctx.member.deleted_at is not None
        or ctx.member.user_id != ctx.user.id
        or ctx.member.role != ctx.role
        or ctx.user.status != "active"
        or ctx.household.deleted_at is not None
    ):
        raise PrivacyPolicyError("Authenticated household membership could not be verified.")
    authorize_context(role=ctx.role, intent="financial_question", requested_sections={"summary"})



def _bounded_forecast_intelligence(payload: dict[str, Any], *, max_bytes: int = 12_000) -> dict[str, Any]:
    """Keep the provider result under budget without retaining orphaned advice."""
    result = dict(payload)
    result["truncation"] = {"truncated": False, "risks_omitted": 0, "evidence_omitted": 0}
    def encode() -> bytes:
        return json.dumps(result, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    if len(encode()) <= max_bytes:
        return result

    original_risks = list(result.get("risks") or [])
    rank = {"critical": 0, "high": 1, "warning": 2, "info": 3, "low": 4}
    ordered = sorted(original_risks, key=lambda row: (rank.get(row.get("severity"), 9), row.get("rule_code", "")))
    kept = list(ordered)
    while kept and len(encode()) > max_bytes:
        # Drop lowest-priority findings first; coverage limitations remain last to drop.
        removable = next((row for row in reversed(kept) if row.get("rule_code") != "FORECAST_COVERAGE_LIMITATION_V1"), kept[-1])
        kept.remove(removable)
        result["risks"] = kept
        kept_refs = {row.get("risk_ref") for row in kept}
        result["recommendations"] = [
            item for item in (result.get("recommendations") or [])
            if item.get("triggered_by_risk_ref") in kept_refs
        ]
        required_refs = {ref for row in kept for ref in row.get("evidence_refs", [])}
        result["evidence"] = [item for item in (result.get("evidence") or []) if item.get("evidence_ref") in required_refs or item.get("evidence_type") == "forecast_summary"]
        result["truncation"] = {
            "truncated": True,
            "risks_omitted": len(original_risks) - len(kept),
            "evidence_omitted": max(0, len(payload.get("evidence", [])) - len(result["evidence"])),
        }
    if len(encode()) > max_bytes:
        raise ValueError("Forecast intelligence exceeds the safe provider payload budget.")
    return result


def execute_assistant_tool(
    db: Session,
    ctx: HouseholdContext,
    *,
    tool_name: str,
    arguments: dict[str, Any] | None = None,
    today: date | None = None,
) -> dict[str, Any]:
    """Validate and execute exactly one allowlisted read-only tool."""
    if tool_name not in TOOL_NAMES:
        raise PrivacyPolicyError("Unsupported assistant tool.")
    _verify_caller(ctx)
    if tool_name in OWNER_PARTNER_TOOLS and ctx.role not in {"owner", "partner"}:
        raise PrivacyPolicyError("This assistant tool is not available to your household role.")

    raw_args = arguments or {}
    try:
        if tool_name == "preview_allocation":
            parsed = AllocationPreviewArguments.model_validate(raw_args)
        elif tool_name == "simulate_safe_to_spend":
            parsed = SafeToSpendSimulationArguments.model_validate(raw_args)
        elif tool_name == "get_cash_flow_forecast":
            parsed = CashFlowForecastArguments.model_validate(raw_args)
        elif tool_name == "get_forecast_intelligence":
            parsed = ForecastIntelligenceArguments.model_validate(raw_args)
        else:
            parsed = EmptyArguments.model_validate(raw_args)
    except ValidationError as exc:
        raise ValueError("Invalid assistant tool arguments.") from exc

    if tool_name == "simulate_safe_to_spend":
        today = today or date.today()
        try:
            amount = Decimal(parsed.amount)
        except (InvalidOperation, TypeError) as exc:
            raise ValueError("Simulation amount must be a valid decimal amount.") from exc
        if not amount.is_finite() or amount < 0 or amount > MAX_HYPOTHETICAL_EXPENSE:
            raise ValueError("Simulation amount must be between 0 and 1,000,000,000,000.")
        if parsed.effective_date is not None and parsed.effective_date < today:
            raise ValueError("Scenario date cannot be in the past.")
        if (parsed.effective_date or today).toordinal() - today.toordinal() > 730:
            raise ValueError("Scenario date must be within the next 730 days.")
        return sanitize_provider_context(
            simulate_time_aware_safe_to_spend(
                db,
                ctx.household,
                scenario_type=parsed.scenario_type,
                amount=quantize_money(amount),
                effective_date=parsed.effective_date or today,
                recurrence=parsed.recurrence,
                recurrence_count=parsed.recurrence_count,
                today=today,
            )
        )

    if tool_name == "get_forecast_intelligence":
        complete = build_cash_flow_forecast_analysis_input(
            db, ctx.household, horizon_days=parsed.horizon_days, today=today
        )
        intelligence = analyze_forecast_intelligence(complete)
        if not parsed.include_trends:
            intelligence["trends"] = []
        if not parsed.include_recommendations:
            intelligence["recommendations"] = []
        return _bounded_forecast_intelligence(sanitize_provider_context(intelligence))

    if tool_name == "get_cash_flow_forecast":
        forecast = build_cash_flow_forecast(
            db, ctx.household, horizon_days=parsed.horizon_days, today=today
        )
        # Keep provider context bounded; the API returns the full event timeline.
        forecast["timeline"] = forecast["timeline"][:12]
        forecast["timeline_truncated"] = forecast["event_count"] > 12
        return sanitize_provider_context(forecast)

    if tool_name == "get_financial_health":
        intelligence = build_financial_intelligence(db, ctx.household, today=today)
        return sanitize_provider_context({
            "financial_health": intelligence["financial_health"],
            "currency": intelligence["currency"],
            "as_of": intelligence["as_of"],
            "read_only": True,
            "persisted": False,
        })

    if tool_name == "preview_allocation":
        today = today or date.today()
        start, end = period_bounds(ctx.household, today)
        if len(active_rules(db, ctx.household.id, start, end)) > MAX_ALLOCATION_RULES:
            raise ValueError("This allocation has too many active rules for an assistant preview.")
        if parsed.income_mode == "hypothetical":
            income = _parse_hypothetical_income(parsed.hypothetical_income)
        else:
            if parsed.hypothetical_income is not None:
                raise ValueError("Do not provide hypothetical_income in recognized mode.")
            income = None
        period, result = compute_allocation(
            db,
            ctx.household,
            today=today,
            income_override=income,
        )
        start, end = period
        return _serialize_allocation(result, start, end, ctx.household.base_currency)

    section = SECTION_TO_TOOL[tool_name]
    context = build_financial_context(
        db,
        ctx,
        intent="financial_question",
        sections={section},
        today=today,
    )
    safe_context = build_provider_context(context)
    if tool_name == "get_safe_to_spend" and ctx.role not in {"owner", "partner"}:
        raise PrivacyPolicyError("Safe-to-Spend is not available for this role.")
    if tool_name == "get_safe_to_spend":
        sts = compute_safe_to_spend(db, ctx.household, today=today)
        start, end = period_bounds(ctx.household, today or date.today())
        c = sts.components
        return sanitize_provider_context({
            **safe_context["facts"],
            "safe_to_spend_breakdown": {
                "currency": sts.currency,
                "as_of": (today or date.today()).isoformat(),
                "period_start": start.isoformat(),
                "period_end": end.isoformat(),
                "current": format_money(sts.current),
                "period": format_money(sts.period),
                "forecast": format_money(sts.forecast),
                "horizon_days": sts.horizon_days,
                "minimum_buffer_amount": format_money(sts.minimum_buffer_amount),
                "components": {
                    "liquid_cash": format_money(c.liquid_cash),
                    "expected_income": format_money(c.expected_income),
                    "expected_contributions": format_money(c.expected_contributions),
                    "committed_obligations_due_or_overdue": format_money(c.committed_obligations),
                    "upcoming_bills": format_money(c.upcoming_bills),
                    "sinking_fund_requirements": format_money(c.sinking_fund_requirements),
                    "protected_savings": format_money(c.protected_savings),
                    "protected_cash_held_and_deducted": format_money(c.protected_cash_held),
                    "remaining_mandatory_allocations": format_money(c.remaining_mandatory_allocations),
                    "future_unfunded_obligations_in_period": format_money(c.future_unfunded_obligations),
                    "unfunded_obligations_in_90_day_horizon": format_money(c.horizon_unfunded_obligations),
                    "sinking_fund_requirements_in_90_day_horizon": format_money(c.horizon_sinking_fund_requirements),
                    "upcoming_bills_in_90_day_horizon": format_money(c.horizon_upcoming_bills),
                    "pending_outbound_transactions": format_money(c.pending_transactions),
                },
                "current_formula": "liquid_cash - committed_obligations_due_or_overdue - pending_outbound_transactions - protected_cash_held_in_spendable_accounts",
                "period_formula": "current + remaining_expected_income - remaining_mandatory_allocations - future_unfunded_obligations - remaining_protected_fund_contributions - upcoming_bills",
                "forecast_formula": "projected_liquid_cash - projected_commitments - minimum_buffer",
                "source": "IPILE_safe_to_spend_engine",
                "read_only": True,
            },
        })
    if tool_name == "get_financial_intelligence":
        intelligence = build_financial_intelligence(db, ctx.household, today=today)
        return sanitize_provider_context({
            "financial_context": safe_context["facts"],
            "intelligence": intelligence,
        })
    return safe_context["facts"]


def tool_catalog_for_role(role: str) -> list[dict[str, Any]]:
    """Return only tools the authenticated role is permitted to invoke."""
    if role not in {"owner", "partner", "member", "viewer", "advisor"}:
        raise PrivacyPolicyError("This household role cannot access assistant tools.")
    catalog = tool_catalog()
    if role not in {"owner", "partner"}:
        catalog = [item for item in catalog if item["name"] not in OWNER_PARTNER_TOOLS]
    return catalog


"""Role-aware, read-only financial context assembly for IPÌLẸ̀ Intelligence."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from app.api.deps import HouseholdContext
from app.models.account import Account
from app.models.budget import Budget
from app.models.category import Category
from app.models.fund import SinkingFund
from app.models.goal import Goal
from app.models.obligation import Obligation
from app.models.transaction import Transaction
from app.money import format_money, quantize_money
from app.services.allocations import (
    active_rules,
    latest_run,
    period_bounds,
    recognized_income,
    serialize_run,
)
from app.services.budgets import serialize_budget
from app.services.currencies import amount_in_base_currency, transaction_amount_in_base
from app.services.finance_access import account_visibility, transaction_visibility
from app.services.privacy_gateway import (
    PrivacyPolicyError,
    authorize_context,
    sanitize_provider_context,
)
from app.services.safe_to_spend import compute_safe_to_spend

MAX_CONTEXT_ITEMS = 12
ACTIVE_TX = ("cleared", "reconciled")


class FinancialFact(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: Any
    currency: str | None
    scope: Literal["household", "member_visible", "shared_only"]
    as_of: date
    source: str
    value_type: Literal["actual", "expected", "forecast", "user_provided"] = "actual"


class FinancialContextPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid")

    read_only: Literal[True]
    writes_allowed: Literal[False]
    source_of_truth: Literal["IPILE_domain_services"]


class FinancialContextProvenance(BaseModel):
    model_config = ConfigDict(extra="forbid")

    context_engine: Literal["financial_context_v1"]
    generated_at: date
    sections: list[str]


class FinancialContextEnvelope(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["1"]
    intent: Literal["financial_question", "transaction_draft", "allocation_preview"]
    scope: Literal["household", "member_visible", "shared_only"]
    currency: str
    as_of: date
    facts: dict[str, Any]
    policy: FinancialContextPolicy
    provenance: FinancialContextProvenance


def _fact(
    value: Any,
    *,
    source: str,
    currency: str | None,
    scope: str,
    as_of: date,
    value_type: str = "actual",
) -> dict[str, Any]:
    return FinancialFact(
        value=value,
        currency=currency,
        scope=scope,
        as_of=as_of,
        source=source,
        value_type=value_type,
    ).model_dump(mode="json")


def _visible_financial_summary(
    db: Session, ctx: HouseholdContext, today: date, scope: str
) -> dict[str, Any]:
    household = ctx.household
    accounts_query = db.query(Account).filter(
        Account.household_id == household.id,
        Account.deleted_at.is_(None),
        Account.status == "active",
    )
    accounts = account_visibility(accounts_query, Account, ctx).all()
    visible_ids = [row.id for row in accounts]
    cash = Decimal("0.00")
    account_types: dict[str, int] = {}
    for account in accounts:
        account_types[account.type] = account_types.get(account.type, 0) + 1
        if account.type in {"bank", "cash", "wallet", "savings"}:
            cash += amount_in_base_currency(
                db, household, Decimal(str(account.available_balance)),
                account.currency, today,
            )
    start, _end = period_bounds(household, today)
    tx_query = db.query(Transaction).filter(
        Transaction.household_id == household.id,
        Transaction.deleted_at.is_(None),
        Transaction.status.in_(ACTIVE_TX),
        Transaction.date >= start,
        Transaction.date <= today,
    )
    tx_query = transaction_visibility(tx_query, Transaction, ctx)
    if visible_ids:
        rows = tx_query.filter(Transaction.account_id.in_(visible_ids)).all()
    else:
        rows = []
    income = sum(
        (transaction_amount_in_base(row, household.base_currency)
         for row in rows if row.type == "income"),
        Decimal("0.00"),
    )
    expenses = sum(
        (transaction_amount_in_base(row, household.base_currency)
         for row in rows if row.type in {"expense", "giving", "debt_payment", "investment"}),
        Decimal("0.00"),
    )
    return {
        "period_start": start.isoformat(),
        "period_end": today.isoformat(),
        "visible_account_count": len(accounts),
        "account_types": account_types,
        "cash_total": _fact(
            format_money(quantize_money(cash)), source="visible_account_balances",
            currency=household.base_currency, scope=scope, as_of=today,
        ),
        "income": _fact(
            format_money(quantize_money(income)), source="visible_transactions",
            currency=household.base_currency, scope=scope, as_of=today,
        ),
        "expenses": _fact(
            format_money(quantize_money(expenses)), source="visible_transactions",
            currency=household.base_currency, scope=scope, as_of=today,
        ),
    }


def build_financial_context(
    db: Session,
    ctx: HouseholdContext,
    *,
    intent: str = "financial_question",
    sections: set[str] | None = None,
    today: date | None = None,
) -> dict[str, Any]:
    """Build minimal verified context under the authenticated household policy.

    This function is read-only: it never creates snapshots, allocation runs,
    audit rows, or ledger records.
    """
    today = today or date.today()
    household = ctx.household
    if (
        ctx.member is None
        or ctx.user is None
        or ctx.member.household_id != household.id
        or ctx.member.deleted_at is not None
        or ctx.member.user_id != ctx.user.id
        or ctx.member.role != ctx.role
        or ctx.user.status != "active"
        or household.deleted_at is not None
    ):
        raise PrivacyPolicyError("Authenticated household membership could not be verified.")
    decision = authorize_context(
        role=ctx.role, intent=intent, requested_sections=sections or {"summary"}
    )
    scope = decision.scope
    requested = decision.allowed_sections
    facts: dict[str, Any] = {}
    if "summary" in requested:
        facts["summary"] = _visible_financial_summary(db, ctx, today, scope)

    if scope == "household" and "summary" in requested:
        sts = compute_safe_to_spend(db, household, today=today)
        facts["summary"]["safe_to_spend"] = _fact(
            {
                "current": format_money(sts.current),
                "period": format_money(sts.period),
                "forecast": format_money(sts.forecast),
                "horizon_days": sts.horizon_days,
            },
            source="safe_to_spend_engine", currency=household.base_currency,
            scope="household", as_of=today, value_type="forecast",
        )
        period_start, period_end = period_bounds(household, today)
        income = recognized_income(db, household.id, period_start, period_end)
        facts["summary"]["recognized_income"] = _fact(
            format_money(income), source="allocation_income_engine",
            currency=household.base_currency, scope="household", as_of=today,
        )

    if "budgets" in requested:
        query = db.query(Budget).filter(
            Budget.household_id == household.id,
            Budget.deleted_at.is_(None),
            Budget.status == "active",
        )
        if scope != "household":
            if ctx.role == "member":
                query = query.filter(
                    or_(Budget.member_id.is_(None), Budget.member_id == ctx.member.id)
                )
            else:
                query = query.filter(Budget.member_id.is_(None))
        rows = query.order_by(Budget.start_date.desc()).limit(MAX_CONTEXT_ITEMS).all()
        facts["budgets"] = [
            {
                "name": snap.name,
                "period_start": row.start_date.isoformat(),
                "period_end": row.end_date.isoformat(),
                "allocated": _fact(
                    format_money(snap.allocated_total), source="budget_service",
                    currency=household.base_currency, scope=scope, as_of=today,
                ),
                "spent": _fact(
                    format_money(snap.spent_total), source="budget_service",
                    currency=household.base_currency, scope=scope, as_of=today,
                ),
                "remaining": _fact(
                    format_money(snap.remaining_total), source="budget_service",
                    currency=household.base_currency, scope=scope, as_of=today,
                ),
            }
            for row in rows
            for snap in [serialize_budget(db, row)]
        ]

    if "obligations" in requested:
        query = db.query(Obligation).filter(
            Obligation.household_id == household.id,
            Obligation.deleted_at.is_(None),
            Obligation.status == "active",
        )
        if scope != "household":
            if ctx.role == "member":
                query = query.filter(
                    or_(
                        Obligation.beneficiary_member_id.is_(None),
                        Obligation.beneficiary_member_id == ctx.member.id,
                    )
                )
            else:
                query = query.filter(Obligation.beneficiary_member_id.is_(None))
        rows = query.order_by(Obligation.next_due_date).limit(MAX_CONTEXT_ITEMS).all()
        facts["obligations"] = [
            {
                "name": row.name,
                "amount": _fact(
                    format_money(quantize_money(Decimal(str(row.amount)))),
                    source="obligation_service", currency=row.currency,
                    scope=scope, as_of=today, value_type="expected",
                ),
                "next_due_date": row.next_due_date.isoformat(),
                "frequency": row.frequency,
                "priority": row.priority,
            }
            for row in rows
        ]

    if "savings_goals" in requested:
        visible_account_ids = {
            row.id for row in account_visibility(
                db.query(Account).filter(
                    Account.household_id == household.id,
                    Account.deleted_at.is_(None),
                    Account.status == "active",
                ), Account, ctx
            ).all()
        }
        funds_query = db.query(SinkingFund).filter(
            SinkingFund.household_id == household.id,
            SinkingFund.deleted_at.is_(None),
            SinkingFund.status == "active",
        )
        if scope != "household":
            visible_obligations_query = db.query(Obligation).filter(
                Obligation.household_id == household.id,
                Obligation.deleted_at.is_(None),
                Obligation.status == "active",
            )
            if ctx.role == "member":
                visible_obligations_query = visible_obligations_query.filter(
                    or_(
                        Obligation.beneficiary_member_id.is_(None),
                        Obligation.beneficiary_member_id == ctx.member.id,
                    )
                )
            else:
                visible_obligations_query = visible_obligations_query.filter(
                    Obligation.beneficiary_member_id.is_(None)
                )
            visible_obligation_ids = {
                row.id for row in visible_obligations_query.all()
            }
            funds_query = funds_query.filter(
                and_(
                    # A record with no ownership link cannot be proven shared.
                    # Require at least one visible account/obligation link.
                    or_(
                        SinkingFund.account_id.in_(visible_account_ids),
                        SinkingFund.obligation_id.in_(visible_obligation_ids),
                    ),
                    or_(
                        SinkingFund.account_id.is_(None),
                        SinkingFund.account_id.in_(visible_account_ids),
                    ),
                    or_(
                        SinkingFund.obligation_id.is_(None),
                        SinkingFund.obligation_id.in_(visible_obligation_ids),
                    ),
                )
            )
        funds = funds_query.order_by(SinkingFund.name).limit(MAX_CONTEXT_ITEMS).all()
        goals_query = db.query(Goal).filter(
            Goal.household_id == household.id,
            Goal.deleted_at.is_(None),
            Goal.status == "active",
        )
        if scope != "household":
            goals_query = goals_query.filter(
                and_(
                    # A record with no ownership link cannot be proven shared.
                    # Require at least one account link visible to this member.
                    or_(
                        Goal.account_id.in_(visible_account_ids),
                        Goal.funding_source_account_id.in_(visible_account_ids),
                    ),
                    or_(
                        Goal.account_id.is_(None),
                        Goal.account_id.in_(visible_account_ids),
                    ),
                    or_(
                        Goal.funding_source_account_id.is_(None),
                        Goal.funding_source_account_id.in_(visible_account_ids),
                    ),
                )
            )
        goals = goals_query.order_by(Goal.priority, Goal.name).limit(MAX_CONTEXT_ITEMS).all()
        facts["savings_goals"] = {
            "funds": [
                {
                    "name": row.name,
                    "current": _fact(
                        format_money(quantize_money(Decimal(str(row.current_amount)))),
                        source="sinking_fund", currency=household.base_currency,
                        scope=scope, as_of=today,
                    ),
                    "target": _fact(
                        format_money(quantize_money(Decimal(str(row.target_amount)))),
                        source="sinking_fund", currency=household.base_currency,
                        scope=scope, as_of=today,
                    ),
                    "target_date": row.target_date.isoformat() if row.target_date else None,
                }
                for row in funds
            ],
            "goals": [
                {
                    "name": row.name,
                    "type": row.type,
                    "current": _fact(
                        format_money(quantize_money(Decimal(str(row.current_amount)))),
                        source="goal_service", currency=household.base_currency,
                        scope=scope, as_of=today,
                    ),
                    "target": _fact(
                        format_money(quantize_money(Decimal(str(row.target_amount)))),
                        source="goal_service", currency=household.base_currency,
                        scope=scope, as_of=today,
                    ),
                    "deadline": row.deadline.isoformat() if row.deadline else None,
                }
                for row in goals
            ],
        }

    if scope == "household" and "allocations" in requested:
        start, end = period_bounds(household, today)
        rules = active_rules(db, household.id, start, end)
        latest = latest_run(db, household.id)
        latest_snapshot = serialize_run(db, latest) if latest is not None else None
        latest_run_context = None
        if latest_snapshot is not None:
            latest_run_context = {
                "period_start": latest_snapshot.period_start.isoformat(),
                "period_end": latest_snapshot.period_end.isoformat(),
                "recognized_income": format_money(latest_snapshot.recognized_income),
                "total_allocated": format_money(latest_snapshot.total_allocated),
                "surplus": format_money(latest_snapshot.surplus),
                "lines": [
                    {
                        "name": line.name,
                        "requested": format_money(line.requested_amount),
                        "allocated": format_money(line.amount),
                        "destination_type": line.destination_type,
                        "mandatory": line.mandatory,
                        "funded": line.funded,
                    }
                    for line in latest_snapshot.lines[:MAX_CONTEXT_ITEMS]
                ],
            }
        facts["allocations"] = _fact(
            {
                "active_rules": [
                    {
                        "name": row.name,
                        "type": row.type,
                        "basis": row.basis,
                        "rate": str(row.rate) if row.rate is not None else None,
                        "amount": format_money(quantize_money(Decimal(str(row.amount))))
                        if row.amount is not None else None,
                        "priority": row.priority,
                        "mandatory": row.mandatory,
                        "destination_type": row.destination_type,
                    }
                    for row in rules[:MAX_CONTEXT_ITEMS]
                ],
                "latest_run": latest_run_context,
            },
            source="allocation_rules_and_latest_run",
            currency=household.base_currency,
            scope="household",
            as_of=today,
        )

    if "accounts" in requested:
        accounts_query = db.query(Account).filter(
            Account.household_id == household.id,
            Account.deleted_at.is_(None),
            Account.status == "active",
        )
        accounts = account_visibility(accounts_query, Account, ctx).all()
        facts["accounts"] = [
            {"name": row.name, "type": row.type, "currency": row.currency}
            for row in accounts[:MAX_CONTEXT_ITEMS]
        ]

    if "categories" in requested:
        categories = (
            db.query(Category)
            .filter(
                Category.household_id == household.id,
                Category.deleted_at.is_(None),
            )
            .order_by(Category.sort_order, Category.name)
            .limit(MAX_CONTEXT_ITEMS)
            .all()
        )
        facts["categories"] = [
            {"name": row.name, "kind": row.kind}
            for row in categories
        ]

    envelope = FinancialContextEnvelope(
        schema_version="1",
        intent=intent,
        scope=scope,
        currency=household.base_currency,
        as_of=today,
        facts=facts,
        policy=FinancialContextPolicy(
            read_only=True,
            writes_allowed=False,
            source_of_truth="IPILE_domain_services",
        ),
        provenance=FinancialContextProvenance(
            context_engine="financial_context_v1",
            generated_at=today,
            sections=sorted(requested),
        ),
    )
    return envelope.model_dump(mode="json")


def build_provider_context(context: dict[str, Any]) -> dict[str, Any]:
    """Validate the envelope and apply final redaction before provider serialization."""
    validated = FinancialContextEnvelope.model_validate(context).model_dump(mode="json")
    safe = sanitize_provider_context(validated)
    if not isinstance(safe, dict) or safe.get("policy", {}).get("writes_allowed") is not False:
        raise PrivacyPolicyError("Provider context failed privacy policy validation.")
    return safe

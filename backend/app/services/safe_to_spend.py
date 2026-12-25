from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.account import Account
from app.models.budget import Budget, BudgetCategory
from app.models.fund import FundContribution, SinkingFund
from app.models.household import Household
from app.models.obligation import Obligation, ObligationOccurrence
from app.models.recurring import RecurringTransaction
from app.models.transaction import Transaction
from app.money import quantize_money
from app.schemas.safe_to_spend import (
    PurchaseCheckImpact,
    PurchaseCheckOut,
    SafeToSpendComponents,
    SafeToSpendOut,
)
from app.services.allocations import (
    compute_allocation,
    expected_income,
    period_bounds,
    recognized_income,
)
from app.services.balances import OUTFLOW_TYPES
from app.services.budgets import category_spent
from app.services.contribution_forecast import contribution_forecast
from app.services.currencies import amount_in_base_currency, transaction_amount_in_base
from app.services.obligation_engine import add_months
from app.services.safe_to_spend_engine import (
    current_safe_to_spend,
    forecast_safe_to_spend,
    period_safe_to_spend,
)
from app.services.safe_to_spend_engine import (
    purchase_check as evaluate_purchase,
)

LIQUID_TYPES = frozenset({"bank", "cash", "wallet"})
OPEN_OCCURRENCE = frozenset({"upcoming", "due", "missed"})
FORECAST_DAYS = 90


def counts_toward_current_sts(account: Account) -> bool:
    if getattr(account, "access_scope", "shared") != "shared":
        return False
    if account.status != "active":
        return False
    if account.type not in LIQUID_TYPES:
        return False
    if getattr(account, "business_id", None) is not None:
        return bool(account.include_in_safe_to_spend)
    return bool(account.include_in_safe_to_spend)


def _accounts(db: Session, household_id: UUID) -> list[Account]:
    return (
        db.query(Account)
        .filter(Account.household_id == household_id, Account.deleted_at.is_(None))
        .all()
    )


def liquid_cash(
    db: Session, household: Household, accounts: list[Account], on_date: date
) -> Decimal:
    total = Decimal("0.00")
    for account in accounts:
        if not counts_toward_current_sts(account):
            continue
        total += amount_in_base_currency(
            db, household, Decimal(str(account.available_balance)),
            account.currency, on_date
        )
    return quantize_money(total)


def protected_in_spendable(
    accounts: list[Account],
    funds: list[SinkingFund],
    db: Session | None = None,
    household: Household | None = None,
    on_date: date | None = None,
) -> Decimal:
    spendable_ids = {
        account.id
        for account in accounts
        if counts_toward_current_sts(account)
    }
    protected_account_ids = {
        account.id
        for account in accounts
        if account.id in spendable_ids and account.is_protected
    }
    total = Decimal("0.00")
    for account in accounts:
        if account.id in protected_account_ids:
            account_amount = Decimal(str(account.available_balance))
            if db is not None and household is not None and on_date is not None:
                account_amount = amount_in_base_currency(
                    db, household, account_amount, account.currency, on_date
                )
            total += account_amount
    for fund in funds:
        if not fund.is_protected or fund.status != "active" or fund.deleted_at is not None:
            continue
        if fund.account_id in spendable_ids and fund.account_id not in protected_account_ids:
            total += Decimal(str(fund.current_amount))
    return quantize_money(total)


def protected_savings(
    accounts: list[Account],
    funds: list[SinkingFund],
    db: Session | None = None,
    household: Household | None = None,
    on_date: date | None = None,
) -> Decimal:
    total = Decimal("0.00")
    for account in accounts:
        if getattr(account, "access_scope", "shared") != "shared" or account.status != "active":
            continue
        if account.is_protected or not account.include_in_safe_to_spend:
            if account.type in {"savings", "investment"} or account.is_protected:
                amount = Decimal(str(account.available_balance))
                if db is not None and household is not None and on_date is not None:
                    amount = amount_in_base_currency(
                        db, household, amount, account.currency, on_date
                    )
                total += amount
    counted_accounts = {
        account.id
        for account in accounts
        if getattr(account, "access_scope", "shared") == "shared"
        and account.status == "active"
        and (account.is_protected or not account.include_in_safe_to_spend)
        and (account.type in {"savings", "investment"} or account.is_protected)
    }
    for fund in funds:
        if not fund.is_protected or fund.status != "active" or fund.deleted_at is not None:
            continue
        if fund.account_id in counted_accounts:
            continue
        total += Decimal(str(fund.current_amount))
    return quantize_money(total)


def unfunded_occurrences(
    db: Session,
    household_id: UUID,
    start: date,
    end: date,
) -> tuple[Decimal, list[ObligationOccurrence]]:
    rows = (
        db.query(ObligationOccurrence)
        .filter(
            ObligationOccurrence.household_id == household_id,
            ObligationOccurrence.status.in_(tuple(OPEN_OCCURRENCE)),
            ObligationOccurrence.due_date >= start,
            ObligationOccurrence.due_date <= end,
        )
        .all()
    )
    total = Decimal("0.00")
    open_rows: list[ObligationOccurrence] = []
    for row in rows:
        gap = quantize_money(Decimal(str(row.amount)) - Decimal(str(row.funded_amount)))
        if gap > 0:
            total += gap
            open_rows.append(row)
    return quantize_money(total), open_rows


def pending_outbound(db: Session, household: Household) -> Decimal:
    rows = (
        db.query(Transaction)
        .filter(
            Transaction.household_id == household.id,
            Transaction.access_scope == "shared",
            Transaction.deleted_at.is_(None),
            Transaction.status == "pending",
            Transaction.type.in_(tuple(OUTFLOW_TYPES)),
        )
        .all()
    )
    amounts = (
        transaction_amount_in_base(row, household.base_currency)
        for row in rows
    )
    return quantize_money(sum(amounts, Decimal("0.00")))


def upcoming_bills(db: Session, household_id: UUID, start: date, end: date) -> Decimal:
    rows = (
        db.query(RecurringTransaction)
        .join(Account, Account.id == RecurringTransaction.account_id)
        .filter(
            RecurringTransaction.household_id == household_id,
            Account.household_id == household_id,
            Account.access_scope == "shared",
            Account.deleted_at.is_(None),
            RecurringTransaction.deleted_at.is_(None),
            RecurringTransaction.is_active.is_(True),
            RecurringTransaction.type.in_(("expense", "giving")),
            RecurringTransaction.next_date >= start,
            RecurringTransaction.next_date <= end,
        )
        .all()
    )
    household = db.query(Household).filter(Household.id == household_id).first()
    if household is None:
        raise ValueError("Household not found for recurring bill calculation.")
    total = sum(
        (
            amount_in_base_currency(
                db, household, Decimal(str(row.amount)), row.currency, row.next_date
            )
            for row in rows
        ),
        Decimal("0.00"),
    )
    return quantize_money(total)


def fund_contribution_remaining(
    db: Session,
    funds: list[SinkingFund],
    start: date,
    end: date,
    skip_ids: set[UUID],
) -> Decimal:
    total = Decimal("0.00")
    for fund in funds:
        if fund.id in skip_ids:
            continue
        if fund.status != "active" or fund.deleted_at is not None or not fund.is_protected:
            continue
        required = quantize_money(Decimal(str(fund.monthly_contribution)))
        posted = (
            db.query(FundContribution)
            .filter(
                FundContribution.fund_id == fund.id,
                FundContribution.date >= start,
                FundContribution.date <= end,
            )
            .all()
        )
        contributed = sum((Decimal(str(row.amount)) for row in posted), Decimal("0.00"))
        gap = required - quantize_money(contributed)
        if gap > 0:
            total += gap
    return quantize_money(total)


def remaining_mandatory_allocations(
    db: Session,
    household: Household,
    recognized: Decimal,
    remaining_expected: Decimal,
    today: date,
) -> Decimal:
    if remaining_expected <= 0:
        (_, _), current = compute_allocation(db, household, today=today)
        return quantize_money(
            sum(
                (line.requested - line.amount for line in current.unfunded_mandatory),
                Decimal("0.00"),
            )
        )
    (_, _), full = compute_allocation(
        db,
        household,
        today=today,
        income_override=quantize_money(recognized + remaining_expected),
    )
    (_, _), current = compute_allocation(db, household, today=today)
    funded = {line.rule_id: line.amount for line in current.lines}
    leftover = Decimal("0.00")
    for line in full.lines:
        if not line.mandatory:
            continue
        already = funded.get(line.rule_id, Decimal("0.00"))
        gap = line.amount - already
        if gap > 0:
            leftover += gap
    return quantize_money(leftover)


def expected_in_horizon(
    monthly_expected: Decimal,
    remaining_this_period: Decimal,
    period_start: date,
    horizon: date,
) -> Decimal:
    extra = Decimal("0.00")
    cursor = add_months(period_start, 1)
    while cursor <= horizon:
        extra += monthly_expected
        cursor = add_months(cursor, 1)
    return quantize_money(remaining_this_period + extra)


def compute_safe_to_spend(
    db: Session,
    household: Household,
    *,
    today: date | None = None,
    horizon_days: int = FORECAST_DAYS,
) -> SafeToSpendOut:
    today = today or date.today()
    start, end = period_bounds(household, today)
    horizon = today + timedelta(days=horizon_days)
    accounts = _accounts(db, household.id)
    all_funds = (
        db.query(SinkingFund)
        .filter(SinkingFund.household_id == household.id, SinkingFund.deleted_at.is_(None))
        .all()
    )
    shared_account_ids = {row.id for row in accounts if row.access_scope == "shared"}
    funds = [
        fund
        for fund in all_funds
        if fund.account_id is None or fund.account_id in shared_account_ids
    ]
    liquid = liquid_cash(db, household, accounts, today)
    protected_held = protected_in_spendable(
        accounts, funds, db=db, household=household, on_date=today
    )
    pending = pending_outbound(db, household)
    due_now, _ = unfunded_occurrences(db, household.id, date(1970, 1, 1), today)
    current = current_safe_to_spend(liquid, due_now, pending, protected_held)

    recognized = recognized_income(db, household.id, start, end)
    monthly_expected = expected_income(db, household.id)
    remaining_expected = max(Decimal("0.00"), monthly_expected - recognized)
    (_, _), allocation = compute_allocation(db, household, today=today)
    skip_funds = {
        line.destination_id
        for line in allocation.lines
        if line.destination_type == "fund" and line.destination_id is not None
    }
    skip_obligations = {
        line.destination_id
        for line in allocation.lines
        if line.destination_type == "obligation" and line.destination_id is not None
    }
    remaining_mandatory = remaining_mandatory_allocations(
        db, household, recognized, remaining_expected, today
    )
    # Due-today and overdue obligations are already deducted from current STS.
    # Period STS must subtract only obligations due after today.
    period_unfunded, period_rows = unfunded_occurrences(
        db,
        household.id,
        today + timedelta(days=1),
        end,
    )
    period_unfunded = _exclude_obligation_destinations(
        db, period_rows, skip_obligations, period_unfunded
    )
    remaining_funds = fund_contribution_remaining(db, funds, start, end, skip_funds)
    bills_period = upcoming_bills(db, household.id, today, end)
    period = period_safe_to_spend(
        current,
        remaining_expected,
        remaining_mandatory,
        period_unfunded,
        remaining_funds,
    )
    period = quantize_money(period - bills_period)

    horizon_unfunded, horizon_rows = unfunded_occurrences(db, household.id, today, horizon)
    horizon_unfunded = _exclude_obligation_destinations(
        db, horizon_rows, skip_obligations, horizon_unfunded
    )
    horizon_funds = fund_contribution_remaining(db, funds, today, horizon, skip_funds)
    horizon_bills = upcoming_bills(db, household.id, today, horizon)
    expected_horizon = expected_in_horizon(monthly_expected, remaining_expected, start, horizon)
    contribution_projection = contribution_forecast(
        db,
        household.id,
        household.base_currency,
        today=today,
        horizon_days=horizon_days,
    )
    # Linked receipts are already in ledger cash. Add only the remaining
    # contribution commitments, never the received amount a second time.
    expected_contributions = Decimal(str(contribution_projection["outstanding"]))
    projected_liquid = quantize_money(
        liquid - protected_held - pending + expected_horizon + expected_contributions
    )
    projected_commitments = quantize_money(horizon_unfunded + horizon_funds + horizon_bills)
    buffer = quantize_money(Decimal(str(household.minimum_buffer_amount)))
    forecast = forecast_safe_to_spend(projected_liquid, projected_commitments, buffer)

    return SafeToSpendOut(
        currency=household.base_currency,
        current=current,
        period=period,
        forecast=forecast,
        horizon_days=horizon_days,
        minimum_buffer_amount=buffer,
        components=SafeToSpendComponents(
            liquid_cash=liquid,
            expected_income=remaining_expected,
            expected_contributions=expected_contributions,
            committed_obligations=due_now,
            upcoming_bills=bills_period,
            sinking_fund_requirements=remaining_funds,
            protected_savings=protected_savings(accounts, funds, db=db, household=household, on_date=today),
            protected_cash_held=protected_held,
            remaining_mandatory_allocations=remaining_mandatory,
            future_unfunded_obligations=period_unfunded,
            horizon_unfunded_obligations=horizon_unfunded,
            horizon_sinking_fund_requirements=horizon_funds,
            horizon_upcoming_bills=horizon_bills,
            pending_transactions=pending,
        ),
    )


def _exclude_obligation_destinations(
    db: Session,
    rows: list[ObligationOccurrence],
    skip_obligation_ids: set[UUID],
    total: Decimal,
) -> Decimal:
    if not skip_obligation_ids:
        return total
    reduced = total
    for row in rows:
        if row.obligation_id not in skip_obligation_ids:
            continue
        obligation = db.get(Obligation, row.obligation_id)
        if obligation is None:
            continue
        gap = quantize_money(Decimal(str(row.amount)) - Decimal(str(row.funded_amount)))
        if gap > 0:
            reduced -= gap
    return quantize_money(max(Decimal("0.00"), reduced))


def category_would_exceed(
    db: Session,
    household_id: UUID,
    category_id: UUID,
    amount: Decimal,
    start: date,
    end: date,
) -> bool:
    lines = (
        db.query(BudgetCategory, Budget)
        .join(Budget, Budget.id == BudgetCategory.budget_id)
        .filter(
            Budget.household_id == household_id,
            Budget.deleted_at.is_(None),
            Budget.status == "active",
            Budget.member_id.is_(None),
            Budget.start_date <= end,
            Budget.end_date >= start,
            BudgetCategory.category_id == category_id,
        )
        .all()
    )
    if not lines:
        return False
    for line, budget in lines:
        spent = category_spent(
            db,
            household_id=household_id,
            category_id=category_id,
            start_date=budget.start_date,
            end_date=budget.end_date,
            member_id=budget.member_id,
        )
        remaining = quantize_money(Decimal(str(line.allocated_amount))) - spent
        if amount > remaining:
            return True
    return False


def run_purchase_check(
    db: Session,
    household: Household,
    amount: Decimal,
    *,
    category_id: UUID | None = None,
    account_id: UUID | None = None,
    today: date | None = None,
) -> PurchaseCheckOut:
    today = today or date.today()
    start, end = period_bounds(household, today)
    sts = compute_safe_to_spend(db, household, today=today)
    minimum_buffer = quantize_money(Decimal(str(household.minimum_buffer_amount)))
    raids_protected = False
    if account_id is not None:
        account = (
            db.query(Account)
            .filter(
                Account.id == account_id,
                Account.household_id == household.id,
                Account.deleted_at.is_(None),
            )
            .first()
        )
        if account is None:
            raise HTTPException(status_code=404, detail="Account not found.")
        if account.access_scope != "shared":
            raise HTTPException(
                status_code=400,
                detail="Purchase checks can only use shared household accounts.",
            )
        if account.is_protected or not account.include_in_safe_to_spend:
            raids_protected = True
    budget_exceeded = False
    if category_id is not None:
        budget_exceeded = category_would_exceed(db, household.id, category_id, amount, start, end)

    result = evaluate_purchase(
        amount,
        Decimal(str(sts.current)),
        minimum_buffer,
        budget_exceeded=budget_exceeded,
        raids_protected=raids_protected,
    )
    current_after = quantize_money(Decimal(str(sts.current)) - amount)
    period_after = quantize_money(Decimal(str(sts.period)) - amount)
    forecast_after = quantize_money(Decimal(str(sts.forecast)) - amount)

    reasons: list[str] = []
    if current_after < 0:
        reasons.append("The purchase exceeds current Safe to Spend.")
    elif not raids_protected:
        reasons.append("The purchase fits within current Safe to Spend.")
    if result.buffer_breached:
        reasons.append("The purchase would reduce current Safe to Spend below the minimum buffer.")
    if budget_exceeded:
        reasons.append("The purchase exceeds the remaining budget for the selected category.")
    if raids_protected:
        reasons.append("The selected account is protected or excluded from everyday spending.")
    if period_after < 0:
        reasons.append(
            "After this purchase, projected cash for the current period becomes negative."
        )
    if forecast_after < 0:
        reasons.append(
            "After this purchase, the forecast would breach the reserved household minimum buffer."
        )
    expected_contributions = Decimal(str(sts.components.expected_contributions))
    if expected_contributions > 0:
        reasons.append(
            "Expected contributions are forecast-only and are not counted as current cash."
        )

    affected: list[str] = []
    if period_after < 0 or forecast_after < 0:
        horizon_end = today + timedelta(days=sts.horizon_days)
        rows = (
            db.query(Obligation, ObligationOccurrence)
            .join(ObligationOccurrence, ObligationOccurrence.obligation_id == Obligation.id)
            .filter(
                Obligation.household_id == household.id,
                Obligation.deleted_at.is_(None),
                Obligation.status == "active",
                ObligationOccurrence.household_id == household.id,
                ObligationOccurrence.status.in_(tuple(OPEN_OCCURRENCE)),
                ObligationOccurrence.due_date >= today,
                ObligationOccurrence.due_date <= horizon_end,
            )
            .order_by(ObligationOccurrence.due_date)
            .all()
        )
        for obligation, occurrence in rows:
            gap = quantize_money(
                Decimal(str(occurrence.amount)) - Decimal(str(occurrence.funded_amount))
            )
            if gap > 0:
                label = f"{obligation.name} ({occurrence.due_date.isoformat()})"
                if label not in affected:
                    affected.append(label)

    if not result.affordable or raids_protected:
        decision = "do_not_proceed"
        severity = "critical"
        recommended_action = "delay"
    elif result.severity == "warning" or period_after < 0 or forecast_after < 0:
        decision = "review_or_delay"
        severity = "warning"
        recommended_action = (
            result.recommended_action
            if result.buffer_breached
            else "review obligations / reduce purchase"
        )
    else:
        decision = "proceed"
        severity = "healthy"
        recommended_action = "proceed"

    return PurchaseCheckOut(
        amount=result.amount,
        affordable=result.affordable,
        severity=severity,
        decision=decision,
        reasons=reasons,
        impact=PurchaseCheckImpact(
            current_sts_before=quantize_money(Decimal(str(sts.current))),
            current_sts_after=current_after,
            period_sts_after=period_after,
            forecast_sts_after=forecast_after,
            minimum_buffer=minimum_buffer,
            expected_contributions_excluded_from_current=expected_contributions,
        ),
        remaining_current_sts=result.remaining_current_sts,
        obligations_affected=affected,
        buffer_breached=result.buffer_breached,
        recommended_action=recommended_action,
    )

"""Deterministic, read-only household cash-flow timeline and forecast."""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from app.models.account import Account
from app.models.household import Household
from app.models.obligation import Obligation, ObligationOccurrence
from app.models.recurring import RecurringTransaction
from app.money import format_money, quantize_money
from app.services.contribution_forecast import contribution_forecast
from app.services.currencies import amount_in_base_currency
from app.services.safe_to_spend import (
    _accounts,
    compute_safe_to_spend,
    counts_toward_current_sts,
    liquid_cash,
)
from app.services.obligation_engine import add_months

ZERO = Decimal("0.00")
OPEN_STATES = ("upcoming", "due", "missed")


def _advance(day: date, frequency: str) -> date | None:
    if frequency in {"once", "one_time", "one_off"}:
        return None
    if frequency == "daily":
        return day + timedelta(days=1)
    if frequency == "weekly":
        return day + timedelta(days=7)
    if frequency in {"biweekly", "fortnightly"}:
        return day + timedelta(days=14)
    if frequency == "monthly":
        return add_months(day, 1)
    if frequency == "quarterly":
        return add_months(day, 3)
    if frequency in {"annual", "annually", "yearly"}:
        return add_months(day, 12)
    return None


def _event(day: date, kind: str, label: str, amount: Decimal, source: str) -> dict[str, Any]:
    return {
        "date": day,
        "kind": kind,
        "label": (label or kind.replace("_", " ").title())[:120],
        "amount": quantize_money(amount),
        "source": source,
    }


def _recurring_events(
    db: Session, household: Household, start: date, end: date, spendable_account_ids: set
) -> list[dict[str, Any]]:
    rows = (
        db.query(RecurringTransaction)
        .join(Account, Account.id == RecurringTransaction.account_id)
        .filter(
            RecurringTransaction.household_id == household.id,
            Account.household_id == household.id,
            Account.access_scope == "shared",
            Account.status == "active",
            Account.deleted_at.is_(None),
            RecurringTransaction.deleted_at.is_(None),
            RecurringTransaction.is_active.is_(True),
            RecurringTransaction.type.in_(("income", "expense", "giving")),
            RecurringTransaction.next_date <= end,
        )
        .order_by(RecurringTransaction.next_date, RecurringTransaction.id)
        .all()
    )
    events: list[dict[str, Any]] = []
    for row in rows:
        if row.account_id not in spendable_account_ids:
            continue
        due = row.next_date
        # Advance stale templates to their next scheduled occurrence; do not
        # silently omit a still-active monthly/weekly series just because its
        # next_date was not advanced by a prior missed posting.
        catch_up = 0
        while due < start and catch_up < 400:
            next_due = _advance(due, row.frequency)
            if next_due is None:
                break
            due = next_due
            catch_up += 1
        if due < start:
            continue
        count = 0
        while due <= end and count < 400:
            amount = amount_in_base_currency(
                db, household, Decimal(str(row.amount)), row.currency, due
            )
            kind = "scheduled_income" if row.type == "income" else (
                "scheduled_giving" if row.type == "giving" else "scheduled_expense"
            )
            events.append(_event(
                due, kind, row.description or row.merchant or "Recurring transaction",
                amount, "recurring_transaction",
            ))
            count += 1
            next_due = _advance(due, row.frequency)
            if next_due is None:
                break
            due = next_due
    return events


def _obligation_events(
    db: Session, household: Household, start: date, end: date
) -> list[dict[str, Any]]:
    obligations = (
        db.query(Obligation)
        .filter(
            Obligation.household_id == household.id,
            Obligation.deleted_at.is_(None),
            Obligation.status == "active",
        )
        .order_by(Obligation.next_due_date, Obligation.id)
        .all()
    )
    events: list[dict[str, Any]] = []
    for obligation in obligations:
        occurrences = (
            db.query(ObligationOccurrence)
            .filter(
                ObligationOccurrence.household_id == household.id,
                ObligationOccurrence.obligation_id == obligation.id,
                ObligationOccurrence.status.in_(OPEN_STATES),
                ObligationOccurrence.due_date >= start,
                ObligationOccurrence.due_date <= end,
            )
            .order_by(ObligationOccurrence.due_date)
            .all()
        )
        represented: set[date] = set()
        for occurrence in occurrences:
            represented.add(occurrence.due_date)
            gap = max(
                ZERO,
                quantize_money(
                    Decimal(str(occurrence.amount)) - Decimal(str(occurrence.funded_amount))
                ),
            )
            if gap:
                amount = amount_in_base_currency(
                    db, household, gap, obligation.currency, occurrence.due_date
                )
                events.append(_event(
                    occurrence.due_date, "obligation", obligation.name, amount,
                    "obligation_occurrence",
                ))

        # Materialized occurrences are authoritative. Generate future cycles only
        # after the last represented occurrence (or from next_due_date if none).
        due = obligation.next_due_date
        if occurrences:
            due = _advance(occurrences[-1].due_date, obligation.frequency)
        while due is not None and due <= end:
            if due >= start and due not in represented:
                amount = amount_in_base_currency(
                    db, household, Decimal(str(obligation.amount)), obligation.currency, due
                )
                events.append(
                    _event(due, "obligation", obligation.name, amount, "obligation_schedule")
                )
            due = _advance(due, obligation.frequency)
    return events


def _contribution_events(
    db: Session, household: Household, today: date, end: date
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    horizon_days = max(1, (end - today).days)
    forecast = contribution_forecast(
        db, household.id, household.base_currency, today=today, horizon_days=horizon_days
    )
    events: list[dict[str, Any]] = []
    excluded_currencies: dict[str, Decimal] = {}
    for row in forecast.get("rows", []):
        currency = str(row.get("currency", "")).upper()
        outstanding = Decimal(str(row.get("outstanding_amount", ZERO)))
        due = row.get("due_date")
        if outstanding <= 0 or not isinstance(due, date):
            continue
        if currency != household.base_currency.upper():
            excluded_currencies[currency] = excluded_currencies.get(currency, ZERO) + outstanding
            continue
        events.append(_event(
            due, "expected_contribution", str(row.get("name") or "Household contribution"),
            outstanding, "contribution_agreement",
        ))
    return events, {
        "expected_contributions": format_money(forecast.get("expected", ZERO)),
        "verified_received": format_money(forecast.get("verified_received", ZERO)),
        "outstanding": format_money(forecast.get("outstanding", ZERO)),
        "other_currency_outstanding": {
            currency: format_money(amount)
            for currency, amount in sorted(excluded_currencies.items())
        },
    }


def _build_cash_flow_forecast_result(
    db: Session,
    household: Household,
    *,
    horizon_days: int = 90,
    today: date | None = None,
) -> dict[str, Any]:
    """Build daily and monthly dated projections without writing financial records.

    Undated expected-income run-rates and monthly reserve rules are reported as
    excluded assumptions rather than assigned fabricated payment dates.
    """
    if horizon_days not in {7, 30, 60, 90, 180, 365}:
        raise ValueError("horizon_days must be one of 7, 30, 60, 90, 180, or 365.")
    today = today or date.today()
    end = today + timedelta(days=horizon_days)
    accounts = _accounts(db, household.id)
    spendable_ids = {
        row.id for row in accounts if counts_toward_current_sts(row)
    }
    sts = compute_safe_to_spend(db, household, today=today, horizon_days=min(horizon_days, 90))
    components = sts.components
    opening_cash = liquid_cash(db, household, accounts, today)
    opening_sts = quantize_money(Decimal(str(sts.current)))

    events = _recurring_events(db, household, today, end, spendable_ids)
    # Current Safe-to-Spend already deducts due-today and overdue obligations;
    # only later obligation events should be applied to the forward timeline.
    events.extend(_obligation_events(db, household, today + timedelta(days=1), end))
    contribution_rows, contribution_summary = _contribution_events(db, household, today, end)
    events.extend(contribution_rows)

    # Outflows are deliberately ordered before inflows on the same date. This is
    # conservative and prevents same-day expected income from funding an earlier bill.
    priority = {
        "obligation": 0, "scheduled_expense": 0, "scheduled_giving": 0,
        "scheduled_income": 1, "expected_contribution": 1,
    }
    events.sort(
        key=lambda item: (
            item["date"], priority.get(item["kind"], 9), item["label"].casefold()
        )
    )

    cash = opening_cash
    safe = opening_sts
    lowest_cash = cash
    lowest_safe = safe
    minimum_buffer = quantize_money(Decimal(str(sts.minimum_buffer_amount)))
    daily: list[dict[str, Any]] = []
    monthly: dict[str, dict[str, Any]] = {}
    event_totals = {
        "scheduled_income": ZERO,
        "expected_contribution": ZERO,
        "scheduled_expense": ZERO,
        "scheduled_giving": ZERO,
        "obligation": ZERO,
    }
    for item in events:
        amount = item["amount"]
        kind = item["kind"]
        inflow = kind in {"scheduled_income", "expected_contribution"}
        delta = amount if inflow else -amount
        cash = quantize_money(cash + delta)
        safe = quantize_money(safe + delta)
        lowest_cash = min(lowest_cash, cash)
        lowest_safe = min(lowest_safe, safe)
        event_totals[kind] += amount

        month_key = item["date"].strftime("%Y-%m")
        bucket = monthly.setdefault(month_key, {
            "month": month_key, "income": ZERO, "contributions": ZERO,
            "expenses": ZERO, "giving": ZERO, "obligations": ZERO,
            "inflows": ZERO, "outflows": ZERO,
            "net": ZERO, "opening_cash": None, "closing_cash": None,
            "lowest_projected_safe_to_spend": safe, "event_count": 0,
        })
        if bucket["opening_cash"] is None:
            bucket["opening_cash"] = quantize_money(cash - delta)
            bucket["opening_safe_to_spend"] = quantize_money(safe - delta)
            bucket["lowest_projected_safe_to_spend"] = min(
                quantize_money(safe - delta), safe
            )
        if kind == "scheduled_income":
            bucket["income"] += amount
        elif kind == "expected_contribution":
            bucket["contributions"] += amount
        elif kind == "scheduled_expense":
            bucket["expenses"] += amount
        elif kind == "scheduled_giving":
            bucket["giving"] += amount
        elif kind == "obligation":
            bucket["obligations"] += amount
        bucket["net"] += delta
        if inflow:
            bucket["inflows"] += amount
        else:
            bucket["outflows"] += amount
        bucket["closing_cash"] = cash
        bucket["closing_safe_to_spend"] = safe
        bucket["lowest_projected_safe_to_spend"] = (
            safe if bucket["lowest_projected_safe_to_spend"] is None
            else min(bucket["lowest_projected_safe_to_spend"], safe)
        )
        bucket["event_count"] += 1

        daily.append({
            "date": item["date"].isoformat(),
            "kind": kind,
            "description": item["label"],
            "source": item["source"],
            "amount": format_money(amount),
            "cash_delta": format_money(delta),
            "projected_cash_after_event": format_money(cash),
            "projected_safe_to_spend_after_event": format_money(safe),
            "projected_spendable_after_buffer": format_money(safe - minimum_buffer),
            "funding_shortfall": safe < 0,
            "minimum_buffer_breached": safe < minimum_buffer,
        })

    # Return every calendar month in the horizon, including months with no
    # dated events. A flat month is an explicit zero-movement projection, not
    # missing data.
    month_cursor = date(today.year, today.month, 1)
    while month_cursor <= end:
        key = month_cursor.strftime("%Y-%m")
        monthly.setdefault(key, {
            "month": key, "income": ZERO, "contributions": ZERO,
            "expenses": ZERO, "giving": ZERO, "obligations": ZERO,
            "inflows": ZERO, "outflows": ZERO, "net": ZERO,
            "opening_cash": None, "closing_cash": None,
            "opening_safe_to_spend": None, "closing_safe_to_spend": None,
            "lowest_projected_safe_to_spend": None, "event_count": 0,
        })
        month_cursor = add_months(month_cursor, 1)

    previous_closing = opening_cash
    previous_closing_safe = opening_sts
    monthly_rows = []
    for key in sorted(monthly):
        row = monthly[key]
        if row["opening_cash"] is None:
            row["opening_cash"] = previous_closing
        if row["closing_cash"] is None:
            row["closing_cash"] = previous_closing
        if row["opening_safe_to_spend"] is None:
            row["opening_safe_to_spend"] = previous_closing_safe
        if row["closing_safe_to_spend"] is None:
            row["closing_safe_to_spend"] = previous_closing_safe
        if row["lowest_projected_safe_to_spend"] is None:
            row["lowest_projected_safe_to_spend"] = previous_closing_safe
        previous_closing = row["closing_cash"]
        previous_closing_safe = row["closing_safe_to_spend"]
        row["closing_after_minimum_buffer"] = quantize_money(
            row["closing_safe_to_spend"] - minimum_buffer
        )
        monthly_rows.append({
            **row,
            **{
                name: format_money(row[name])
                for name in (
                    "income", "contributions", "expenses", "giving", "obligations",
                    "inflows", "outflows",
                    "net", "opening_cash", "closing_cash", "opening_safe_to_spend",
                    "closing_safe_to_spend", "closing_after_minimum_buffer",
                    "lowest_projected_safe_to_spend",
                )
            },
        })

    forecast = {
        "source": "IPILE_cash_flow_forecast_engine",
        "currency": household.base_currency,
        "cash_basis": (
            "Shared active bank, cash and wallet accounts included in Safe-to-Spend; "
            "protected balances remain in projected cash and are deducted from Safe-to-Spend."
        ),
        "as_of": today.isoformat(),
        "horizon_days": horizon_days,
        "horizon_end": end.isoformat(),
        "opening_cash": format_money(opening_cash),
        "opening_safe_to_spend": format_money(opening_sts),
        "projected_closing_cash": format_money(cash),
        "projected_closing_safe_to_spend": format_money(safe),
        "projected_closing_after_minimum_buffer": format_money(safe - minimum_buffer),
        "lowest_projected_cash": format_money(lowest_cash),
        "lowest_projected_safe_to_spend": format_money(lowest_safe),
        "lowest_projected_after_minimum_buffer": format_money(lowest_safe - minimum_buffer),
        "funding_shortfall": lowest_safe < 0,
        "minimum_buffer_breached": lowest_safe < minimum_buffer,
        "event_count": len(events),
        "event_totals": {key: format_money(value) for key, value in event_totals.items()},
        "monthly": monthly_rows,
        "timeline": daily[:500],
        "timeline_truncated": len(daily) > 500,
        "safe_to_spend_context": {
            "minimum_buffer": format_money(minimum_buffer),
            "protected_cash_held": format_money(components.protected_cash_held),
            "protected_savings": format_money(components.protected_savings),
            "pending_transactions": format_money(components.pending_transactions),
            "committed_obligations_due_or_overdue": format_money(components.committed_obligations),
            "undated_expected_income_remaining_current_period": format_money(components.expected_income),
            "undated_mandatory_allocations_current_period": format_money(
                components.remaining_mandatory_allocations
            ),
            "undated_sinking_fund_requirements_current_period": format_money(components.sinking_fund_requirements),
        },
        "contributions": contribution_summary,
        "coverage": {
            "recurring_transactions": True,
            "obligation_occurrences_and_schedules": True,
            "dated_contribution_agreements": True,
            "recorded_one_off_future_income": False,
            "undated_expected_income_remaining_current_period_in_timeline": False,
            "minimum_buffer_applied_to_raw_safe_to_spend": False,
            "minimum_buffer_adjusted_series": True,
            "coverage_note": (
                "Only dated recurring transactions, dated obligations and dated contribution "
                "agreements are placed on the event timeline. Undated income run-rates, "
                "budget rules, "
                "monthly fund reserves, unrecorded bills and future one-off income without a "
                "date are not assigned invented dates. The raw daily Safe-to-Spend projection "
                "starts from current Safe-to-Spend and applies dated events. A separate "
                "after-buffer measure subtracts the configured minimum buffer at each point."
            ),
        },
        "warnings": [
            "This is a projection based on records currently available, not a guarantee.",
            "A recurring bill and a separately configured obligation may describe the same "
            "real-world payment; review similar same-date events to avoid duplicate modelling.",
            "A contribution agreement and a recurring income template may represent the "
            "same inflow; ensure the same expected contribution is not entered in both places.",
            "Foreign-currency contribution agreements are excluded from the household-currency "
            "event timeline unless a verified conversion is available.",
        ],
        "read_only": True,
        "persisted": False,
    }
    # Preserve the complete generated event stream for internal analysis. Public
    # API and assistant projections continue to apply their existing caps.
    analysis_input = {
        **forecast,
        "timeline": daily,
        "timeline_truncated": False,
        "public_timeline_truncated": forecast["timeline_truncated"],
    }
    return forecast, analysis_input


def build_cash_flow_forecast(
    db: Session,
    household: Household,
    *,
    horizon_days: int = 90,
    today: date | None = None,
) -> dict[str, Any]:
    """Build the stable public forecast contract (timeline capped at 500 rows)."""
    forecast, _ = _build_cash_flow_forecast_result(
        db, household, horizon_days=horizon_days, today=today
    )
    return forecast


def build_cash_flow_forecast_analysis_input(
    db: Session,
    household: Household,
    *,
    horizon_days: int = 90,
    today: date | None = None,
) -> dict[str, Any]:
    """Build private, complete forecast facts for deterministic intelligence analysis."""
    _, analysis_input = _build_cash_flow_forecast_result(
        db, household, horizon_days=horizon_days, today=today
    )
    return analysis_input

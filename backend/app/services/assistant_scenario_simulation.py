"""Date-aware, read-only household Safe-to-Spend scenario projection.

This assistant-facing projection starts from the deterministic current Safe-to-Spend
figure, then applies known future household commitments and hypothetical scenario
events in chronological order. It never writes transactions or financial records.
"""
from __future__ import annotations

from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

from sqlalchemy.orm import Session

from app.models.account import Account
from app.models.household import Household
from app.models.obligation import Obligation, ObligationOccurrence
from app.models.recurring import RecurringTransaction
from app.money import format_money, quantize_money
from app.services.currencies import amount_in_base_currency
from app.services.safe_to_spend import compute_safe_to_spend

MAX_SCENARIO_DAYS = 730
MAX_SCENARIO_EVENTS = 24
OPEN_OBLIGATION_STATES = ("upcoming", "due", "missed")


def _add_months(value: date, months: int) -> date:
    month_index = value.month - 1 + months
    year = value.year + month_index // 12
    month = month_index % 12 + 1
    return date(year, month, min(value.day, monthrange(year, month)[1]))


def _advance(value: date, frequency: str) -> date | None:
    if frequency in {"one_time", "once"}:
        return None
    if frequency == "daily":
        return value + timedelta(days=1)
    if frequency == "weekly":
        return value + timedelta(days=7)
    if frequency == "biweekly":
        return value + timedelta(days=14)
    if frequency == "fortnightly":
        return value + timedelta(days=14)
    if frequency == "monthly":
        return _add_months(value, 1)
    if frequency == "quarterly":
        return _add_months(value, 3)
    if frequency in {"annual", "yearly"}:
        return _add_months(value, 12)
    return None


def _money(db: Session, household: Household, amount: Decimal, currency: str, on: date) -> Decimal:
    return quantize_money(amount_in_base_currency(db, household, amount, currency, on))


def _known_commitments(
    db: Session, household: Household, today: date, end: date
) -> list[dict]:
    events: list[dict] = []
    obligations = (
        db.query(Obligation)
        .filter(
            Obligation.household_id == household.id,
            Obligation.deleted_at.is_(None),
            Obligation.status == "active",
        )
        .all()
    )
    for obligation in obligations:
        occurrences = (
            db.query(ObligationOccurrence)
            .filter(
                ObligationOccurrence.household_id == household.id,
                ObligationOccurrence.obligation_id == obligation.id,
                ObligationOccurrence.status.in_(OPEN_OBLIGATION_STATES),
                ObligationOccurrence.due_date > today,
                ObligationOccurrence.due_date <= end,
            )
            .order_by(ObligationOccurrence.due_date)
            .all()
        )
        if occurrences:
            due_rows = [
                (row.due_date, Decimal(str(row.amount)), Decimal(str(row.funded_amount)))
                for row in occurrences
            ]
            last_due = occurrences[-1].due_date
        else:
            due_rows = []
            last_due = None
            due = obligation.next_due_date
            while due <= end:
                if due > today:
                    due_rows.append((due, Decimal(str(obligation.amount)), Decimal("0.00")))
                last_due = due
                due = _advance(due, obligation.frequency)
                if due is None:
                    break
        for due_date, amount, funded in due_rows:
            gap = max(Decimal("0.00"), quantize_money(amount - funded))
            if gap:
                events.append({
                    "date": due_date, "kind": "obligation",
                    "label": obligation.name[:120],
                    "amount": _money(db, household, gap, obligation.currency, due_date),
                })
        # When materialized occurrences exist, continue recurring cycles after
        # the last one; never duplicate the occurrence already represented.
        if occurrences and obligation.frequency not in {"one_time", "once"}:
            due = _advance(last_due, obligation.frequency)
            while due is not None and due <= end:
                if due > today:
                    events.append({
                        "date": due, "kind": "obligation",
                        "label": obligation.name,
                        "amount": _money(db, household, Decimal(str(obligation.amount)), obligation.currency, due),
                    })
                due = _advance(due, obligation.frequency)

    bills = (
        db.query(RecurringTransaction)
        .join(Account, Account.id == RecurringTransaction.account_id)
        .filter(
            RecurringTransaction.household_id == household.id,
            Account.household_id == household.id,
            Account.access_scope == "shared",
            Account.deleted_at.is_(None),
            RecurringTransaction.deleted_at.is_(None),
            RecurringTransaction.is_active.is_(True),
            RecurringTransaction.type.in_(("expense", "giving")),
            RecurringTransaction.next_date >= today,
            RecurringTransaction.next_date <= end,
        )
        .all()
    )
    for bill in bills:
        due = bill.next_date
        while due <= end:
            events.append({
                "date": due, "kind": "upcoming_bill",
                "label": (bill.description or bill.merchant or "Scheduled recurring bill")[:120],
                "amount": _money(db, household, Decimal(str(bill.amount)), bill.currency, due),
            })
            due = _advance(due, bill.frequency)
            if due is None:
                break
    return events


def simulate_time_aware_safe_to_spend(
    db: Session,
    household: Household,
    *,
    scenario_type: Literal["income", "expense"],
    amount: Decimal,
    effective_date: date,
    recurrence: Literal["once", "weekly", "monthly", "yearly"] = "once",
    recurrence_count: int = 1,
    today: date | None = None,
) -> dict:
    """Project scenario cash impact in date order, reserving earlier commitments first."""
    today = today or date.today()
    if effective_date < today:
        raise ValueError("Scenario date cannot be in the past.")
    if (effective_date - today).days > MAX_SCENARIO_DAYS:
        raise ValueError("Scenario date must be within the next 730 days.")
    if recurrence_count < 1 or recurrence_count > MAX_SCENARIO_EVENTS:
        raise ValueError("Recurring scenarios must contain between 1 and 24 occurrences.")
    if recurrence == "once" and recurrence_count != 1:
        raise ValueError("A one-off scenario must have exactly one occurrence.")
    if recurrence != "once" and recurrence_count < 2:
        raise ValueError("A recurring scenario must contain at least two occurrences.")
    amount = quantize_money(amount)
    if not amount.is_finite() or amount < 0:
        raise ValueError("Scenario amount must be a finite non-negative amount.")

    scenario_dates = [effective_date]
    for _ in range(recurrence_count - 1):
        next_date = _advance(scenario_dates[-1], recurrence)
        if next_date is None or (next_date - today).days > MAX_SCENARIO_DAYS:
            raise ValueError("All recurring scenario occurrences must fall within 730 days.")
        scenario_dates.append(next_date)
    horizon_end = max(today + timedelta(days=90), scenario_dates[-1])
    sts = compute_safe_to_spend(db, household, today=today)
    commitments = _known_commitments(db, household, today, horizon_end)

    events = [
        {**item, "priority": 0, "scenario": False}
        for item in commitments
    ]
    for occurrence, event_date in enumerate(scenario_dates, start=1):
        events.append({
            "date": event_date,
            "kind": f"scenario_{scenario_type}",
            "label": f"Hypothetical {scenario_type} (occurrence {occurrence})",
            "amount": amount,
            "priority": 1 if scenario_type == "expense" else 2,
            "scenario": True,
            "occurrence": occurrence,
        })
    events.sort(key=lambda row: (row["date"], row["priority"], row["kind"]))

    balance = quantize_money(Decimal(str(sts.current)))
    first_before = None
    first_after = None
    first_date = scenario_dates[0]
    commitments_before = Decimal("0.00")
    lowest = balance
    timeline = []
    for event in events:
        if event["scenario"] and event["occurrence"] == 1 and first_before is None:
            first_before = balance
        delta = -event["amount"] if event["kind"] in {"obligation", "upcoming_bill", "scenario_expense"} else event["amount"]
        balance = quantize_money(balance + delta)
        if event["kind"] in {"obligation", "upcoming_bill"} and event["date"] <= first_date:
            commitments_before += event["amount"]
        if event["scenario"] and event["occurrence"] == 1:
            first_after = balance
        lowest = min(lowest, balance)
        if len(timeline) < 30:
            timeline.append({
                "date": event["date"].isoformat(),
                "kind": event["kind"],
                "description": event["label"],
                "amount": format_money(event["amount"]),
                "projected_safe_to_spend_after_event": format_money(balance),
                "scenario_event": event["scenario"],
            })

    if first_before is None:
        first_before = balance
    if first_after is None:
        first_after = first_before
    return {
        "source": "IPILE_time_aware_scenario_engine",
        "currency": sts.currency,
        "as_of": today.isoformat(),
        "scenario_type": scenario_type,
        "scenario_amount_per_occurrence": format_money(amount),
        "effective_date": effective_date.isoformat(),
        "timing": "immediate" if effective_date == today else "future_dated",
        "recurrence": recurrence,
        "recurrence_count": recurrence_count,
        "scenario_total": format_money(amount * recurrence_count),
        "current_safe_to_spend": format_money(sts.current),
        "known_commitments_before_first_scenario": format_money(commitments_before),
        "safe_to_spend_before_first_scenario_event": format_money(first_before),
        "safe_to_spend_after_first_scenario_event": format_money(first_after),
        "projected_safe_to_spend_at_horizon_end": format_money(balance),
        "lowest_projected_safe_to_spend": format_money(lowest),
        "horizon_end": horizon_end.isoformat(),
        "known_commitment_event_count": len(commitments),
        "timeline": timeline,
        "assumptions": [
            "Known unpaid household obligations and scheduled recurring bills are applied on their due dates before hypothetical income arriving later.",
            "Scenario income is not available before its effective date.",
            "Recurring scenario amounts are applied once per occurrence at the selected frequency.",
            "Current Safe-to-Spend already reflects current/overdue commitments, pending outbound transactions, and protected cash deductions.",
            "No future household income is added unless it has a recorded date; monthly income run-rates are not assigned invented pay dates. Unrecorded bills, taxes, fees, and unmodelled events are not invented or forecast.",
            "A negative projected balance indicates a funding shortfall, not permission to spend.",
        ],
        "read_only": True,
        "persisted": False,
    }

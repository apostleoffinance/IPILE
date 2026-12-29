"""Persist proactive, explainable financial signals as household alerts."""
from __future__ import annotations  # noqa: I001

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import logging
from uuid import UUID, uuid5

from sqlalchemy.orm import Session

from app.models.alert import Alert
from app.models.automation import Notification, SchedulerTick
from app.models.budget import Budget
from app.models.household import Household
from app.models.transaction import Transaction
from app.money import format_money, quantize_money
from app.services.budgets import serialize_budget
from app.services.cash_flow_forecast import build_cash_flow_forecast_analysis_input
from app.services.currencies import CurrencyError, transaction_amount_in_base
from app.services.forecast_intelligence import analyze_forecast_intelligence
from app.services.safe_to_spend import compute_safe_to_spend
from app.services.transaction_patterns import detect_transaction_patterns


logger = logging.getLogger("ipile.financial_intelligence")

_RECURRING_ALERT_TYPES = {
    "recurring_payment_upcoming",
    "recurring_payment_missed",
}


def _upsert_open_alert(
    db: Session,
    *,
    household_id: UUID,
    alert_type: str,
    severity: str,
    title: str,
    body: str,
    related_entity_type: str,
    related_entity_id: UUID,
    period_key: str,
) -> bool:
    """Create/update an open alert without resurrecting one a user has read."""
    existing = (
        db.query(Alert)
        .filter(
            Alert.household_id == household_id,
            Alert.type == alert_type,
            Alert.related_entity_id == related_entity_id,
            Alert.period_key == period_key,
        )
        .first()
    )
    if existing is not None:
        if existing.status != "open":
            return False
        existing.severity = severity
        existing.title = title
        existing.body = body[:500]
        db.add(existing)
        return False
    db.add(
        Alert(
            household_id=household_id,
            type=alert_type,
            severity=severity,
            title=title[:200],
            body=body[:500],
            related_entity_type=related_entity_type,
            related_entity_id=related_entity_id,
            period_key=period_key[:80],
            status="open",
        )
    )
    return True


def _resolve_alert_and_notification(db: Session, alert: Alert) -> None:
    alert.status = "resolved"
    db.add(alert)
    notifications = (
        db.query(Notification)
        .filter(
            Notification.alert_id == alert.id,
            Notification.household_id == alert.household_id,
            Notification.status == "unread",
        )
        .all()
    )
    for notification in notifications:
        notification.status = "read"
        notification.read_at = datetime.now(UTC)
        db.add(notification)



def _resolve_inactive_alerts(
    db: Session,
    household_id: UUID,
    alert_types: set[str],
    active_keys: set[tuple[str, UUID, str]],
) -> int:
    if not alert_types:
        return 0
    rows = (
        db.query(Alert)
        .filter(
            Alert.household_id == household_id,
            Alert.type.in_(tuple(alert_types)),
            Alert.status == "open",
        )
        .all()
    )
    resolved = 0
    for row in rows:
        if (row.type, row.related_entity_id, row.period_key) not in active_keys:
            _resolve_alert_and_notification(db, row)
            resolved += 1
    return resolved


def run_cash_flow_deterioration_alerts(
    db: Session, household: Household, *, today: date
) -> dict:
    """Alert only when three complete months show consecutive deterioration ending negative."""
    current_month = date(today.year, today.month, 1)
    month_ranges: list[tuple[date, date]] = []
    cursor = current_month - timedelta(days=1)
    for _ in range(3):
        start = date(cursor.year, cursor.month, 1)
        month_ranges.append((start, cursor))
        cursor = start - timedelta(days=1)
    month_ranges.reverse()
    start_date, end_date = month_ranges[0][0], month_ranges[-1][1]
    rows = (
        db.query(Transaction)
        .filter(
            Transaction.household_id == household.id,
            Transaction.access_scope == "shared",
            Transaction.status.in_(("cleared", "reconciled")),
            Transaction.deleted_at.is_(None),
            Transaction.date >= start_date,
            Transaction.date <= end_date,
        )
        .all()
    )
    totals = {start.strftime("%Y-%m"): Decimal("0.00") for start, _ in month_ranges}
    observations = {key: 0 for key in totals}
    inflows = {"income", "refund", "withdrawal"}
    outflows = {"expense", "giving", "debt_payment", "investment", "capital_contribution"}
    for row in rows:
        key = row.date.strftime("%Y-%m")
        if key not in totals or row.type not in inflows | outflows:
            continue
        try:
            amount = quantize_money(transaction_amount_in_base(row, household.base_currency))
        except (CurrencyError, ValueError, TypeError, InvalidOperation):
            continue
        totals[key] += amount if row.type in inflows else -amount
        observations[key] += 1
    values = [quantize_money(totals[start.strftime("%Y-%m")]) for start, _ in month_ranges]
    coverage_complete = all(observations.values())
    triggered = coverage_complete and values[0] > values[1] > values[2] and values[2] < 0
    entity_id = uuid5(household.id, "ipile:cash-flow-deterioration")
    period_key = month_ranges[-1][0].strftime("%Y-%m")
    active_keys: set[tuple[str, UUID, str]] = set()
    if triggered:
        active_keys.add(("cash_flow_deterioration", entity_id, period_key))
        _upsert_open_alert(
            db,
            household_id=household.id,
            alert_type="cash_flow_deterioration",
            severity="warning",
            title="Household cash flow is deteriorating",
            body=(
                "Net cash flow declined in each of the last three complete months and "
                f"the latest month ended at {format_money(values[2])} {household.base_currency}. "
                "Review recent outflows and expected receipts."
            ),
            related_entity_type="household_cash_flow",
            related_entity_id=entity_id,
            period_key=period_key,
        )
    # Missing transaction coverage is not a zero-value month and must not
    # clear a previously observed signal.
    resolved = (
        _resolve_inactive_alerts(
            db, household.id, {"cash_flow_deterioration"}, active_keys
        )
        if coverage_complete else 0
    )
    return {
        "evaluated_months": [start.strftime("%Y-%m") for start, _ in month_ranges],
        "net_cash_flow": [format_money(value) for value in values],
        "observations": [observations[start.strftime("%Y-%m")] for start, _ in month_ranges],
        "coverage_complete": coverage_complete,
        "alert_triggered": triggered,
        "alerts_resolved": resolved,
    }


def run_budget_pace_alerts(db: Session, household: Household, *, today: date) -> dict:
    """Project current-period budget pace; alert only on a material projected overrun."""
    budgets = (
        db.query(Budget)
        .filter(
            Budget.household_id == household.id,
            Budget.deleted_at.is_(None),
            Budget.status == "active",
            Budget.start_date <= today,
            Budget.end_date >= today,
        )
        .all()
    )
    active_keys: set[tuple[str, UUID, str]] = set()
    created = 0
    for budget in budgets:
        total_days = (budget.end_date - budget.start_date).days + 1
        elapsed_days = (today - budget.start_date).days + 1
        if total_days <= 0 or elapsed_days < 3:
            continue
        snapshot = serialize_budget(db, budget)
        for line in snapshot.categories:
            allocated = quantize_money(Decimal(str(line.allocated_amount)))
            spent = quantize_money(Decimal(str(line.spent_amount)))
            if allocated <= 0 or spent <= 0 or spent >= allocated:
                continue
            projected = quantize_money(spent * Decimal(total_days) / Decimal(elapsed_days))
            # A 10% tolerance avoids alerts from small day-to-day timing noise.
            if projected <= allocated * Decimal("1.10"):
                continue
            period_key = f"{budget.id}:{budget.start_date.isoformat()}:pace"
            active_keys.add(("budget_pace", line.id, period_key))
            created += int(_upsert_open_alert(
                db,
                household_id=household.id,
                alert_type="budget_pace",
                severity="warning",
                title=f"{line.category_name} is trending over budget",
                body=(
                    f"{line.category_name} has used {format_money(spent)} of "
                    f"{format_money(allocated)}. At the current pace, period-end spending "
                    f"could reach {format_money(projected)} {household.base_currency}."
                ),
                related_entity_type="budget_category",
                related_entity_id=line.id,
                period_key=period_key,
            ))
    resolved = _resolve_inactive_alerts(
        db, household.id, {"budget_pace"}, active_keys
    )
    return {
        "budgets_evaluated": len(budgets),
        "alerts_created": created,
        "alerts_resolved": resolved,
    }


def run_forecast_monitoring(
    db: Session, household: Household, *, today: date
) -> dict:
    """Persist selected 30-day forecast risks as deduplicated, advisory alerts."""
    forecast = build_cash_flow_forecast_analysis_input(
        db, household, horizon_days=30, today=today
    )
    intelligence = analyze_forecast_intelligence(forecast)
    alert_rules = {
        "FUNDING_SHORTFALL_V1": ("forecast_funding_shortfall", "critical"),
        "MINIMUM_BUFFER_BREACH_V1": ("forecast_buffer_breach", "warning"),
        "INCOME_TIMING_DEPENDENCY_V1": ("forecast_income_timing", "warning"),
    }
    active_keys: set[tuple[str, UUID, str]] = set()
    created = 0
    for risk in intelligence["risks"]:
        mapped = alert_rules.get(risk["rule_code"])
        if mapped is None:
            continue
        alert_type, default_severity = mapped
        entity_id = uuid5(household.id, f"ipile:{risk['rule_code']}")
        week = today.isocalendar()
        period_key = f"{week.year}-W{week.week:02d}:30d:{risk['rule_code']}"
        active_keys.add((alert_type, entity_id, period_key))
        amount = risk.get("affected_amount")
        amount_text = (
            f" Affected amount: {amount} {household.base_currency}."
            if amount is not None else ""
        )
        created += int(_upsert_open_alert(
            db,
            household_id=household.id,
            alert_type=alert_type,
            severity=default_severity,
            title=risk["title"],
            body=(risk["explanation_text"] + amount_text)[:500],
            related_entity_type="forecast_risk",
            related_entity_id=entity_id,
            period_key=period_key,
        ))

    # A cash balance below the configured reserve is a distinct liquidity signal;
    # it is not the same measure as Safe-to-Spend.
    lowest_cash = Decimal(str(forecast["lowest_projected_cash"]))
    minimum_buffer = Decimal(str(forecast["safe_to_spend_context"]["minimum_buffer"]))
    low_balance_type = "forecast_low_balance"
    low_balance_id = uuid5(household.id, "ipile:forecast-low-balance")
    week = today.isocalendar()
    low_balance_period = f"{week.year}-W{week.week:02d}:30d"
    if lowest_cash < 0 or (minimum_buffer > 0 and lowest_cash < minimum_buffer):
        active_keys.add((low_balance_type, low_balance_id, low_balance_period))
        created += int(_upsert_open_alert(
            db,
            household_id=household.id,
            alert_type=low_balance_type,
            severity="critical" if lowest_cash < 0 else "warning",
            title="Projected household cash is below its reserve",
            body=(
                f"Projected liquid cash reaches {format_money(lowest_cash)} "
                f"{household.base_currency} within 30 days, below the configured "
                f"reserve of {format_money(minimum_buffer)}. This is a projection, "
                "not a payment instruction."
            ),
            related_entity_type="household_cash_flow",
            related_entity_id=low_balance_id,
            period_key=low_balance_period,
        ))

    upcoming_by_day: dict[date, list[dict]] = {}
    for event in forecast["timeline"]:
        if event["kind"] not in {"obligation", "scheduled_expense", "scheduled_giving"}:
            continue
        due = date.fromisoformat(event["date"])
        if 0 <= (due - today).days <= 7:
            upcoming_by_day.setdefault(due, []).append(event)
    upcoming_type = "upcoming_payment_due"
    for due, events in upcoming_by_day.items():
        entity_id = uuid5(household.id, f"ipile:upcoming-payments:{due.isoformat()}")
        period_key = f"due:{due.isoformat()}"
        active_keys.add((upcoming_type, entity_id, period_key))
        total = sum((Decimal(str(row["amount"])) for row in events), Decimal("0.00"))
        labels = sorted({str(row.get("description") or "Scheduled payment")[:60] for row in events})
        created += int(_upsert_open_alert(
            db,
            household_id=household.id,
            alert_type=upcoming_type,
            severity="warning" if (due - today).days <= 3 else "info",
            title=f"{len(events)} scheduled payment(s) due soon",
            body=(
                f"{format_money(total)} {household.base_currency} is scheduled for "
                f"{due.isoformat()}: {', '.join(labels[:4])}. Confirm funding and review the forecast."
            ),
            related_entity_type="scheduled_payment_date",
            related_entity_id=entity_id,
            period_key=period_key,
        ))
    forecast_types = set(alert_type for alert_type, _ in alert_rules.values()) | {
        low_balance_type, upcoming_type
    }
    resolved = _resolve_inactive_alerts(db, household.id, forecast_types, active_keys)
    db.flush()
    return {
        "forecast_horizon_days": 30,
        "risks_evaluated": len(intelligence["risks"]),
        "alerts_created": created,
        "alerts_resolved": resolved,
        "upcoming_payment_dates": len(upcoming_by_day),
    }


def _period_cash_flow_totals(
    db: Session, household: Household, *, start: date, end: date
) -> tuple[Decimal, Decimal, Decimal]:
    rows = (
        db.query(Transaction)
        .filter(
            Transaction.household_id == household.id,
            Transaction.access_scope == "shared",
            Transaction.status.in_(("cleared", "reconciled")),
            Transaction.deleted_at.is_(None),
            Transaction.date >= start,
            Transaction.date <= end,
        )
        .all()
    )
    income = Decimal("0.00")
    outflows = Decimal("0.00")
    for row in rows:
        try:
            amount = quantize_money(transaction_amount_in_base(row, household.base_currency))
        except (CurrencyError, ValueError, TypeError, InvalidOperation):
            continue
        if row.type in {"income", "refund", "withdrawal"}:
            income += amount
        elif row.type in {
            "expense", "giving", "debt_payment", "investment", "capital_contribution"
        }:
            outflows += amount
    return quantize_money(income), quantize_money(outflows), quantize_money(income - outflows)


def _create_periodic_summary(
    db: Session,
    household: Household,
    *,
    tick_type: str,
    period_key: str,
    title: str,
    start: date,
    end: date,
    today: date,
) -> bool:
    existing = (
        db.query(SchedulerTick)
        .filter(
            SchedulerTick.household_id == household.id,
            SchedulerTick.tick_type == tick_type,
            SchedulerTick.period_key == period_key,
        )
        .first()
    )
    if existing is not None:
        return False
    income, outflows, net = _period_cash_flow_totals(
        db, household, start=start, end=end
    )
    sts = compute_safe_to_spend(db, household, today=today)
    body = (
        f"{start.isoformat()} to {end.isoformat()}: income {format_money(income)}, "
        f"outflows {format_money(outflows)}, net cash flow {format_money(net)} "
        f"{household.base_currency}. Current Safe-to-Spend is "
        f"{format_money(sts.current)} {household.base_currency}. "
        "This summary uses recorded shared transactions and current household records."
    )
    db.add(Notification(
        household_id=household.id,
        alert_id=None,
        channel="in_app",
        title=title,
        body=body[:500],
        severity="info",
        status="unread",
    ))
    db.add(SchedulerTick(
        household_id=household.id,
        tick_type=tick_type,
        period_key=period_key,
        status="completed",
        result={
            "period_start": start.isoformat(),
            "period_end": end.isoformat(),
            "income": format_money(income),
            "outflows": format_money(outflows),
            "net_cash_flow": format_money(net),
        },
    ))
    db.flush()
    return True


def run_periodic_household_summaries(
    db: Session, household: Household, *, today: date
) -> dict:
    """Create weekly and monthly in-app summaries on household-local schedule dates."""
    weekly_created = False
    monthly_created = False
    if today.weekday() == 0:
        start = today - timedelta(days=7)
        end = today - timedelta(days=1)
        iso = today.isocalendar()
        weekly_created = _create_periodic_summary(
            db, household, tick_type="weekly_summary",
            period_key=f"{iso.year}-W{iso.week:02d}",
            title="Your weekly household money summary",
            start=start, end=end, today=today,
        )
    if today.day == 1:
        previous_month_end = today - timedelta(days=1)
        start = date(previous_month_end.year, previous_month_end.month, 1)
        monthly_created = _create_periodic_summary(
            db, household, tick_type="monthly_summary",
            period_key=start.strftime("%Y-%m"),
            title="Your monthly household money summary",
            start=start, end=previous_month_end, today=today,
        )
    return {"weekly_created": weekly_created, "monthly_created": monthly_created}


def run_financial_intelligence(
    db: Session,
    household: Household,
    *,
    today: date | None = None,
    include_forecast: bool = False,
) -> dict:
    """Turn current transaction patterns into deduplicated household alerts.

    Only household-shared, cleared/reconciled transactions are considered.
    Alerts are advisory and never post or modify ledger transactions.
    """
    today = today or date.today()
    transactions = (
        db.query(Transaction)
        .filter(
            Transaction.household_id == household.id,
            Transaction.access_scope == "shared",
            Transaction.status.in_(("cleared", "reconciled")),
            Transaction.deleted_at.is_(None),
            Transaction.date >= today - timedelta(days=800),
            Transaction.date <= today,
            Transaction.type.in_(("income", "expense")),
        )
        .order_by(Transaction.date.asc())
        .limit(5000)
        .all()
    )
    patterns = detect_transaction_patterns(transactions, today=today)
    active_recurring: set[tuple[str, UUID, str]] = set()
    active_anomalies: set[UUID] = set()
    created = 0

    for pattern in patterns:
        code = pattern["code"]
        evidence = pattern["evidence"]
        if code in _RECURRING_ALERT_TYPES:
            account_id = UUID(evidence["account_id"])
            payee_hash = sha256(evidence["payee"].encode("utf-8")).hexdigest()[:12]
            period_key = f"{evidence['expected_next_date']}:{payee_hash}"
            active_recurring.add((code, account_id, period_key))
            created += int(
                _upsert_open_alert(
                    db,
                    household_id=household.id,
                    alert_type=code,
                    severity=pattern["severity"],
                    title=pattern["title"],
                    body=pattern["detail"],
                    related_entity_type="account",
                    related_entity_id=account_id,
                    period_key=period_key,
                )
            )
        elif code == "unusually_large_transaction":
            transaction_id = UUID(evidence["transaction_id"])
            active_anomalies.add(transaction_id)
            created += int(
                _upsert_open_alert(
                    db,
                    household_id=household.id,
                    alert_type=code,
                    severity=pattern["severity"],
                    title=pattern["title"],
                    body=pattern["detail"],
                    related_entity_type="transaction",
                    related_entity_id=transaction_id,
                    period_key=str(transaction_id),
                )
            )

    # A newly recorded payment advances the expected date. Close obsolete
    # recurring alerts so the household is not left with stale reminders.
    recurring_alerts = (
        db.query(Alert)
        .filter(
            Alert.household_id == household.id,
            Alert.type.in_(tuple(_RECURRING_ALERT_TYPES)),
            Alert.status == "open",
        )
        .all()
    )
    resolved_recurring = 0
    for alert in recurring_alerts:
        key = (alert.type, alert.related_entity_id, alert.period_key)
        if key not in active_recurring:
            _resolve_alert_and_notification(db, alert)
            resolved_recurring += 1

    # Anomaly alerts remain visible until read while the transaction is recent.
    # Corrected, voided or aged-out signals are resolved on the next refresh.
    anomaly_alerts = (
        db.query(Alert)
        .filter(
            Alert.household_id == household.id,
            Alert.type == "unusually_large_transaction",
            Alert.status == "open",
        )
        .all()
    )
    resolved_anomalies = 0
    for alert in anomaly_alerts:
        if alert.related_entity_id not in active_anomalies:
            _resolve_alert_and_notification(db, alert)
            resolved_anomalies += 1

    budget_pace = run_budget_pace_alerts(db, household, today=today)
    cash_flow_trend = run_cash_flow_deterioration_alerts(db, household, today=today)
    forecast_monitoring = None
    if include_forecast:
        try:
            forecast_monitoring = run_forecast_monitoring(db, household, today=today)
        except (CurrencyError, ValueError, TypeError, InvalidOperation) as exc:
            # A malformed or incomplete forecast must not roll back a valid ledger write.
            logger.warning(
                "forecast_monitoring_unavailable household_id=%s error_type=%s",
                household.id,
                type(exc).__name__,
            )
            forecast_monitoring = {
                "status": "unavailable",
                "reason": "forecast_data_unavailable",
            }
    db.flush()
    return {
        "patterns_evaluated": len(patterns),
        "recurring_alerts": len(active_recurring),
        "anomaly_alerts": len(active_anomalies),
        "alerts_created": created,
        "recurring_alerts_resolved": resolved_recurring,
        "anomaly_alerts_resolved": resolved_anomalies,
        "budget_pace": budget_pace,
        "cash_flow_deterioration": cash_flow_trend,
        "forecast_monitoring": forecast_monitoring,
    }

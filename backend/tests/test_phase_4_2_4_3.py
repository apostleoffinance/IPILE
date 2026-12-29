from datetime import date
from uuid import UUID

from fastapi.testclient import TestClient

from app.models.account import Account
from app.models.alert import Alert
from app.models.automation import Notification
from app.models.household import Household
from app.services.financial_intelligence import (
    run_budget_pace_alerts,
    run_cash_flow_deterioration_alerts,
    run_forecast_monitoring,
    run_periodic_household_summaries,
)
from app.services.notifications import sync_notifications_from_alerts
from tests.conftest import TestingSessionLocal, register


def _month_start_offset(today: date, months_back: int) -> date:
    index = today.year * 12 + today.month - 1 - months_back
    year, month_index = divmod(index, 12)
    return date(year, month_index + 1, 1)


def _household_for_account(db, account_id: str) -> Household:
    account = db.query(Account).filter(Account.id == UUID(account_id)).first()
    assert account is not None
    household = db.query(Household).filter(Household.id == account.household_id).first()
    assert household is not None
    return household


def test_cash_flow_deterioration_alert_uses_three_complete_months(client: TestClient):
    register(client, "phase43-cashflow@example.com")
    account = client.post(
        "/api/v1/accounts",
        json={"name": "Current", "type": "bank", "current_balance": "10000.00"},
    ).json()
    today = date.today()
    for index, months_back in enumerate((3, 2, 1)):
        month = _month_start_offset(today, months_back)
        income = client.post(
            "/api/v1/transactions",
            json={
                "account_id": account["id"],
                "amount": "1000.00",
                "type": "income",
                "date": date(month.year, month.month, 5).isoformat(),
                "status": "cleared",
            },
        )
        assert income.status_code == 201, income.text
        expense = client.post(
            "/api/v1/transactions",
            json={
                "account_id": account["id"],
                "amount": str(1100 + index * 100),
                "type": "expense",
                "date": date(month.year, month.month, 6).isoformat(),
                "status": "cleared",
            },
        )
        assert expense.status_code == 201, expense.text

    alerts = client.get("/api/v1/alerts").json()
    matching = [row for row in alerts if row["type"] == "cash_flow_deterioration"]
    assert len(matching) == 1
    assert matching[0]["severity"] == "warning"
    assert "three complete months" in matching[0]["body"]


def test_budget_pace_alert_projects_period_end_spending(client: TestClient):
    register(client, "phase43-budget-pace@example.com")
    account = client.post(
        "/api/v1/accounts",
        json={"name": "Current", "type": "bank", "current_balance": "1000000.00"},
    ).json()
    food = {row["name"]: row for row in client.get("/api/v1/categories").json()}["Food"]
    budget = client.post(
        "/api/v1/budget",
        json={
            "name": "Pace test",
            "categories": [{"category_id": food["id"], "allocated_amount": "100000.00"}],
        },
    )
    assert budget.status_code == 201, budget.text
    today = date.today()
    transaction = client.post(
        "/api/v1/transactions",
        json={
            "account_id": account["id"],
            "amount": "50000.00",
            "type": "expense",
            "date": date(today.year, today.month, 5).isoformat(),
            "category_id": food["id"],
            "status": "cleared",
        },
    )
    assert transaction.status_code == 201, transaction.text

    db = TestingSessionLocal()
    try:
        household = _household_for_account(db, account["id"])
        result = run_budget_pace_alerts(
            db, household, today=date(today.year, today.month, 10)
        )
        db.commit()
        assert result["alerts_created"] == 1
        alert = client.get("/api/v1/alerts").json()
        assert any(row["type"] == "budget_pace" for row in alert)
    finally:
        db.close()


def test_weekly_household_summary_is_idempotent(client: TestClient):
    register(client, "phase43-summary@example.com")
    account = client.post(
        "/api/v1/accounts",
        json={"name": "Current", "type": "bank", "current_balance": "100000.00"},
    ).json()
    db = TestingSessionLocal()
    try:
        household = _household_for_account(db, account["id"])
        monday = date(2026, 12, 28)
        first = run_periodic_household_summaries(db, household, today=monday)
        second = run_periodic_household_summaries(db, household, today=monday)
        db.commit()
        assert first["weekly_created"] is True
        assert second["weekly_created"] is False
        summaries = (
            db.query(Notification)
            .filter(
                Notification.household_id == household.id,
                Notification.title == "Your weekly household money summary",
            )
            .all()
        )
        assert len(summaries) == 1
        assert summaries[0].channel == "in_app"
        assert summaries[0].status == "unread"
    finally:
        db.close()



def test_forecast_monitoring_creates_and_deduplicates_material_risk_alerts(
    client: TestClient, monkeypatch
):
    register(client, "phase43-forecast-alerts@example.com")
    account = client.post(
        "/api/v1/accounts",
        json={"name": "Current", "type": "bank", "current_balance": "100000.00"},
    ).json()
    today = date(2026, 12, 29)
    forecast = {
        "lowest_projected_cash": "50.00",
        "safe_to_spend_context": {"minimum_buffer": "100.00"},
        "timeline": [{
            "kind": "obligation",
            "date": "2026-12-31",
            "amount": "250.00",
            "description": "Recorded obligation",
        }],
    }
    risks = {
        "risks": [
            {
                "rule_code": "FUNDING_SHORTFALL_V1",
                "title": "Projected Safe-to-Spend falls below zero",
                "explanation_text": "The forecast shows a shortfall.",
                "affected_amount": "250.00",
            },
            {
                "rule_code": "MINIMUM_BUFFER_BREACH_V1",
                "title": "Projected Safe-to-Spend falls below the minimum buffer",
                "explanation_text": "The forecast breaches the configured buffer.",
                "affected_amount": "350.00",
            },
        ]
    }
    monkeypatch.setattr(
        "app.services.financial_intelligence.build_cash_flow_forecast_analysis_input",
        lambda *args, **kwargs: forecast,
    )
    monkeypatch.setattr(
        "app.services.financial_intelligence.analyze_forecast_intelligence",
        lambda _forecast: risks,
    )

    db = TestingSessionLocal()
    try:
        household = _household_for_account(db, account["id"])
        original_balance = db.query(Account).filter(
            Account.id == UUID(account["id"])
        ).first().current_balance
        first = run_forecast_monitoring(db, household, today=today)
        created_notifications = sync_notifications_from_alerts(db, household.id)
        second = run_forecast_monitoring(db, household, today=today)
        db.commit()
        assert first["alerts_created"] == 4
        assert len(created_notifications) == 4
        assert second["alerts_created"] == 0
        current_balance = db.query(Account).filter(
            Account.id == UUID(account["id"])
        ).first().current_balance
        assert current_balance == original_balance
        types = {
            row.type
            for row in db.query(Alert).filter(Alert.household_id == household.id).all()
        }
        assert {
            "forecast_funding_shortfall",
            "forecast_buffer_breach",
            "forecast_low_balance",
            "upcoming_payment_due",
        }.issubset(types)
    finally:
        db.close()



def test_cash_flow_deterioration_does_not_treat_missing_months_as_zero(
    client: TestClient,
):
    register(client, "phase43-coverage@example.com")
    account = client.post(
        "/api/v1/accounts",
        json={"name": "Current", "type": "bank", "current_balance": "100000.00"},
    ).json()
    db = TestingSessionLocal()
    try:
        household = _household_for_account(db, account["id"])
        result = run_cash_flow_deterioration_alerts(
            db, household, today=date(2026, 12, 29)
        )
        db.commit()
        assert result["coverage_complete"] is False
        assert result["alert_triggered"] is False
        assert result["alerts_resolved"] == 0
    finally:
        db.close()



def test_monthly_household_summary_is_idempotent(client: TestClient):
    register(client, "phase43-monthly-summary@example.com")
    account = client.post(
        "/api/v1/accounts",
        json={"name": "Current", "type": "bank", "current_balance": "100000.00"},
    ).json()
    db = TestingSessionLocal()
    try:
        household = _household_for_account(db, account["id"])
        first = run_periodic_household_summaries(
            db, household, today=date(2027, 1, 1)
        )
        second = run_periodic_household_summaries(
            db, household, today=date(2027, 1, 1)
        )
        db.commit()
        assert first["monthly_created"] is True
        assert second["monthly_created"] is False
        summaries = (
            db.query(Notification)
            .filter(
                Notification.household_id == household.id,
                Notification.title == "Your monthly household money summary",
            )
            .all()
        )
        assert len(summaries) == 1
    finally:
        db.close()

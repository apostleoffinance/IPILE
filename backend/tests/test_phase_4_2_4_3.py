from datetime import date
from uuid import UUID

from fastapi.testclient import TestClient

from app.models.account import Account
from app.models.automation import Notification
from app.models.household import Household
from app.services.financial_intelligence import (
    run_budget_pace_alerts,
    run_periodic_household_summaries,
)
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

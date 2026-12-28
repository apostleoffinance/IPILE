from datetime import date, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from tests.conftest import register


def test_cash_flow_forecast_returns_dated_recurring_and_obligation_events(client: TestClient):
    register(client, "forecast-timeline-owner@example.com")
    account = client.post(
        "/api/v1/accounts",
        json={"name": "Household current", "type": "bank", "current_balance": "2000000.00"},
    )
    assert account.status_code == 201, account.text
    account_id = account.json()["id"]
    first_due = date.today() + timedelta(days=1)
    recurring_income = client.post(
        "/api/v1/recurring",
        json={
            "account_id": account_id,
            "amount": "500000.00",
            "type": "income",
            "frequency": "monthly",
            "next_date": first_due.isoformat(),
            "description": "Salary",
        },
    )
    assert recurring_income.status_code == 201, recurring_income.text
    recurring_bill = client.post(
        "/api/v1/recurring",
        json={
            "account_id": account_id,
            "amount": "40000.00",
            "type": "expense",
            "frequency": "weekly",
            "next_date": first_due.isoformat(),
            "description": "Internet",
        },
    )
    assert recurring_bill.status_code == 201, recurring_bill.text
    obligation = client.post(
        "/api/v1/obligations",
        json={
            "name": "School fees",
            "amount": "250000.00",
            "frequency": "one_time",
            "next_due_date": (date.today() + timedelta(days=2)).isoformat(),
        },
    )
    assert obligation.status_code == 201, obligation.text

    before = (
        len(client.get("/api/v1/transactions").json()),
        len(client.get("/api/v1/recurring").json()),
        len(client.get("/api/v1/obligations").json()),
    )
    response = client.get("/api/v1/cash-flow/forecast?horizon_days=30")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["source"] == "IPILE_cash_flow_forecast_engine"
    assert body["horizon_days"] == 30
    assert body["opening_cash"] == "2000000.00"
    assert body["read_only"] is True
    assert body["persisted"] is False
    after = (
        len(client.get("/api/v1/transactions").json()),
        len(client.get("/api/v1/recurring").json()),
        len(client.get("/api/v1/obligations").json()),
    )
    assert before == after
    kinds = {row["kind"] for row in body["timeline"]}
    assert "scheduled_income" in kinds
    assert "scheduled_expense" in kinds
    assert "obligation" in kinds
    assert any(row["description"] == "Salary" for row in body["timeline"])
    assert any(row["description"] == "School fees" for row in body["timeline"])
    same_day = [row for row in body["timeline"] if row["date"] == first_due.isoformat()]
    assert [row["kind"] for row in same_day[:2]] == ["scheduled_expense", "scheduled_income"]
    assert body["projected_closing_cash"] != body["opening_cash"]
    assert body["timeline_truncated"] is False


def test_cash_flow_forecast_rejects_unsupported_horizons(client: TestClient):
    register(client, "forecast-horizon-owner@example.com")
    response = client.get("/api/v1/cash-flow/forecast?horizon_days=45")
    assert response.status_code == 400
    assert "horizon_days must be one of" in response.json()["detail"]


def test_cash_flow_forecast_is_owner_partner_only(client: TestClient):
    register(client, "forecast-role-owner@example.com")
    response = client.get("/api/v1/cash-flow/forecast?horizon_days=30")
    assert response.status_code == 200



def test_cash_flow_forecast_includes_empty_months_and_buffer_adjustment(client: TestClient):
    register(client, "forecast-flat-months@example.com")
    response = client.get("/api/v1/cash-flow/forecast?horizon_days=90")
    assert response.status_code == 200, response.text
    body = response.json()
    assert len(body["monthly"]) >= 3
    assert all(row["inflows"] == "0.00" for row in body["monthly"])
    assert all(row["outflows"] == "0.00" for row in body["monthly"])
    assert Decimal(body["projected_closing_after_minimum_buffer"]) == (
        Decimal(body["projected_closing_safe_to_spend"])
        - Decimal(body["safe_to_spend_context"]["minimum_buffer"])
    )



@pytest.mark.parametrize("horizon_days", [7, 30, 90, 180, 365])
def test_cash_flow_forecast_supports_all_product_horizons(
    client: TestClient, horizon_days: int
):
    register(client, f"forecast-horizon-{horizon_days}@example.com")
    response = client.get(
        f"/api/v1/cash-flow/forecast?horizon_days={horizon_days}"
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["horizon_days"] == horizon_days
    assert body["horizon_end"] == (
        date.today() + timedelta(days=horizon_days)
    ).isoformat()
    assert body["cash_basis"]
    assert body["timeline_truncated"] is False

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



@pytest.mark.parametrize("horizon_days", [7, 30, 60, 90, 180, 365])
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



def test_cash_flow_forecast_flags_negative_balance_after_scheduled_bill(client: TestClient):
    register(client, "forecast-negative-balance@example.com")
    account = client.post(
        "/api/v1/accounts",
        json={"name": "Low-balance current", "type": "bank", "current_balance": "10000.00"},
    )
    assert account.status_code == 201, account.text
    due = date.today() + timedelta(days=1)
    recurring = client.post(
        "/api/v1/recurring",
        json={
            "account_id": account.json()["id"],
            "amount": "25000.00",
            "type": "expense",
            "frequency": "once",
            "next_date": due.isoformat(),
            "description": "Rent top-up",
        },
    )
    assert recurring.status_code == 201, recurring.text

    response = client.get("/api/v1/cash-flow/forecast?horizon_days=7")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["funding_shortfall"] is True
    assert Decimal(body["lowest_projected_safe_to_spend"]) < Decimal("0.00")
    event = next(row for row in body["timeline"] if row["description"] == "Rent top-up")
    assert event["funding_shortfall"] is True


def test_cash_flow_forecast_flags_minimum_buffer_breach(client: TestClient):
    from tests.conftest import TestingSessionLocal
    from app.models.household import Household

    register(client, "forecast-buffer-breach@example.com")
    db = TestingSessionLocal()
    try:
        household = db.query(Household).first()
        assert household is not None
        household.minimum_buffer_amount = Decimal("50000.00")
        db.commit()
    finally:
        db.close()

    account = client.post(
        "/api/v1/accounts",
        json={"name": "Buffer test account", "type": "bank", "current_balance": "100000.00"},
    )
    assert account.status_code == 201, account.text
    due = date.today() + timedelta(days=1)
    recurring = client.post(
        "/api/v1/recurring",
        json={
            "account_id": account.json()["id"],
            "amount": "60000.00",
            "type": "expense",
            "frequency": "once",
            "next_date": due.isoformat(),
            "description": "Buffer test bill",
        },
    )
    assert recurring.status_code == 201, recurring.text

    response = client.get("/api/v1/cash-flow/forecast?horizon_days=7")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["minimum_buffer_breached"] is True
    assert Decimal(body["lowest_projected_after_minimum_buffer"]) < Decimal("0.00")
    event = next(row for row in body["timeline"] if row["description"] == "Buffer test bill")
    assert event["minimum_buffer_breached"] is True


def test_forecast_is_read_only_for_financial_rows_and_recurring_schedule(client: TestClient):
    from tests.conftest import TestingSessionLocal
    from app.models.account import Account
    from app.models.obligation import Obligation, ObligationOccurrence
    from app.models.recurring import RecurringTransaction
    from app.models.transaction import Transaction

    register(client, "forecast-read-only-deep@example.com")
    account = client.post(
        "/api/v1/accounts",
        json={"name": "Read-only account", "type": "bank", "current_balance": "500000.00"},
    )
    assert account.status_code == 201, account.text
    due = date.today() + timedelta(days=1)
    recurring = client.post(
        "/api/v1/recurring",
        json={
            "account_id": account.json()["id"],
            "amount": "10000.00",
            "type": "expense",
            "frequency": "weekly",
            "next_date": due.isoformat(),
            "description": "Read-only recurring expense",
        },
    )
    assert recurring.status_code == 201, recurring.text
    obligation = client.post(
        "/api/v1/obligations",
        json={
            "name": "Read-only obligation",
            "amount": "20000.00",
            "frequency": "one_time",
            "next_due_date": (due + timedelta(days=1)).isoformat(),
        },
    )
    assert obligation.status_code == 201, obligation.text

    def snapshot():
        db = TestingSessionLocal()
        try:
            return {
                "transactions": db.query(Transaction).count(),
                "accounts": db.query(Account).count(),
                "recurring": [
                    (str(row.id), row.next_date.isoformat(), row.is_active)
                    for row in db.query(RecurringTransaction).order_by(RecurringTransaction.id)
                ],
                "obligations": [
                    (str(row.id), row.status, row.next_due_date.isoformat())
                    for row in db.query(Obligation).order_by(Obligation.id)
                ],
                "occurrences": [
                    (str(row.id), row.status, row.due_date.isoformat(), str(row.funded_amount))
                    for row in db.query(ObligationOccurrence).order_by(ObligationOccurrence.id)
                ],
            }
        finally:
            db.close()

    before = snapshot()
    first = client.get("/api/v1/cash-flow/forecast?horizon_days=30")
    second = client.get("/api/v1/cash-flow/forecast?horizon_days=30")
    after = snapshot()
    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text
    assert first.json() == second.json()
    assert first.json()["read_only"] is True
    assert first.json()["persisted"] is False
    assert before == after



def test_private_forecast_analysis_input_keeps_events_beyond_public_api_cap(client: TestClient):
    from tests.conftest import TestingSessionLocal
    from app.models.household import Household
    from app.services.cash_flow_forecast import (
        build_cash_flow_forecast,
        build_cash_flow_forecast_analysis_input,
    )
    from app.services.forecast_intelligence import analyze_forecast_intelligence

    register(client, "forecast-private-analysis-input@example.com")
    account = client.post(
        "/api/v1/accounts",
        json={"name": "Complete timeline account", "type": "bank", "current_balance": "1000000.00"},
    )
    assert account.status_code == 201, account.text
    for description in ("Daily expense A", "Daily expense B"):
        response = client.post(
            "/api/v1/recurring",
            json={
                "account_id": account.json()["id"],
                "amount": "10.00",
                "type": "expense",
                "frequency": "daily",
                "next_date": date.today().isoformat(),
                "description": description,
            },
        )
        assert response.status_code == 201, response.text

    db = TestingSessionLocal()
    try:
        household = db.query(Household).first()
        assert household is not None
        public = build_cash_flow_forecast(db, household, horizon_days=365, today=date.today())
        private = build_cash_flow_forecast_analysis_input(
            db, household, horizon_days=365, today=date.today()
        )
    finally:
        db.close()

    assert public["timeline_truncated"] is True
    assert len(public["timeline"]) == 500
    assert private["timeline_truncated"] is False
    assert private["public_timeline_truncated"] is True
    assert len(private["timeline"]) == private["event_count"]
    assert len(private["timeline"]) > 500
    assert private["read_only"] is True
    assert private["persisted"] is False
    intelligence = analyze_forecast_intelligence(private)
    assert intelligence["summary"]["event_count"] == private["event_count"]
    assert intelligence["read_only"] is True
    assert intelligence["persisted"] is False



def test_forecast_intelligence_api_is_read_only_and_rejects_unsupported_horizon(client: TestClient):
    register(client, "forecast-intelligence-api-owner@example.com")
    before = (
        len(client.get("/api/v1/transactions").json()),
        len(client.get("/api/v1/recurring").json()),
        len(client.get("/api/v1/obligations").json()),
    )
    response = client.get("/api/v1/cash-flow/forecast/intelligence?horizon_days=30")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["schema_version"] == "forecast_intelligence.v1"
    assert body["read_only"] is True
    assert body["persisted"] is False
    evidence_refs = {item["evidence_ref"] for item in body["evidence"]}
    risk_refs = {item["risk_ref"] for item in body["risks"]}
    for risk in body["risks"]:
        assert set(risk["evidence_refs"]).issubset(evidence_refs)
    for recommendation in body["recommendations"]:
        assert recommendation["triggered_by_risk_ref"] in risk_refs
        assert set(recommendation["evidence_refs"]).issubset(evidence_refs)
        assert recommendation["execution_status"] == "not_executed"
    after = (
        len(client.get("/api/v1/transactions").json()),
        len(client.get("/api/v1/recurring").json()),
        len(client.get("/api/v1/obligations").json()),
    )
    assert before == after

    unsupported = client.get("/api/v1/cash-flow/forecast/intelligence?horizon_days=45")
    assert unsupported.status_code == 422

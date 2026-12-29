from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from fastapi.testclient import TestClient

from app.models.account import Account
from app.models.category import Category
from app.models.banking import BankConnection, ReconciliationSession
from app.models.household import Household
from app.models.member import HouseholdMember
from app.models.obligation import Obligation
from app.models.receipt import ReceiptDocument
from app.models.transaction import Transaction
from app.services.mono import MonoAPIError
from app.services.import_adapters import ImportRow
from app.services.imports import apply_import_rows
from tests.conftest import TestingSessionLocal, register


def _create_connection(account_id: str) -> str:
    db = TestingSessionLocal()
    try:
        account = db.query(Account).filter(Account.id == UUID(account_id)).first()
        assert account is not None
        member = db.query(HouseholdMember).filter(
            HouseholdMember.household_id == account.household_id,
            HouseholdMember.role == "owner",
        ).first()
        assert member is not None
        row = BankConnection(
            household_id=account.household_id,
            account_id=account.id,
            created_by_member_id=member.id,
            provider="mono",
            link_reference="phase56-link-reference",
            status="active",
            data_status="AVAILABLE",
            currency=account.currency,
        )
        db.add(row)
        db.commit()
        return str(row.id)
    finally:
        db.close()


def _fake_reconciliation_session(db, connection, account):
    row = ReconciliationSession(
        household_id=connection.household_id,
        account_id=account.id,
        created_by_member_id=connection.created_by_member_id,
        source="mono",
        status="review",
        total_rows=3,
        duplicate_rows=1,
        rejected_rows=2,
        matched_count=1,
        suggested_count=1,
        unmatched_count=1,
        conflict_count=0,
    )
    db.add(row)
    db.flush()
    return row


def test_bank_sync_history_persists_counts_and_scopes_to_household(
    client: TestClient, monkeypatch
):
    from app.api.v1 import bank_connections as api

    register(client, "phase56-bank-sync@example.com")
    account = client.post(
        "/api/v1/accounts",
        json={"name": "Current", "type": "bank", "current_balance": "50000.00"},
    ).json()
    connection_id = _create_connection(account["id"])

    class FakeClient:
        def close(self):
            return None

    monkeypatch.setattr(api, "_client", lambda: (None, FakeClient()))
    monkeypatch.setattr(api, "create_mono_session", _fake_reconciliation_session)

    response = client.post(f"/api/v1/bank-connections/{connection_id}/sync")
    assert response.status_code == 200, response.text
    run = response.json()["sync_run"]
    assert run["status"] == "partial"
    assert run["fetched_count"] == 6
    assert run["staged_count"] == 3
    assert run["duplicate_count"] == 1
    assert run["rejected_count"] == 2

    history = client.get(f"/api/v1/bank-connections/{connection_id}/sync-runs")
    assert history.status_code == 200
    assert len(history.json()) == 1
    assert history.json()[0]["id"] == run["id"]


def test_failed_bank_sync_can_be_retried_safely(
    client: TestClient, monkeypatch
):
    from app.api.v1 import bank_connections as api

    register(client, "phase56-bank-retry@example.com")
    account = client.post(
        "/api/v1/accounts",
        json={"name": "Current", "type": "bank", "current_balance": "50000.00"},
    ).json()
    connection_id = _create_connection(account["id"])

    class FakeClient:
        def close(self):
            return None

    monkeypatch.setattr(api, "_client", lambda: (None, FakeClient()))
    calls = {"count": 0}

    def flaky_sync(db, connection, account, client):
        calls["count"] += 1
        if calls["count"] == 1:
            raise MonoAPIError("provider unavailable")
        row = _fake_reconciliation_session(db, connection, account)
        row.rejected_rows = 0
        return row

    monkeypatch.setattr(api, "create_mono_session", flaky_sync)
    failed = client.post(f"/api/v1/bank-connections/{connection_id}/sync")
    assert failed.status_code == 502
    history = client.get(f"/api/v1/bank-connections/{connection_id}/sync-runs").json()
    assert history[0]["status"] == "failed"
    retried = client.post(
        f"/api/v1/bank-connections/{connection_id}/sync-runs/{history[0]['id']}/retry"
    )
    assert retried.status_code == 200, retried.text
    assert retried.json()["sync_run"]["status"] == "succeeded"
    assert retried.json()["sync_run"]["attempt"] == 2
    assert retried.json()["sync_run"]["retry_of_id"] == history[0]["id"]


def test_invoice_ocr_can_create_one_time_payable_without_posting_expense(
    client: TestClient, monkeypatch
):
    from app.api.v1 import receipts as api

    register(client, "phase56-invoice@example.com")
    account = client.post(
        "/api/v1/accounts",
        json={"name": "Current", "type": "bank", "current_balance": "80000.00"},
    ).json()
    monkeypatch.setattr(
        api,
        "extract_receipt",
        lambda *_: {
            "document_type": "invoice",
            "document_reference": "INV-2026-041",
            "due_date": "2027-01-15",
            "date": "2026-12-20",
            "amount": "25000.00",
            "currency": "NGN",
            "merchant": "Utility Services Ltd",
            "overall_confidence": 0.91,
            "field_confidence": {"merchant": 0.9, "date": 0.9, "amount": 0.95},
            "warnings": [],
        },
    )
    preview = client.post(
        "/api/v1/receipts/preview",
        data={"account_id": account["id"], "document_type": "invoice"},
        files={"file": ("invoice.png", b"\x89PNG\r\n\x1a\ninvoice", "image/png")},
    )
    assert preview.status_code == 201, preview.text
    assert preview.json()["document_type"] == "invoice"
    assert preview.json()["document_reference"] == "INV-2026-041"

    payable = client.post(f"/api/v1/receipts/{preview.json()['id']}/record-payable")
    assert payable.status_code == 200, payable.text
    assert payable.json()["obligation"]["amount"] == "25000.00"
    assert payable.json()["obligation"]["due_date"] == "2027-01-15"

    db = TestingSessionLocal()
    try:
        account_row = db.query(Account).filter(Account.id == UUID(account["id"])).first()
        assert account_row is not None
        obligations = db.query(Obligation).filter(
            Obligation.household_id == account_row.household_id
        ).all()
        assert len(obligations) == 1
        assert obligations[0].frequency == "one_time"
        assert db.query(Transaction).filter(Transaction.household_id == obligations[0].household_id).count() == 0
        receipt = db.query(ReceiptDocument).filter(
            ReceiptDocument.id == UUID(preview.json()["id"])
        ).first()
        assert receipt is not None
        assert receipt.obligation_id == obligations[0].id
        assert receipt.status == "approved"
    finally:
        db.close()

    repeated = client.post(f"/api/v1/receipts/{preview.json()['id']}/record-payable")
    assert repeated.status_code == 200
    assert repeated.json()["obligation"]["id"] == payable.json()["obligation"]["id"]


def test_investment_performance_tracks_realized_unrealized_and_dividends(
    client: TestClient,
):
    register(client, "phase56-investment-performance@example.com")
    account = client.post(
        "/api/v1/accounts",
        json={"name": "Brokerage cash", "type": "bank", "current_balance": "200000.00"},
    ).json()
    investment = client.post(
        "/api/v1/investments",
        json={"name": "Index fund", "type": "fund", "current_value": "0.00", "cost_basis": "0.00"},
    )
    assert investment.status_code == 201, investment.text
    investment_id = investment.json()["id"]

    buy = client.post(
        f"/api/v1/investments/{investment_id}/transactions",
        json={"type": "buy", "amount": "100000.00", "date": date.today().isoformat(), "account_id": account["id"]},
    )
    assert buy.status_code == 201, buy.text
    valuation = client.post(
        f"/api/v1/investments/{investment_id}/valuation",
        json={"current_value": "120000.00", "as_of": date.today().isoformat(), "note": "Broker statement valuation"},
    )
    assert valuation.status_code == 200, valuation.text

    sale = client.post(
        f"/api/v1/investments/{investment_id}/transactions",
        json={"type": "sell", "amount": "60000.00", "date": date.today().isoformat(), "account_id": account["id"]},
    )
    assert sale.status_code == 201, sale.text
    assert sale.json()["cost_basis_released"] == "50000.00"
    assert sale.json()["realized_gain"] == "10000.00"

    dividend = client.post(
        f"/api/v1/investments/{investment_id}/transactions",
        json={"type": "dividend", "amount": "5000.00", "date": date.today().isoformat(), "account_id": account["id"]},
    )
    assert dividend.status_code == 201, dividend.text
    holdings = client.get("/api/v1/investments").json()
    assert holdings[0]["current_value"] == "60000.00"
    assert holdings[0]["cost_basis"] == "50000.00"

    performance = client.get("/api/v1/wealth/performance")
    assert performance.status_code == 200, performance.text
    result = performance.json()
    assert result["current_value"] == "60000.00"
    assert result["remaining_cost_basis"] == "50000.00"
    assert result["realized_gain"] == "10000.00"
    assert result["dividend_income"] == "5000.00"
    assert result["unrealized_gain"] == "10000.00"
    assert result["total_return"] == "25000.00"
    assert result["return_percent"] == "25.00"
    assert result["allocation"][0]["type"] == "fund"
    assert result["household_allocation"]
    assert result["read_only"] is True



def test_imports_apply_deterministic_household_category_suggestions(
    client: TestClient,
):
    register(client, "phase56-categorization@example.com")
    account_data = client.post(
        "/api/v1/accounts",
        json={"name": "Current", "type": "bank", "current_balance": "50000.00"},
    ).json()
    db = TestingSessionLocal()
    try:
        account = db.query(Account).filter(Account.id == UUID(account_data["id"])).first()
        assert account is not None
        household = db.query(Household).filter(Household.id == account.household_id).first()
        assert household is not None
        category = Category(
            household_id=household.id,
            name="Groceries",
            kind="expense",
            is_system=False,
        )
        db.add(category)
        db.flush()
        row = ImportRow(
            date=date.today(),
            amount=Decimal("4500.00"),
            type="expense",
            description="Weekly supermarket grocery purchase",
            merchant="Neighbourhood Supermarket",
            external_id="phase56-category-001",
        )
        job = apply_import_rows(
            db, household, account, [row], source="csv", filename="statement.csv"
        )
        db.commit()
        assert job.created_count == 1
        assert job.result["category_suggestions_applied"] == 1
        transaction = db.query(Transaction).filter(
            Transaction.household_id == household.id,
            Transaction.external_id == "phase56-category-001",
        ).first()
        assert transaction is not None
        assert transaction.category_id == category.id
    finally:
        db.close()



def test_historical_investment_valuation_does_not_overwrite_current_value(
    client: TestClient,
):
    register(client, "phase56-historical-valuation@example.com")
    created = client.post(
        "/api/v1/investments",
        json={"name": "Treasury fund", "type": "fund", "current_value": "100000.00", "cost_basis": "95000.00"},
    )
    assert created.status_code == 201, created.text
    response = client.post(
        f"/api/v1/investments/{created.json()['id']}/valuation",
        json={
            "current_value": "90000.00",
            "as_of": (date.today() - timedelta(days=1)).isoformat(),
            "note": "Prior statement valuation",
        },
    )
    assert response.status_code == 200, response.text
    current = client.get("/api/v1/investments").json()[0]
    assert current["current_value"] == "100000.00"
    performance = client.get("/api/v1/wealth/performance").json()
    holding = performance["holdings"][0]
    assert holding["current_value"] == "100000.00"
    assert len(holding["valuation_history"]) >= 2



def test_bank_sync_history_is_not_visible_to_another_household(client: TestClient):
    register(client, "phase56-bank-scope-a@example.com")
    account = client.post(
        "/api/v1/accounts",
        json={"name": "Current A", "type": "bank", "current_balance": "10000.00"},
    ).json()
    connection_id = _create_connection(account["id"])

    register(client, "phase56-bank-scope-b@example.com")
    response = client.get(
        f"/api/v1/bank-connections/{connection_id}/sync-runs"
    )
    assert response.status_code == 404

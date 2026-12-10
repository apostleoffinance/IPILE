from fastapi.testclient import TestClient

from tests.conftest import register


def test_delete_income_source_hides_it_but_preserves_historical_entry(client: TestClient) -> None:
    register(client, "income-source-delete@example.com", "Income Owner")
    source = client.post(
        "/api/v1/income/sources",
        json={"name": "Salary", "expected_amount": "250000.00"},
    )
    assert source.status_code == 201, source.text
    account = client.post(
        "/api/v1/accounts",
        json={"name": "Main", "type": "bank", "current_balance": "100000.00"},
    )
    assert account.status_code == 201, account.text
    entry = client.post(
        "/api/v1/income",
        json={
            "account_id": account.json()["id"],
            "amount": "50000.00",
            "date": "2026-12-01",
            "income_source_id": source.json()["id"],
        },
    )
    assert entry.status_code == 201, entry.text

    deleted = client.delete(f"/api/v1/income/sources/{source.json()['id']}")
    assert deleted.status_code == 204, deleted.text
    assert all(
        row["id"] != source.json()["id"]
        for row in client.get("/api/v1/income/sources").json()
    )
    history = client.get("/api/v1/income").json()
    assert any(row["id"] == entry.json()["id"] for row in history)
    assert client.delete(f"/api/v1/income/sources/{source.json()['id']}").status_code == 404


def test_delete_income_entry_reverses_account_balance_and_hides_entry(client: TestClient) -> None:
    register(client, "income-entry-delete@example.com", "Income Owner")
    account = client.post(
        "/api/v1/accounts",
        json={"name": "Main", "type": "bank", "current_balance": "100000.00"},
    )
    assert account.status_code == 201, account.text
    entry = client.post(
        "/api/v1/income",
        json={
            "account_id": account.json()["id"],
            "amount": "50000.00",
            "date": "2026-12-01",
        },
    )
    assert entry.status_code == 201, entry.text
    after_create = client.get("/api/v1/accounts").json()
    created_account = next(
        row for row in after_create if row["id"] == account.json()["id"]
    )
    assert created_account["current_balance"] == "150000.00"

    deleted = client.delete(f"/api/v1/income/{entry.json()['id']}")
    assert deleted.status_code == 204, deleted.text
    after_delete = client.get("/api/v1/accounts").json()
    deleted_account = next(
        row for row in after_delete if row["id"] == account.json()["id"]
    )
    assert deleted_account["current_balance"] == "100000.00"
    assert all(row["id"] != entry.json()["id"] for row in client.get("/api/v1/income").json())
    assert client.delete(f"/api/v1/income/{entry.json()['id']}").status_code == 404


def test_delete_income_rejects_non_income_transaction(client: TestClient) -> None:
    register(client, "income-delete-scope@example.com", "Income Owner")
    account = client.post(
        "/api/v1/accounts",
        json={"name": "Main", "type": "bank", "current_balance": "100000.00"},
    )
    expense = client.post(
        "/api/v1/transactions",
        json={
            "account_id": account.json()["id"],
            "amount": "1000.00",
            "type": "expense",
            "date": "2026-12-01",
        },
    )
    assert expense.status_code == 201, expense.text
    assert client.delete(f"/api/v1/income/{expense.json()['id']}").status_code == 404


def test_delete_pending_income_releases_available_balance(client: TestClient) -> None:
    register(client, "pending-income-delete@example.com", "Income Owner")
    account = client.post(
        "/api/v1/accounts",
        json={"name": "Main", "type": "bank", "current_balance": "100000.00"},
    )
    entry = client.post(
        "/api/v1/income",
        json={
            "account_id": account.json()["id"],
            "amount": "50000.00",
            "date": "2026-12-01",
            "status": "pending",
        },
    )
    assert entry.status_code == 201, entry.text
    reserved = client.get("/api/v1/accounts").json()
    reserved_account = next(row for row in reserved if row["id"] == account.json()["id"])
    assert reserved_account["current_balance"] == "100000.00"
    assert reserved_account["available_balance"] == "150000.00"

    deleted = client.delete(f"/api/v1/income/{entry.json()['id']}")
    assert deleted.status_code == 204, deleted.text
    restored = client.get("/api/v1/accounts").json()
    restored_account = next(row for row in restored if row["id"] == account.json()["id"])
    assert restored_account["current_balance"] == "100000.00"
    assert restored_account["available_balance"] == "100000.00"

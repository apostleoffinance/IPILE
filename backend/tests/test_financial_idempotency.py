from fastapi.testclient import TestClient

from tests.conftest import register


def _account(client: TestClient) -> dict:
    response = client.post(
        "/api/v1/accounts",
        json={"name": "Main", "type": "bank", "current_balance": "100000.00"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _income_payload(account_id: str, amount: str = "50000.00") -> dict:
    return {
        "account_id": account_id,
        "amount": amount,
        "date": "2026-12-10",
        "description": "Salary",
    }


def test_income_idempotency_replays_original_transaction_and_balance(client: TestClient) -> None:
    register(client, "idempotent-income@example.com", "Income Owner")
    account = _account(client)
    key = "income-save-double-tap-0001"
    headers = {"Idempotency-Key": key}
    payload = _income_payload(account["id"])

    first = client.post("/api/v1/income", json=payload, headers=headers)
    replay = client.post("/api/v1/income", json=payload, headers=headers)

    assert first.status_code == 201, first.text
    assert replay.status_code == 201, replay.text
    assert replay.headers.get("Idempotency-Replayed") == "true"
    assert replay.json()["id"] == first.json()["id"]
    assert len(client.get("/api/v1/income").json()) == 1
    refreshed = client.get("/api/v1/accounts").json()
    refreshed_account = next(row for row in refreshed if row["id"] == account["id"])
    assert refreshed_account["current_balance"] == "150000.00"


def test_idempotency_key_cannot_be_reused_for_a_different_request(client: TestClient) -> None:
    register(client, "idempotency-payload-mismatch@example.com", "Income Owner")
    account = _account(client)
    headers = {"Idempotency-Key": "income-save-reused-key-001"}
    first = client.post("/api/v1/income", json=_income_payload(account["id"]), headers=headers)
    changed = client.post(
        "/api/v1/income",
        json=_income_payload(account["id"], "75000.00"),
        headers=headers,
    )

    assert first.status_code == 201, first.text
    assert changed.status_code == 409
    assert "different request" in changed.json()["detail"]
    assert len(client.get("/api/v1/income").json()) == 1
    refreshed = client.get("/api/v1/accounts").json()
    refreshed_account = next(row for row in refreshed if row["id"] == account["id"])
    assert refreshed_account["current_balance"] == "150000.00"


def test_distinct_keys_allow_legitimate_identical_income_entries(client: TestClient) -> None:
    register(client, "idempotency-legitimate-repeat@example.com", "Income Owner")
    account = _account(client)
    payload = _income_payload(account["id"])
    first = client.post(
        "/api/v1/income", json=payload,
        headers={"Idempotency-Key": "salary-entry-2026-001"},
    )
    second = client.post(
        "/api/v1/income", json=payload,
        headers={"Idempotency-Key": "salary-entry-2026-002"},
    )

    assert first.status_code == 201, first.text
    assert second.status_code == 201, second.text
    assert first.json()["id"] != second.json()["id"]
    assert len(client.get("/api/v1/income").json()) == 2
    refreshed = client.get("/api/v1/accounts").json()
    refreshed_account = next(row for row in refreshed if row["id"] == account["id"])
    assert refreshed_account["current_balance"] == "200000.00"


def test_transaction_endpoint_replays_the_same_financial_effect(client: TestClient) -> None:
    register(client, "idempotency-transaction@example.com", "Income Owner")
    account = _account(client)
    payload = {
        "account_id": account["id"],
        "amount": "12000.00",
        "type": "expense",
        "date": "2026-12-10",
        "description": "Groceries",
    }
    headers = {"Idempotency-Key": "expense-save-double-tap-01"}
    first = client.post("/api/v1/transactions", json=payload, headers=headers)
    replay = client.post("/api/v1/transactions", json=payload, headers=headers)

    assert first.status_code == 201, first.text
    assert replay.status_code == 201, replay.text
    assert replay.headers.get("Idempotency-Replayed") == "true"
    assert replay.json()["id"] == first.json()["id"]
    refreshed = client.get("/api/v1/accounts").json()
    refreshed_account = next(row for row in refreshed if row["id"] == account["id"])
    assert refreshed_account["current_balance"] == "88000.00"


def test_invalid_idempotency_key_is_rejected(client: TestClient) -> None:
    register(client, "idempotency-invalid-key@example.com", "Income Owner")
    account = _account(client)
    response = client.post(
        "/api/v1/income",
        json=_income_payload(account["id"]),
        headers={"Idempotency-Key": "invalid key!!"},
    )
    assert response.status_code == 400


def test_income_source_creation_replays_original_source(client: TestClient) -> None:
    register(client, "idempotent-income-source@example.com", "Income Owner")
    payload = {"name": "Salary", "expected_amount": "250000.00"}
    headers = {"Idempotency-Key": "income-source-double-tap-01"}
    first = client.post("/api/v1/income/sources", json=payload, headers=headers)
    replay = client.post("/api/v1/income/sources", json=payload, headers=headers)

    assert first.status_code == 201, first.text
    assert replay.status_code == 201, replay.text
    assert replay.headers.get("Idempotency-Replayed") == "true"
    assert replay.json()["id"] == first.json()["id"]
    assert len(client.get("/api/v1/income/sources").json()) == 1

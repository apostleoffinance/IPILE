from datetime import date, timedelta

from fastapi.testclient import TestClient

from tests.conftest import login, register



def test_business_cash_flow_and_consolidated_report_are_period_scoped(client: TestClient) -> None:
    register(client, "phase78-business-report@example.com")
    household_account = client.post(
        "/api/v1/accounts",
        json={"name": "Household current", "type": "bank", "current_balance": "1000000.00"},
    ).json()
    business = client.post(
        "/api/v1/businesses", json={"name": "Trading company", "type": "services"}
    ).json()
    day = date.today().isoformat()

    contribution = client.post(
        f"/api/v1/businesses/{business['id']}/transactions",
        json={
            "type": "capital_contribution",
            "amount": "200000.00",
            "date": day,
            "account_id": household_account["id"],
        },
    )
    assert contribution.status_code == 200, contribution.text
    for tx_type, amount in (
        ("revenue", "500000.00"),
        ("expense", "125000.00"),
    ):
        response = client.post(
            f"/api/v1/businesses/{business['id']}/transactions",
            json={"type": tx_type, "amount": amount, "date": day},
        )
        assert response.status_code == 200, response.text

    cash_flow = client.get(f"/api/v1/businesses/{business['id']}/cash-flow")
    assert cash_flow.status_code == 200, cash_flow.text
    body = cash_flow.json()
    assert body["operating_inflows"] == "500000.00"
    assert body["operating_outflows"] == "125000.00"
    assert body["operating_net_cash_flow"] == "375000.00"
    assert body["capital_contributions"] == "200000.00"
    assert body["net_cash_flow"] == "575000.00"
    assert body["current_business_cash"] == "575000.00"

    second_business = client.post(
        "/api/v1/businesses", json={"name": "Consulting company", "type": "services"}
    ).json()
    for tx_type, amount in (("revenue", "50000.00"), ("expense", "10000.00")):
        response = client.post(
            f"/api/v1/businesses/{second_business['id']}/transactions",
            json={"type": tx_type, "amount": amount, "date": day},
        )
        assert response.status_code == 200, response.text

    consolidated = client.get("/api/v1/businesses/reports/consolidated")
    assert consolidated.status_code == 200, consolidated.text
    report = consolidated.json()
    assert report["totals"]["operating_net_cash_flow"] == "415000.00"
    assert report["totals"]["capital_contributions"] == "200000.00"
    assert len(report["businesses"]) == 2
    assert report["separation"]["household_income_and_expenses_included"] is False
    assert report["separation"]["business_cash_included_in_household_safe_to_spend"] is False



def test_business_reporting_is_household_isolated(client: TestClient) -> None:
    register(client, "phase78-owner-a@example.com")
    business = client.post(
        "/api/v1/businesses", json={"name": "Private company"}
    ).json()

    client.post("/api/v1/auth/logout")
    register(client, "phase78-owner-b@example.com")
    assert client.get(f"/api/v1/businesses/{business['id']}").status_code == 404
    report = client.get("/api/v1/businesses/reports/consolidated")
    assert report.status_code == 200, report.text
    assert report.json()["businesses"] == []



def test_business_reporting_is_restricted_to_owner_and_partner(client: TestClient) -> None:
    register(client, "phase78-governance-owner@example.com")
    household = client.get("/api/v1/households/current").json()
    client.post("/api/v1/businesses", json={"name": "Governance company"})
    client.post("/api/v1/auth/logout")
    register(client, "phase78-governance-viewer@example.com")
    client.post("/api/v1/auth/logout")

    login(client, "phase78-governance-owner@example.com")
    member = client.post(
        "/api/v1/members",
        json={
            "display_name": "Business viewer",
            "role": "viewer",
            "relationship": "other",
            "member_type": "adult",
            "email": "phase78-governance-viewer@example.com",
        },
    )
    assert member.status_code == 201, member.text
    client.post("/api/v1/auth/logout")
    login(client, "phase78-governance-viewer@example.com")
    headers = {"X-Household-Id": household["id"]}
    assert client.get("/api/v1/businesses", headers=headers).status_code == 403
    assert (
        client.get("/api/v1/businesses/reports/consolidated", headers=headers).status_code
        == 403
    )
    assert client.get("/api/v1/billing", headers=headers).status_code == 403
    assert client.post("/api/v1/billing/checkout", headers=headers).status_code == 403



def test_business_cannot_absorb_a_household_account(client: TestClient) -> None:
    register(client, "phase78-account-separation@example.com")
    account = client.post(
        "/api/v1/accounts",
        json={
            "name": "Household current",
            "type": "bank",
            "current_balance": "100000.00",
        },
    ).json()
    response = client.post(
        "/api/v1/businesses",
        json={"name": "Separate entity", "account_id": account["id"]},
    )
    assert response.status_code == 422, response.text


def test_income_source_summary_keeps_business_revenue_out_of_household_income(
    client: TestClient,
) -> None:
    register(client, "phase78-income-summary@example.com")
    account = client.post(
        "/api/v1/accounts",
        json={"name": "Household current", "type": "bank", "current_balance": "100000.00"},
    ).json()
    source = client.post(
        "/api/v1/income/sources",
        headers={"Idempotency-Key": "phase78-source-0001"},
        json={
            "name": "Consulting",
            "type": "contract",
            "expected_amount": "300000.00",
            "frequency": "monthly",
        },
    )
    assert source.status_code == 201, source.text
    income = client.post(
        "/api/v1/income",
        headers={"Idempotency-Key": "phase78-income-0001"},
        json={
            "account_id": account["id"],
            "amount": "250000.00",
            "date": date.today().isoformat(),
            "income_source_id": source.json()["id"],
            "description": "Consulting retainer",
        },
    )
    assert income.status_code == 201, income.text
    business = client.post(
        "/api/v1/businesses", json={"name": "Separate business"}
    ).json()
    business_revenue = client.post(
        f"/api/v1/businesses/{business['id']}/transactions",
        json={
            "type": "revenue",
            "amount": "900000.00",
            "date": date.today().isoformat(),
            "description": "Business sales",
        },
    )
    assert business_revenue.status_code == 200, business_revenue.text

    summary = client.get("/api/v1/income/sources/summary")
    assert summary.status_code == 200, summary.text
    body = summary.json()
    assert body["expected_monthly_total"] == "300000.00"
    assert body["actual_received_total"] == "250000.00"
    assert body["sources"][0]["actual_received"] == "250000.00"



def test_income_source_summary_prorates_expected_amount_for_selected_period(
    client: TestClient,
) -> None:
    register(client, "phase78-income-period@example.com")
    today = date.today()
    start = today - timedelta(days=29)
    monthly = client.post(
        "/api/v1/income/sources",
        headers={"Idempotency-Key": "phase78-monthly-0001"},
        json={
            "name": "Monthly retainer",
            "type": "contract",
            "expected_amount": "300000.00",
            "frequency": "monthly",
        },
    )
    assert monthly.status_code == 201, monthly.text
    one_off = client.post(
        "/api/v1/income/sources",
        headers={"Idempotency-Key": "phase78-oneoff-0001"},
        json={
            "name": "Annual bonus",
            "type": "bonus",
            "expected_amount": "50000.00",
            "frequency": "one_off",
            "next_expected_date": today.isoformat(),
        },
    )
    assert one_off.status_code == 201, one_off.text

    response = client.get(
        "/api/v1/income/sources/summary",
        params={"period_start": start.isoformat(), "period_end": today.isoformat()},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["expected_monthly_total"] == "300000.00"
    assert body["expected_period_total"] == "345693.96"
    by_name = {source["name"]: source for source in body["sources"]}
    assert by_name["Annual bonus"]["expected_period"] == "50000.00"
    assert by_name["Monthly retainer"]["expected_period"] == "295693.96"


def test_business_transfer_cannot_use_another_members_private_account(
    client: TestClient,
) -> None:
    register(client, "phase78-private-account-owner@example.com")
    member = client.post(
        "/api/v1/members",
        json={
            "display_name": "Private account holder",
            "role": "member",
            "relationship": "other",
            "member_type": "adult",
        },
    )
    assert member.status_code == 201, member.text
    private_account = client.post(
        "/api/v1/accounts",
        json={
            "name": "Private savings",
            "type": "bank",
            "access_scope": "personal",
            "owner_member_id": member.json()["id"],
            "current_balance": "500000.00",
        },
    )
    assert private_account.status_code == 201, private_account.text
    business = client.post(
        "/api/v1/businesses", json={"name": "Separated company"}
    ).json()
    response = client.post(
        f"/api/v1/businesses/{business['id']}/transactions",
        json={
            "type": "capital_contribution",
            "amount": "100000.00",
            "date": date.today().isoformat(),
            "account_id": private_account.json()["id"],
        },
    )
    assert response.status_code == 404



def test_business_linked_accounts_stay_out_of_household_safe_to_spend(
    client: TestClient,
) -> None:
    register(client, "phase78-business-account-scope@example.com")
    business = client.post(
        "/api/v1/businesses", json={"name": "Linked account business"}
    ).json()
    account = client.post(
        "/api/v1/accounts",
        json={
            "name": "Business operating bank",
            "type": "bank",
            "business_id": business["id"],
            "access_scope": "shared",
            "include_in_safe_to_spend": True,
            "current_balance": "750000.00",
        },
    )
    assert account.status_code == 201, account.text
    assert account.json()["include_in_safe_to_spend"] is False

    updated = client.patch(
        f"/api/v1/accounts/{account.json()['id']}",
        json={"include_in_safe_to_spend": True},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["include_in_safe_to_spend"] is False
    second_account = client.post(
        "/api/v1/accounts",
        json={
            "name": "Business reserve account",
            "type": "bank",
            "business_id": business["id"],
            "access_scope": "shared",
            "current_balance": "125000.00",
        },
    )
    assert second_account.status_code == 201, second_account.text
    assert second_account.json()["include_in_safe_to_spend"] is False

    cash_flow = client.get(
        f"/api/v1/businesses/{business['id']}/cash-flow"
    )
    assert cash_flow.status_code == 200, cash_flow.text
    assert cash_flow.json()["current_business_cash"] == "875000.00"

    private_link = client.post(
        "/api/v1/accounts",
        json={
            "name": "Private business account",
            "type": "bank",
            "business_id": business["id"],
            "access_scope": "personal",
            "current_balance": "100000.00",
        },
    )
    assert private_link.status_code == 422

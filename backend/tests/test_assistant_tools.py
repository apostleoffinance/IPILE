from datetime import date
from decimal import Decimal

import pytest

from app.api.deps import HouseholdContext
from app.models.member import HouseholdMember
from app.models.user import User
from app.services.assistant_tools import execute_assistant_tool, tool_catalog, tool_catalog_for_role
from app.services.privacy_gateway import PrivacyPolicyError
from app.services.seed import SEED_OWNER_EMAIL, seed_household
from tests.conftest import TestingSessionLocal, register


def _owner_context():
    db = TestingSessionLocal()
    household = seed_household(db)
    db.commit()
    owner = db.query(User).filter(User.email == SEED_OWNER_EMAIL).first()
    member = db.query(HouseholdMember).filter(
        HouseholdMember.household_id == household.id,
        HouseholdMember.user_id == owner.id,
    ).first()
    return db, HouseholdContext(user=owner, household=household, member=member, role="owner")


def test_tool_catalog_is_static_and_contains_no_write_tools():
    catalog = tool_catalog()
    names = {item["name"] for item in catalog}
    assert "preview_allocation" in names
    assert "get_safe_to_spend" in names
    assert "get_financial_intelligence" in names
    assert "get_financial_health" in names
    assert "get_cash_flow_forecast" in names
    assert "simulate_safe_to_spend" in names
    assert all(
        "create" not in name and "update" not in name and "delete" not in name
        for name in names
    )
    assert all(item["parameters"]["additionalProperties"] is False for item in catalog)


def test_hypothetical_allocation_preview_is_deterministic_and_non_persisting(client):
    from app.models.allocation import AllocationLine, AllocationRule, AllocationRun

    db, ctx = _owner_context()
    try:
        before = (
            db.query(AllocationRule).count(),
            db.query(AllocationRun).count(),
            db.query(AllocationLine).count(),
        )
        first = execute_assistant_tool(
            db,
            ctx,
            tool_name="preview_allocation",
            arguments={"income_mode": "hypothetical", "hypothetical_income": "2000000.00"},
            today=date(2026, 12, 11),
        )
        second = execute_assistant_tool(
            db,
            ctx,
            tool_name="preview_allocation",
            arguments={"income_mode": "hypothetical", "hypothetical_income": "2000000.00"},
            today=date(2026, 12, 11),
        )
        after = (
            db.query(AllocationRule).count(),
            db.query(AllocationRun).count(),
            db.query(AllocationLine).count(),
        )
        assert first == second
        assert first["recognized_income"] == "2000000.00"
        assert first["calculation"] == "IPILE_allocation_engine"
        assert first["persisted"] is False
        assert before == after
    finally:
        db.close()


def test_preview_rejects_invalid_or_ambiguous_income_arguments(client):
    db, ctx = _owner_context()
    try:
        with pytest.raises(ValueError, match="Provide a hypothetical"):
            execute_assistant_tool(
                db, ctx, tool_name="preview_allocation",
                arguments={"income_mode": "hypothetical"},
            )
        with pytest.raises(ValueError, match="Do not provide"):
            execute_assistant_tool(
                db, ctx, tool_name="preview_allocation",
                arguments={"income_mode": "recognized", "hypothetical_income": "1000"},
            )
        with pytest.raises(ValueError, match="between 0"):
            execute_assistant_tool(
                db, ctx, tool_name="preview_allocation",
                arguments={"income_mode": "hypothetical", "hypothetical_income": "-1"},
            )
    finally:
        db.close()


def test_unknown_tools_and_role_escalation_are_rejected(client):
    db, owner = _owner_context()
    try:
        with pytest.raises(PrivacyPolicyError):
            execute_assistant_tool(db, owner, tool_name="execute_sql", arguments={})
        viewer_user = User(
            email="assistant-viewer@example.com",
            password_hash="test-hash",
            display_name="Assistant Viewer",
            status="active",
        )
        db.add(viewer_user)
        db.flush()
        viewer_member = HouseholdMember(
            household_id=owner.household.id,
            user_id=viewer_user.id,
            display_name="Assistant Viewer",
            role="viewer",
            relationship="other",
            member_type="adult",
        )
        db.add(viewer_member)
        db.commit()
        viewer = HouseholdContext(
            user=viewer_user, household=owner.household,
            member=viewer_member, role="viewer",
        )
        with pytest.raises(PrivacyPolicyError):
            execute_assistant_tool(
                db, viewer, tool_name="preview_allocation",
                arguments={"income_mode": "hypothetical", "hypothetical_income": "1000"},
            )
    finally:
        db.close()



def test_tool_execution_rejects_mismatched_role_context_and_extra_arguments(client):
    db, owner = _owner_context()
    try:
        forged = HouseholdContext(
            user=owner.user,
            household=owner.household,
            member=owner.member,
            role="viewer",
        )
        with pytest.raises(PrivacyPolicyError, match="membership"):
            execute_assistant_tool(
                db, forged, tool_name="get_financial_summary", arguments={}
            )
        with pytest.raises(ValueError, match="Invalid assistant tool arguments"):
            execute_assistant_tool(
                db,
                owner,
                tool_name="get_financial_summary",
                arguments={"include_everything": True},
            )
    finally:
        db.close()


def test_assistant_api_exposes_read_only_tools_and_executes_preview(client):
    register(client, "assistant-tools@example.com")
    health_response = client.get("/api/v1/analytics/financial-health")
    assert health_response.status_code == 200, health_response.text
    health_payload = health_response.json()
    assert health_payload["assessment"]["score_status"] in {"complete", "provisional"}
    assert all("status" in component for component in health_payload["components"])

    catalog = client.get("/api/v1/assistant/tools")
    assert catalog.status_code == 200
    assert "preview_allocation" in {
        item["name"] for item in catalog.json()["tools"]
    }
    assert "get_financial_intelligence" in {
        item["name"] for item in catalog.json()["tools"]
    }
    intelligence = client.post(
        "/api/v1/assistant/tools/execute",
        json={"tool_name": "get_financial_intelligence", "arguments": {}},
    )
    assert intelligence.status_code == 200, intelligence.text
    assert intelligence.json()["read_only"] is True
    assert intelligence.json()["data"]["intelligence"]["financial_health"]["source"] == (
        "IPILE_deterministic_health_engine"
    )
    health = client.post(
        "/api/v1/assistant/tools/execute",
        json={"tool_name": "get_financial_health", "arguments": {}},
    )
    assert health.status_code == 200, health.text
    assert health.json()["data"]["financial_health"]["assessment"]["coverage_definition"]

    simulation = client.post(
        "/api/v1/assistant/tools/execute",
        json={
            "tool_name": "simulate_safe_to_spend",
            "arguments": {"scenario_type": "expense", "amount": "500000"},
        },
    )
    assert simulation.status_code == 200, simulation.text
    assert simulation.json()["read_only"] is True
    assert simulation.json()["data"]["persisted"] is False

    safe_to_spend = client.post(
        "/api/v1/assistant/tools/execute",
        json={"tool_name": "get_safe_to_spend", "arguments": {}},
    )
    assert safe_to_spend.status_code == 200, safe_to_spend.text
    breakdown = safe_to_spend.json()["data"]["safe_to_spend_breakdown"]
    assert breakdown["source"] == "IPILE_safe_to_spend_engine"
    assert breakdown["read_only"] is True
    assert set(breakdown["components"]) == {
        "liquid_cash", "expected_income", "expected_contributions",
        "committed_obligations_due_or_overdue", "upcoming_bills",
        "sinking_fund_requirements", "protected_savings",
        "protected_cash_held_and_deducted", "remaining_mandatory_allocations",
        "future_unfunded_obligations_in_period", "unfunded_obligations_in_90_day_horizon",
        "sinking_fund_requirements_in_90_day_horizon", "upcoming_bills_in_90_day_horizon",
        "pending_outbound_transactions",
    }

    preview = client.post(
        "/api/v1/assistant/tools/execute",
        json={
            "tool_name": "preview_allocation",
            "arguments": {"income_mode": "hypothetical", "hypothetical_income": "500000"},
        },
    )
    assert preview.status_code == 200, preview.text
    assert preview.json()["read_only"] is True
    assert preview.json()["data"]["persisted"] is False

    db = TestingSessionLocal()
    try:
        viewer = db.query(User).filter(User.email == "assistant-tools@example.com").first()
        member = db.query(HouseholdMember).filter(
            HouseholdMember.user_id == viewer.id
        ).first()
        member.role = "viewer"
        db.commit()
    finally:
        db.close()

    viewer_catalog = client.get("/api/v1/assistant/tools")
    assert "preview_allocation" not in {
        item["name"] for item in viewer_catalog.json()["tools"]
    }
    denied = client.post(
        "/api/v1/assistant/tools/execute",
        json={
            "tool_name": "preview_allocation",
            "arguments": {"income_mode": "hypothetical", "hypothetical_income": "500000"},
        },
    )
    assert denied.status_code == 403



def test_financial_intelligence_tool_returns_grounded_health_and_cash_flow_without_writes(client):
    from app.models.analytics import FinancialScore

    db, ctx = _owner_context()
    try:
        scores_before = db.query(FinancialScore).filter(
            FinancialScore.household_id == ctx.household.id
        ).count()
        result = execute_assistant_tool(
            db,
            ctx,
            tool_name="get_financial_intelligence",
            arguments={},
            today=date(2026, 12, 11),
        )
        scores_after = db.query(FinancialScore).filter(
            FinancialScore.household_id == ctx.household.id
        ).count()

        assert result["intelligence"]["financial_health"]["source"] == (
            "IPILE_deterministic_health_engine"
        )
        health = result["intelligence"]["financial_health"]
        assert health["label"] in {"Healthy", "Watch", "Strained", "Critical", "Insufficient data"}
        assert health["assessment"]["score_status"] in {"complete", "provisional"}
        assert Decimal(health["assessment"]["assessment_coverage_pct"]) <= Decimal("100")
        assert all(
            row["status"] in {"assessed", "not_applicable", "insufficient_data"}
            for row in health["components"]
        )
        assert result["intelligence"]["cash_flow"]["source"] == (
            "IPILE_period_activity_engine"
        )
        assert result["intelligence"]["cash_flow"]["period_start"]
        assert result["intelligence"]["cash_flow"]["period_end"] == "2026-12-11"
        assert result["intelligence"]["calculation_policy"]["read_only"] is True
        assert result["intelligence"]["calculation_policy"]["persisted"] is False
        assert scores_before == scores_after
    finally:
        db.close()


def test_financial_intelligence_tool_is_not_available_to_viewer(client):
    db, owner = _owner_context()
    try:
        viewer_user = User(
            email="assistant-intelligence-viewer@example.com",
            password_hash="test-hash",
            display_name="Assistant Intelligence Viewer",
            status="active",
        )
        db.add(viewer_user)
        db.flush()
        viewer_member = HouseholdMember(
            household_id=owner.household.id,
            user_id=viewer_user.id,
            display_name="Assistant Intelligence Viewer",
            role="viewer",
            relationship="other",
            member_type="adult",
        )
        db.add(viewer_member)
        db.commit()
        viewer = HouseholdContext(
            user=viewer_user, household=owner.household,
            member=viewer_member, role="viewer",
        )
        assert "get_financial_intelligence" not in {
            item["name"] for item in tool_catalog_for_role("viewer")
        }
        with pytest.raises(PrivacyPolicyError):
            execute_assistant_tool(
                db, viewer, tool_name="get_financial_intelligence", arguments={}
            )
    finally:
        db.close()



def test_dedicated_financial_health_tool_returns_component_provenance(client):
    db, ctx = _owner_context()
    try:
        result = execute_assistant_tool(
            db, ctx, tool_name="get_financial_health", arguments={},
            today=date(2026, 12, 25),
        )
        health = result["financial_health"]
        assert result["read_only"] is True
        assert result["persisted"] is False
        assert health["period_start"] and health["period_end"]
        assert health["assessment"]["coverage_definition"]
        assert health["assessment"]["scoring_method"] == (
            "weighted_average_of_assessed_applicable_components"
        )
        assert all(
            {"key", "weight", "points", "status", "reason", "inputs"} <= set(row)
            for row in health["components"]
        )
    finally:
        db.close()


def test_safe_to_spend_simulation_is_deterministic_and_never_persists(client):
    from app.models.transaction import Transaction

    db, ctx = _owner_context()
    try:
        before_count = db.query(Transaction).count()
        result = execute_assistant_tool(
            db, ctx, tool_name="simulate_safe_to_spend",
            arguments={"scenario_type": "expense", "amount": "500000"},
            today=date(2026, 12, 25),
        )
        after_count = db.query(Transaction).count()
        assert result["read_only"] is True
        assert result["persisted"] is False
        assert result["source"] == "IPILE_time_aware_scenario_engine"
        assert result["timing"] == "immediate"
        assert result["scenario_total"] == "500000.00"
        assert Decimal(result["safe_to_spend_after_first_scenario_event"]) == (
            Decimal(result["current_safe_to_spend"]) - Decimal("500000.00")
        )
        assert before_count == after_count
    finally:
        db.close()


def test_safe_to_spend_simulation_rejects_negative_and_extra_arguments(client):
    db, ctx = _owner_context()
    try:
        with pytest.raises(ValueError, match="between 0"):
            execute_assistant_tool(
                db, ctx, tool_name="simulate_safe_to_spend",
                arguments={"scenario_type": "expense", "amount": "-1"},
            )
        with pytest.raises(ValueError, match="Invalid assistant tool arguments"):
            execute_assistant_tool(
                db, ctx, tool_name="simulate_safe_to_spend",
                arguments={"scenario_type": "expense", "amount": "100", "persist": True},
            )
    finally:
        db.close()


def test_future_income_waits_until_date_and_reserves_due_obligations_first(client):
    from datetime import timedelta
    from app.models.obligation import Obligation, ObligationOccurrence
    from app.models.transaction import Transaction

    db, ctx = _owner_context()
    try:
        today = date(2026, 12, 25)
        due_date = today + timedelta(days=2)
        income_date = today + timedelta(days=5)
        obligation = Obligation(
            household_id=ctx.household.id,
            name="Test school fees",
            amount=Decimal("100000.00"),
            currency=ctx.household.base_currency,
            frequency="one_time",
            next_due_date=due_date,
            status="active",
        )
        db.add(obligation)
        db.flush()
        occurrence = ObligationOccurrence(
            household_id=ctx.household.id,
            obligation_id=obligation.id,
            due_date=due_date,
            amount=Decimal("100000.00"),
            funded_amount=Decimal("20000.00"),
            status="upcoming",
        )
        db.add(occurrence)
        db.flush()
        before_transactions = db.query(Transaction).count()
        result = execute_assistant_tool(
            db, ctx, tool_name="simulate_safe_to_spend",
            arguments={
                "scenario_type": "income",
                "amount": "1000000",
                "effective_date": income_date.isoformat(),
            },
            today=today,
        )
        assert result["timing"] == "future_dated"
        assert result["effective_date"] == income_date.isoformat()
        assert Decimal(result["known_commitments_before_first_scenario"]) >= Decimal("80000.00")
        assert Decimal(result["safe_to_spend_before_first_scenario_event"]) == (
            Decimal(result["current_safe_to_spend"])
            - Decimal(result["known_commitments_before_first_scenario"])
        )
        assert Decimal(result["safe_to_spend_after_first_scenario_event"]) == (
            Decimal(result["safe_to_spend_before_first_scenario_event"])
            + Decimal("1000000.00")
        )
        assert any(row["description"] == "Test school fees" for row in result["timeline"])
        assert db.query(Transaction).count() == before_transactions
    finally:
        db.rollback()
        db.close()


def test_recurring_scenario_generates_each_occurrence_without_persisting(client):
    from datetime import timedelta
    from app.models.transaction import Transaction

    db, ctx = _owner_context()
    try:
        today = date(2026, 12, 25)
        before = db.query(Transaction).count()
        result = execute_assistant_tool(
            db, ctx, tool_name="simulate_safe_to_spend",
            arguments={
                "scenario_type": "expense",
                "amount": "50000",
                "effective_date": (today + timedelta(days=1)).isoformat(),
                "recurrence": "weekly",
                "recurrence_count": 4,
            },
            today=today,
        )
        scenario_rows = [row for row in result["timeline"] if row["scenario_event"]]
        assert len(scenario_rows) == 4
        assert result["scenario_total"] == "200000.00"
        assert result["recurrence"] == "weekly"
        assert result["persisted"] is False
        assert db.query(Transaction).count() == before
    finally:
        db.close()



def test_cash_flow_forecast_tool_is_deterministic_read_only_and_role_gated(client):
    db, ctx = _owner_context()
    try:
        from app.models.transaction import Transaction
        from app.models.recurring import RecurringTransaction

        before = (db.query(Transaction).count(), db.query(RecurringTransaction).count())
        first = execute_assistant_tool(
            db, ctx, tool_name="get_cash_flow_forecast",
            arguments={"horizon_days": 30}, today=date(2026, 12, 28),
        )
        second = execute_assistant_tool(
            db, ctx, tool_name="get_cash_flow_forecast",
            arguments={"horizon_days": 30}, today=date(2026, 12, 28),
        )
        after = (db.query(Transaction).count(), db.query(RecurringTransaction).count())
        assert first == second
        assert first["source"] == "IPILE_cash_flow_forecast_engine"
        assert first["horizon_days"] == 30
        assert first["read_only"] is True
        assert first["persisted"] is False
        assert before == after
        assert "coverage" in first
        assert "monthly" in first
    finally:
        db.close()
    assert "get_cash_flow_forecast" not in {
        item["name"] for item in tool_catalog_for_role("viewer")
    }


def test_cash_flow_forecast_tool_rejects_invalid_horizon(client):
    db, ctx = _owner_context()
    try:
        with pytest.raises(ValueError, match="Invalid assistant tool arguments"):
            execute_assistant_tool(
                db, ctx, tool_name="get_cash_flow_forecast",
                arguments={"horizon_days": 45}, today=date(2026, 12, 28),
            )
    finally:
        db.close()



def test_forecast_intelligence_tool_is_role_gated_bounded_deterministic_and_read_only():
    import json
    from app.models.transaction import Transaction
    from app.models.recurring import RecurringTransaction

    db, ctx = _owner_context()
    try:
        before = (db.query(Transaction).count(), db.query(RecurringTransaction).count())
        arguments = {
            "horizon_days": 30,
            "include_trends": True,
            "include_recommendations": True,
        }
        first = execute_assistant_tool(
            db, ctx, tool_name="get_forecast_intelligence",
            arguments=arguments, today=date(2026, 12, 28),
        )
        second = execute_assistant_tool(
            db, ctx, tool_name="get_forecast_intelligence",
            arguments=arguments, today=date(2026, 12, 28),
        )
        after = (db.query(Transaction).count(), db.query(RecurringTransaction).count())
        assert first == second
        assert first["schema_version"] == "forecast_intelligence.v1"
        assert first["read_only"] is True
        assert first["persisted"] is False
        assert len(json.dumps(first, separators=(",", ":"), ensure_ascii=False).encode("utf-8")) <= 12000
        evidence_refs = {item["evidence_ref"] for item in first["evidence"]}
        risk_refs = {item["risk_ref"] for item in first["risks"]}
        for item in first["recommendations"]:
            assert item["triggered_by_risk_ref"] in risk_refs
            assert set(item["evidence_refs"]).issubset(evidence_refs)
            assert item["execution_status"] == "not_executed"
        assert before == after
    finally:
        db.close()
    assert "get_forecast_intelligence" not in {
        item["name"] for item in tool_catalog_for_role("viewer")
    }
    assert "get_forecast_intelligence" not in {
        item["name"] for item in tool_catalog_for_role("member")
    }


def test_forecast_intelligence_tool_rejects_unknown_arguments(client):
    db, ctx = _owner_context()
    try:
        with pytest.raises(ValueError, match="Invalid assistant tool arguments"):
            execute_assistant_tool(
                db, ctx, tool_name="get_forecast_intelligence",
                arguments={"horizon_days": 30, "minimum_risk_amount": "1"},
                today=date(2026, 12, 28),
            )
    finally:
        db.close()



def test_forecast_intelligence_payload_budget_prunes_orphaned_recommendations_and_evidence():
    import json
    from app.services.assistant_tools import _bounded_forecast_intelligence

    risks = []
    evidence = []
    recommendations = []
    for index in range(120):
        risk_ref = f"risk_{index}"
        evidence_ref = f"ev_{index}"
        risks.append({
            "risk_ref": risk_ref,
            "rule_code": "DATED_OUTFLOW_PRESSURE_V1",
            "severity": "info",
            "evidence_refs": [evidence_ref],
            "title": "Multiple scheduled outflows fall on the same date",
            "explanation_text": "A long but deterministic explanation " * 8,
        })
        evidence.append({
            "evidence_ref": evidence_ref,
            "evidence_type": "forecast_event",
            "measure": "scheduled_outflow",
            "value": "100.00",
            "currency": "NGN",
        })
        recommendations.append({
            "recommendation_ref": f"rec_{index}",
            "triggered_by_risk_ref": risk_ref,
            "evidence_refs": [evidence_ref],
            "recommendation_text": "Consider reviewing the schedule.",
        })
    payload = {
        "schema_version": "forecast_intelligence.v1",
        "summary": {"summary_text": "Forecast evaluated.", "event_count": 120},
        "risks": risks,
        "evidence": evidence,
        "recommendations": recommendations,
        "coverage": {"status": "partial", "limitations": ["possible_duplicate_modelling"]},
        "read_only": True,
        "persisted": False,
    }
    bounded = _bounded_forecast_intelligence(payload)
    encoded = json.dumps(bounded, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    assert len(encoded) <= 12000
    risk_refs = {item["risk_ref"] for item in bounded["risks"]}
    evidence_refs = {item["evidence_ref"] for item in bounded["evidence"]}
    assert all(item["triggered_by_risk_ref"] in risk_refs for item in bounded["recommendations"])
    assert all(set(item["evidence_refs"]).issubset(evidence_refs) for item in bounded["risks"])
    assert bounded["truncation"]["truncated"] is True

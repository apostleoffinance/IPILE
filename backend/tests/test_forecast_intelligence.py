from copy import deepcopy
from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.services.forecast_intelligence import (
    ForecastIntelligenceInputError,
    analyze_forecast_intelligence,
    validate_forecast_input,
)
from app.services.privacy_gateway import sanitize_provider_context


TODAY = date(2026, 12, 29)


def _event(day, kind, amount, *, source=None, safe_after="1000.00", cash_after="5000.00", label=None):
    source = source or {
        "obligation": "obligation_occurrence",
        "scheduled_expense": "recurring_transaction",
        "scheduled_giving": "recurring_transaction",
        "scheduled_income": "recurring_transaction",
        "expected_contribution": "contribution_agreement",
    }[kind]
    amount = Decimal(amount)
    inflow = kind in {"scheduled_income", "expected_contribution"}
    delta = amount if inflow else -amount
    return {
        "date": day.isoformat(),
        "kind": kind,
        "description": label or kind.replace("_", " ").title(),
        "source": source,
        "amount": f"{amount:.2f}",
        "cash_delta": f"{delta:.2f}",
        "projected_cash_after_event": cash_after,
        "projected_safe_to_spend_after_event": safe_after,
        "projected_spendable_after_buffer": f"{Decimal(safe_after) - Decimal(500):.2f}",
        "funding_shortfall": Decimal(safe_after) < 0,
        "minimum_buffer_breached": Decimal(safe_after) < 500,
    }


def _forecast(events=None, **overrides):
    events = events or []
    base = {
        "source": "IPILE_cash_flow_forecast_engine",
        "currency": "NGN",
        "cash_basis": "Shared active accounts.",
        "as_of": TODAY.isoformat(),
        "horizon_days": 30,
        "horizon_end": (TODAY + timedelta(days=30)).isoformat(),
        "opening_cash": "5000.00",
        "opening_safe_to_spend": "1000.00",
        "projected_closing_cash": "5000.00",
        "projected_closing_safe_to_spend": "1000.00",
        "projected_closing_after_minimum_buffer": "500.00",
        "lowest_projected_cash": "5000.00",
        "lowest_projected_safe_to_spend": "1000.00",
        "lowest_projected_after_minimum_buffer": "500.00",
        "funding_shortfall": False,
        "minimum_buffer_breached": False,
        "event_count": len(events),
        "event_totals": {},
        "monthly": [],
        "timeline": events,
        "timeline_truncated": False,
        "safe_to_spend_context": {"minimum_buffer": "500.00"},
        "contributions": {"other_currency_outstanding": {}},
        "coverage": {
            "recurring_transactions": True,
            "obligation_occurrences_and_schedules": True,
            "dated_contribution_agreements": True,
            "recorded_one_off_future_income": False,
            "undated_expected_income_remaining_current_period_in_timeline": False,
            "minimum_buffer_applied_to_raw_safe_to_spend": False,
            "minimum_buffer_adjusted_series": True,
            "coverage_note": "Only dated records are included.",
        },
        "warnings": [
            "A recurring bill and a separately configured obligation may describe the same real-world payment.",
            "A contribution agreement and a recurring income template may represent the same inflow.",
        ],
        "read_only": True,
        "persisted": False,
    }
    base.update(overrides)
    return base


def test_accepts_60_day_forecast_horizon():
    horizon_end = TODAY + timedelta(days=60)
    source = _forecast(horizon_days=60, horizon_end=horizon_end.isoformat())
    result = analyze_forecast_intelligence(source)
    assert result["horizon_days"] == 60
    assert result["horizon_end"] == horizon_end.isoformat()


def test_analysis_is_deterministic_and_read_only():
    source = _forecast()
    first = analyze_forecast_intelligence(source)
    second = analyze_forecast_intelligence(deepcopy(source))
    assert first == second
    assert first["schema_version"] == "forecast_intelligence.v1"
    assert first["read_only"] is True
    assert first["persisted"] is False
    assert first["trends"] == []
    assert first["recommendations"] == []


def test_detects_funding_shortfall_and_minimum_buffer_as_distinct_risks():
    source = _forecast(
        funding_shortfall=True,
        minimum_buffer_breached=True,
        lowest_projected_safe_to_spend="-250.00",
        lowest_projected_after_minimum_buffer="-750.00",
    )
    result = analyze_forecast_intelligence(source)
    codes = {risk["rule_code"] for risk in result["risks"]}
    assert "FUNDING_SHORTFALL_V1" in codes
    assert "MINIMUM_BUFFER_BREACH_V1" in codes
    funding = next(r for r in result["risks"] if r["rule_code"] == "FUNDING_SHORTFALL_V1")
    buffer = next(r for r in result["risks"] if r["rule_code"] == "MINIMUM_BUFFER_BREACH_V1")
    assert funding["affected_amount"] == "250.00"
    assert buffer["affected_amount"] == "750.00"


def test_detects_descriptive_same_day_outflow_and_obligation_concentration():
    day = TODAY + timedelta(days=2)
    events = [
        _event(day, "scheduled_expense", "50.00", safe_after="950.00", cash_after="4950.00", label="Internet"),
        _event(day, "obligation", "100.00", safe_after="850.00", cash_after="4850.00", label="Rent"),
        _event(day, "obligation", "200.00", safe_after="650.00", cash_after="4650.00", label="School"),
    ]
    result = analyze_forecast_intelligence(_forecast(events))
    codes = {risk["rule_code"] for risk in result["risks"]}
    assert "DATED_OUTFLOW_PRESSURE_V1" in codes
    assert "OBLIGATION_CONCENTRATION_V1" in codes
    cluster = next(r for r in result["risks"] if r["rule_code"] == "OBLIGATION_CONCENTRATION_V1")
    assert cluster["affected_amount"] == "300.00"
    assert cluster["severity"] == "info"


def test_detects_income_timing_dependency_only_when_shortfall_precedes_inflow():
    day = TODAY + timedelta(days=1)
    events = [
        _event(day, "scheduled_expense", "1500.00", safe_after="-500.00", cash_after="3500.00"),
        _event(day + timedelta(days=2), "scheduled_income", "3000.00", safe_after="2500.00", cash_after="6500.00"),
    ]
    result = analyze_forecast_intelligence(_forecast(events))
    risk = next(r for r in result["risks"] if r["rule_code"] == "INCOME_TIMING_DEPENDENCY_V1")
    assert risk["start_date"] == day.isoformat()
    assert risk["end_date"] == (day + timedelta(days=2)).isoformat()
    assert risk["confidence"] == "medium"


def test_coverage_reports_exclusions_and_duplicate_modelling_without_double_counting():
    source = _forecast(contributions={
        "other_currency_outstanding": {"USD": "100.00", "EUR": "0.00"}
    })
    result = analyze_forecast_intelligence(source)
    assert result["coverage"]["status"] == "partial"
    assert "foreign_currency_contributions_excluded" in result["coverage"]["limitations"]
    assert "possible_duplicate_modelling" in result["coverage"]["limitations"]
    assert result["coverage"]["excluded_foreign_currency_contributions"] == {"USD": "100.00"}
    assert all(risk["rule_code"] != "CASH_FLOW_DETERIORATION_V1" for risk in result["risks"])


@pytest.mark.parametrize(
    "mutate",
    [
        lambda f: f.update(source="other_engine"),
        lambda f: f.update(currency=""),
        lambda f: f.update(horizon_days=14),
        lambda f: f.update(horizon_end="2027-02-01"),
        lambda f: f.update(opening_cash="NaN"),
        lambda f: f.update(read_only=False),
        lambda f: f.update(persisted=True),
        lambda f: f.update(timeline_truncated=True),
        lambda f: f.update(event_count=1),
    ],
)
def test_rejects_invalid_forecast_contract(mutate):
    source = _forecast()
    mutate(source)
    with pytest.raises(ForecastIntelligenceInputError):
        validate_forecast_input(source)


def test_rejects_unknown_event_kind_and_invalid_source_pair():
    day = TODAY + timedelta(days=1)
    unknown = _forecast([_event(day, "scheduled_expense", "10.00")])
    unknown["timeline"][0]["kind"] = "crypto_transfer"
    with pytest.raises(ForecastIntelligenceInputError):
        validate_forecast_input(unknown)

    invalid_source = _forecast([_event(day, "obligation", "10.00")])
    invalid_source["timeline"][0]["source"] = "recurring_transaction"
    with pytest.raises(ForecastIntelligenceInputError):
        validate_forecast_input(invalid_source)


def test_rejects_cash_delta_inconsistent_with_event_kind():
    day = TODAY + timedelta(days=1)
    source = _forecast([_event(day, "scheduled_expense", "10.00")])
    source["timeline"][0]["cash_delta"] = "10.00"
    with pytest.raises(ForecastIntelligenceInputError):
        validate_forecast_input(source)


def test_rejects_out_of_order_same_day_inflows_before_outflows():
    day = TODAY + timedelta(days=1)
    events = [
        _event(day, "scheduled_income", "100.00"),
        _event(day, "scheduled_expense", "10.00"),
    ]
    with pytest.raises(ForecastIntelligenceInputError):
        validate_forecast_input(_forecast(events))


def test_evidence_references_are_non_identifying_and_risk_references_resolve():
    day = TODAY + timedelta(days=1)
    source = _forecast([
        _event(day, "obligation", "10.00", label="Sensitive name 1234567890"),
        _event(day, "obligation", "20.00", label="Another record"),
    ])
    result = analyze_forecast_intelligence(source)
    refs = {item["evidence_ref"] for item in result["evidence"]}
    for risk in result["risks"]:
        assert set(risk["evidence_refs"]).issubset(refs)
    serialized = str(result)
    assert "1234567890" not in serialized
    assert "Sensitive name" not in serialized
    assert "account_id" not in serialized



def test_provider_sanitizer_preserves_allowlisted_intelligence_contract_fields():
    day = TODAY + timedelta(days=1)
    source = _forecast([
        _event(day, "obligation", "10.00", label="Private label"),
        _event(day, "obligation", "20.00", label="Second private label"),
    ])
    result = sanitize_provider_context(analyze_forecast_intelligence(source))
    assert result["schema_version"] == "forecast_intelligence.v1"
    assert result["risks"][0]["risk_ref"].startswith("risk_")
    assert "risk_id" not in result["risks"][0]
    assert result["risks"][0]["explanation_text"]
    assert result["evidence"][0]["evidence_ref"]
    assert all("Private label" not in str(item) for item in result["evidence"])



def test_recommendations_are_deterministic_linked_and_never_executable():
    day = TODAY + timedelta(days=1)
    source = _forecast(
        funding_shortfall=True,
        lowest_projected_safe_to_spend="-250.00",
        lowest_projected_after_minimum_buffer="-750.00",
        minimum_buffer_breached=True,
    )
    first = analyze_forecast_intelligence(source)
    second = analyze_forecast_intelligence(deepcopy(source))
    assert first["recommendations"] == second["recommendations"]
    evidence_refs = {item["evidence_ref"] for item in first["evidence"]}
    risk_refs = {item["risk_ref"] for item in first["risks"]}
    assert first["recommendations"]
    for item in first["recommendations"]:
        assert item["triggered_by_risk_ref"] in risk_refs
        assert item["evidence_refs"]
        assert set(item["evidence_refs"]).issubset(evidence_refs)
        assert item["requires_user_decision"] is True
        assert item["execution_status"] == "not_executed"
        assert item["read_only"] is True
        assert not any(word in item["recommendation_text"].lower() for word in ("transfer", "pay now", "borrow", "liquidate", "invest"))


def test_recommendations_suppressed_when_no_risk_has_evidence():
    result = analyze_forecast_intelligence(_forecast())
    assert result["recommendations"] == []

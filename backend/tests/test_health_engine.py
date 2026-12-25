from decimal import Decimal

from app.services.health_engine import (
    WEIGHTS, budget_discipline_score, cash_flow_score, compute_health,
    debt_health_score, discipline_score, emergency_readiness_score,
    health_label, obligation_coverage_score,
)


def test_weights_sum_to_100():
    assert sum(WEIGHTS.values(), Decimal("0")) == Decimal("100")


def test_cash_flow_ten_percent_surplus_is_full_weight():
    row = cash_flow_score(Decimal("2000000"), Decimal("200000"))
    assert row.points == Decimal("20.00")
    assert row.inputs["surplus_ratio"] == Decimal("0.10")
    assert row.status == "assessed"


def test_cash_flow_without_income_is_insufficient_not_zero_score():
    row = cash_flow_score(Decimal("0"), Decimal("0"))
    assert row.status == "insufficient_data"
    assert row.points == Decimal("0.00")
    assert row.inputs["surplus_ratio"] is None


def test_no_obligations_is_not_applicable_not_free_points():
    row = obligation_coverage_score(Decimal("0"), Decimal("0"))
    assert row.status == "not_applicable"
    assert row.points == Decimal("0.00")


def test_obligation_coverage_partial():
    row = obligation_coverage_score(Decimal("225000"), Decimal("450000"))
    assert row.points == Decimal("10.00")


def test_emergency_readiness_requires_essential_expense_baseline():
    row = emergency_readiness_score(Decimal("1000000"), Decimal("0"))
    assert row.status == "insufficient_data"
    assert row.inputs["months"] is None
    full = emergency_readiness_score(Decimal("2010000"), Decimal("670000"))
    assert full.points == Decimal("15.00")
    assert full.inputs["months"] == Decimal("3.00")


def test_debt_zero_liabilities_is_assessed_when_assets_are_known():
    row = debt_health_score(Decimal("0"), Decimal("1000000"), False)
    assert row.status == "assessed"
    assert row.points == Decimal("15.00")


def test_debt_with_liabilities_but_no_assets_is_insufficient():
    row = debt_health_score(Decimal("100000"), Decimal("0"), False)
    assert row.status == "insufficient_data"
    assert row.inputs["debt_to_asset"] is None


def test_discipline_without_plan_is_not_applicable():
    row = discipline_score("investment_discipline", Decimal("0"), Decimal("0"))
    assert row.status == "not_applicable"
    assert row.points == Decimal("0.00")
    full = discipline_score("savings_discipline", Decimal("350000"), Decimal("350000"))
    assert full.points == Decimal("10.00")


def test_budget_without_categories_is_not_applicable():
    row = budget_discipline_score(0, 0, Decimal("0"), Decimal("0"))
    assert row.status == "not_applicable"
    assert row.points == Decimal("0.00")


def test_labels():
    assert health_label(Decimal("80")) == "Healthy"
    assert health_label(Decimal("79.99")) == "Watch"
    assert health_label(Decimal("60")) == "Watch"
    assert health_label(Decimal("59.99")) == "Strained"
    assert health_label(Decimal("40")) == "Strained"
    assert health_label(Decimal("39.99")) == "Critical"


def test_complete_assessment_preserves_original_weighted_score():
    result = compute_health(
        recognized_income=Decimal("2000000"), period_surplus=Decimal("200000"),
        funded_due_90=Decimal("300000"), due_90=Decimal("300000"),
        emergency_balance=Decimal("450000"), monthly_essentials=Decimal("670000"),
        total_liabilities=Decimal("0"), total_assets=Decimal("5000000"),
        missed_debt_payment=False, planned_savings=Decimal("350000"),
        actual_savings=Decimal("350000"), planned_investment=Decimal("200000"),
        actual_investment=Decimal("200000"), categories_ok=12, category_count=12,
        total_overspend=Decimal("0"), total_allocated=Decimal("820000"),
    )
    assert result.score == Decimal("88.36")
    assert result.label == "Healthy"
    assert result.score_status == "complete"
    assert result.assessment_coverage_pct == Decimal("100.00")
    assert result.points_total() == Decimal("88.36")


def test_not_applicable_is_excluded_and_insufficient_data_reduces_coverage():
    result = compute_health(
        recognized_income=Decimal("2000000"), period_surplus=Decimal("200000"),
        funded_due_90=Decimal("0"), due_90=Decimal("0"),
        emergency_balance=Decimal("0"), monthly_essentials=Decimal("0"),
        total_liabilities=Decimal("0"), total_assets=Decimal("1000000"),
        missed_debt_payment=False, planned_savings=Decimal("0"),
        actual_savings=Decimal("0"), planned_investment=Decimal("0"),
        actual_investment=Decimal("0"), categories_ok=0, category_count=0,
        total_overspend=Decimal("0"), total_allocated=Decimal("0"),
    )
    assert result.score == Decimal("100.00")
    assert result.score_status == "provisional"
    assert result.not_applicable_weight == Decimal("50.00")
    assert result.insufficient_weight == Decimal("15.00")
    assert result.applicable_weight == Decimal("35.00")
    assert result.assessment_coverage_pct == Decimal("70.00")
    assert result.components[1].status == "not_applicable"
    assert result.components[2].status == "insufficient_data"

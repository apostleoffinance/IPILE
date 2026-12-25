"""Financial health scoring with explicit applicability and data coverage.

Weights are normalized over assessed, applicable components only. Not-applicable
criteria are excluded; insufficient-data criteria are not awarded points and are
reported separately so a partial assessment can never masquerade as complete.
All arithmetic uses Decimal.
"""
from dataclasses import dataclass
from decimal import Decimal

from app.money import quantize_money

WEIGHTS = {
    "cash_flow": Decimal("20"),
    "obligation_coverage": Decimal("20"),
    "emergency_readiness": Decimal("15"),
    "debt_health": Decimal("15"),
    "savings_discipline": Decimal("10"),
    "investment_discipline": Decimal("10"),
    "budget_discipline": Decimal("10"),
}
LABELS = (
    (Decimal("80"), "Healthy"),
    (Decimal("60"), "Watch"),
    (Decimal("40"), "Strained"),
    (Decimal("0"), "Critical"),
)


def clamp01(value: Decimal) -> Decimal:
    return min(Decimal("1"), max(Decimal("0"), value))


def health_label(score: Decimal) -> str:
    score = quantize_money(score)
    for threshold, label in LABELS:
        if score >= threshold:
            return label
    return "Critical"


@dataclass(frozen=True)
class HealthComponent:
    key: str
    weight: Decimal
    points: Decimal
    inputs: dict[str, Decimal | int | bool | str | None]
    status: str = "assessed"
    reason: str | None = None


@dataclass(frozen=True)
class HealthResult:
    score: Decimal
    label: str
    components: list[HealthComponent]
    applicable_weight: Decimal
    not_applicable_weight: Decimal
    insufficient_weight: Decimal
    assessment_coverage_pct: Decimal
    score_status: str

    def points_total(self) -> Decimal:
        return quantize_money(sum(
            (row.points for row in self.components if row.status == "assessed"),
            Decimal("0.00"),
        ))


def _component(key: str, points: Decimal, inputs: dict, *, status="assessed", reason=None):
    return HealthComponent(key, WEIGHTS[key], quantize_money(points), inputs, status, reason)


def cash_flow_score(recognized_income: Decimal, period_surplus: Decimal) -> HealthComponent:
    income, surplus = quantize_money(recognized_income), quantize_money(period_surplus)
    if income <= 0:
        return _component("cash_flow", Decimal("0"), {
            "recognized_income": income, "period_surplus": surplus, "surplus_ratio": None,
        }, status="insufficient_data", reason="No positive recognized income is available for this period.")
    ratio = quantize_money(surplus / income)
    points = quantize_money(clamp01(ratio / Decimal("0.10")) * WEIGHTS["cash_flow"])
    return _component("cash_flow", points, {
        "recognized_income": income, "period_surplus": surplus, "surplus_ratio": ratio,
    })


def obligation_coverage_score(funded_due_90: Decimal, due_90: Decimal) -> HealthComponent:
    funded, due = quantize_money(funded_due_90), quantize_money(due_90)
    if due <= 0:
        return _component("obligation_coverage", Decimal("0"), {
            "funded_due_90": funded, "due_90": due, "coverage": None,
        }, status="not_applicable", reason="No obligations are scheduled in the 90-day assessment window.")
    coverage = clamp01(funded / due)
    return _component("obligation_coverage", coverage * WEIGHTS["obligation_coverage"], {
        "funded_due_90": funded, "due_90": due, "coverage": quantize_money(coverage),
    })


def emergency_readiness_score(emergency_balance: Decimal, monthly_essentials: Decimal) -> HealthComponent:
    emergency, essentials = quantize_money(emergency_balance), quantize_money(monthly_essentials)
    if essentials <= 0:
        return _component("emergency_readiness", Decimal("0"), {
            "emergency_balance": emergency, "monthly_essentials": essentials, "months": None,
        }, status="insufficient_data", reason="Monthly essential expenditure is not established.")
    months = emergency / essentials
    points = clamp01(months / Decimal("3")) * WEIGHTS["emergency_readiness"]
    return _component("emergency_readiness", points, {
        "emergency_balance": emergency, "monthly_essentials": essentials,
        "months": quantize_money(months),
    })


def debt_health_score(total_liabilities: Decimal, total_assets: Decimal, missed_debt_payment: bool) -> HealthComponent:
    debt, assets = quantize_money(total_liabilities), quantize_money(total_assets)
    if assets <= 0 and debt > 0:
        return _component("debt_health", Decimal("0"), {
            "total_liabilities": debt, "total_assets": assets, "debt_to_asset": None,
            "leverage": None, "missed_debt_payment": missed_debt_payment,
        }, status="insufficient_data", reason="Assets are not established, so leverage cannot be assessed.")
    dta = quantize_money(debt / max(assets, Decimal("1.00")))
    leverage = clamp01(Decimal("1") - dta / Decimal("0.40"))
    missed_factor = Decimal("0") if missed_debt_payment else Decimal("1")
    points = (Decimal("0.7") * leverage + Decimal("0.3") * missed_factor) * WEIGHTS["debt_health"]
    return _component("debt_health", points, {
        "total_liabilities": debt, "total_assets": assets, "debt_to_asset": dta,
        "leverage": quantize_money(leverage), "missed_debt_payment": missed_debt_payment,
    })


def discipline_score(key: str, planned: Decimal, actual: Decimal) -> HealthComponent:
    planned, actual = quantize_money(planned), quantize_money(actual)
    if planned <= 0:
        return _component(key, Decimal("0"), {
            "planned": planned, "actual": actual, "ratio": None,
        }, status="not_applicable", reason=f"No {key.replace('_discipline', '')} target or plan is configured.")
    ratio = quantize_money(actual / planned)
    return _component(key, clamp01(ratio) * WEIGHTS[key], {
        "planned": planned, "actual": actual, "ratio": ratio,
    })


def budget_discipline_score(categories_ok: int, category_count: int, total_overspend: Decimal, total_allocated: Decimal) -> HealthComponent:
    allocated, overspend = quantize_money(total_allocated), quantize_money(total_overspend)
    if category_count <= 0:
        return _component("budget_discipline", Decimal("0"), {
            "categories_ok": categories_ok, "category_count": category_count,
            "ok_ratio": None, "total_overspend": overspend, "total_allocated": allocated,
            "overspend_severity": None,
        }, status="not_applicable", reason="No active budget categories are configured for this period.")
    ok_ratio = quantize_money(Decimal(categories_ok) / Decimal(category_count))
    severity = min(Decimal("1"), quantize_money(overspend / allocated)) if allocated > 0 else (Decimal("1") if overspend > 0 else Decimal("0"))
    points = (Decimal("0.7") * ok_ratio + Decimal("0.3") * (Decimal("1") - severity)) * WEIGHTS["budget_discipline"]
    return _component("budget_discipline", points, {
        "categories_ok": categories_ok, "category_count": category_count,
        "ok_ratio": ok_ratio, "total_overspend": overspend, "total_allocated": allocated,
        "overspend_severity": severity,
    })


def compute_health(*, recognized_income: Decimal, period_surplus: Decimal, funded_due_90: Decimal,
    due_90: Decimal, emergency_balance: Decimal, monthly_essentials: Decimal,
    total_liabilities: Decimal, total_assets: Decimal, missed_debt_payment: bool,
    planned_savings: Decimal, actual_savings: Decimal, planned_investment: Decimal,
    actual_investment: Decimal, categories_ok: int, category_count: int,
    total_overspend: Decimal, total_allocated: Decimal) -> HealthResult:
    components = [
        cash_flow_score(recognized_income, period_surplus),
        obligation_coverage_score(funded_due_90, due_90),
        emergency_readiness_score(emergency_balance, monthly_essentials),
        debt_health_score(total_liabilities, total_assets, missed_debt_payment),
        discipline_score("savings_discipline", planned_savings, actual_savings),
        discipline_score("investment_discipline", planned_investment, actual_investment),
        budget_discipline_score(categories_ok, category_count, total_overspend, total_allocated),
    ]
    applicable = sum((c.weight for c in components if c.status == "assessed"), Decimal("0"))
    not_applicable = sum((c.weight for c in components if c.status == "not_applicable"), Decimal("0"))
    insufficient = sum((c.weight for c in components if c.status == "insufficient_data"), Decimal("0"))
    points = sum((c.points for c in components if c.status == "assessed"), Decimal("0"))
    score = quantize_money(points / applicable * Decimal("100")) if applicable > 0 else Decimal("0.00")
    relevant_weight = applicable + insufficient
    coverage = quantize_money(applicable / relevant_weight * Decimal("100")) if relevant_weight > 0 else Decimal("0.00")
    score_status = "complete" if insufficient == 0 and applicable > 0 else "provisional"
    label = health_label(score) if applicable > 0 else "Insufficient data"
    return HealthResult(
        score=score, label=label, components=components,
        applicable_weight=quantize_money(applicable),
        not_applicable_weight=quantize_money(not_applicable),
        insufficient_weight=quantize_money(insufficient),
        assessment_coverage_pct=coverage, score_status=score_status,
    )

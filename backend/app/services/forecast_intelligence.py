"""Pure, deterministic interpretation of complete cash-flow forecast facts.

This module performs no database access and no writes. Monetary values are parsed
with Decimal and every finding is traceable to a forecast field or event.
"""
from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

SOURCE_ENGINE = "IPILE_cash_flow_forecast_engine"
SCHEMA_VERSION = "forecast_intelligence.v1"
SUPPORTED_HORIZONS = {7, 30, 60, 90, 180, 365}
EVENT_KINDS = {
    "obligation",
    "scheduled_expense",
    "scheduled_giving",
    "scheduled_income",
    "expected_contribution",
}
EVENT_SOURCES = {
    "obligation": {"obligation_occurrence", "obligation_schedule"},
    "scheduled_expense": {"recurring_transaction"},
    "scheduled_giving": {"recurring_transaction"},
    "scheduled_income": {"recurring_transaction"},
    "expected_contribution": {"contribution_agreement"},
}
INFLOW_KINDS = {"scheduled_income", "expected_contribution"}
OUTFLOW_KINDS = {"obligation", "scheduled_expense", "scheduled_giving"}
MONEY_FIELDS = {
    "opening_cash",
    "opening_safe_to_spend",
    "projected_closing_cash",
    "projected_closing_safe_to_spend",
    "projected_closing_after_minimum_buffer",
    "lowest_projected_cash",
    "lowest_projected_safe_to_spend",
    "lowest_projected_after_minimum_buffer",
}


class ForecastIntelligenceInputError(ValueError):
    """Raised when deterministic forecast input is incomplete or inconsistent."""


def _money(value: Any, field: str, *, non_negative: bool = False) -> Decimal:
    if not isinstance(value, str):
        raise ForecastIntelligenceInputError(f"{field} must be a decimal string.")
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ForecastIntelligenceInputError(f"{field} must be a decimal amount.") from exc
    if not parsed.is_finite():
        raise ForecastIntelligenceInputError(f"{field} must be finite.")
    if non_negative and parsed < 0:
        raise ForecastIntelligenceInputError(f"{field} cannot be negative.")
    quantized = parsed.quantize(Decimal("0.01"))
    if parsed != quantized:
        raise ForecastIntelligenceInputError(f"{field} must have at most two decimal places.")
    return quantized


def _date(value: Any, field: str) -> date:
    if isinstance(value, date):
        return value
    if not isinstance(value, str):
        raise ForecastIntelligenceInputError(f"{field} must be an ISO date.")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise ForecastIntelligenceInputError(f"{field} must be an ISO date.") from exc
    if parsed.isoformat() != value:
        raise ForecastIntelligenceInputError(f"{field} must be an ISO date.")
    return parsed


def _evidence_ref(index: int, event: dict[str, Any]) -> str:
    # No database IDs or free-form labels enter the reference. The ordinal is
    # stable for an identical ordered forecast and scoped to that forecast.
    material = "|".join((
        str(index),
        str(event["date"]),
        str(event["kind"]),
        str(event["source"]),
        str(event["amount"]),
        str(event["cash_delta"]),
    ))
    digest = hashlib.sha256(material.encode("utf-8")).hexdigest()[:16]
    return f"evt_{digest}"


def validate_forecast_input(forecast: dict[str, Any]) -> dict[str, Any]:
    """Validate and normalize the actual private forecast-analysis contract."""
    if not isinstance(forecast, dict):
        raise ForecastIntelligenceInputError("Forecast input must be an object.")
    if forecast.get("source") != SOURCE_ENGINE:
        raise ForecastIntelligenceInputError("Unsupported forecast source engine.")
    currency = forecast.get("currency")
    if not isinstance(currency, str) or not re.fullmatch(r"[A-Za-z]{3,8}", currency):
        raise ForecastIntelligenceInputError("Forecast currency is missing or invalid.")
    currency = currency.upper()
    horizon = forecast.get("horizon_days")
    if isinstance(horizon, bool) or horizon not in SUPPORTED_HORIZONS:
        raise ForecastIntelligenceInputError("Unsupported forecast horizon.")
    as_of = _date(forecast.get("as_of"), "as_of")
    horizon_end = _date(forecast.get("horizon_end"), "horizon_end")
    if horizon_end != as_of + timedelta(days=horizon):
        raise ForecastIntelligenceInputError("Forecast horizon dates are inconsistent.")

    normalized: dict[str, Any] = {
        "source": SOURCE_ENGINE,
        "currency": currency,
        "as_of": as_of,
        "horizon_days": horizon,
        "horizon_end": horizon_end,
    }
    for field in MONEY_FIELDS:
        normalized[field] = _money(forecast.get(field), field)
    for field in ("funding_shortfall", "minimum_buffer_breached", "read_only", "persisted"):
        if not isinstance(forecast.get(field), bool):
            raise ForecastIntelligenceInputError(f"{field} must be boolean.")
        normalized[field] = forecast[field]
    if normalized["read_only"] is not True or normalized["persisted"] is not False:
        raise ForecastIntelligenceInputError("Forecast must be read-only and non-persisted.")

    if not isinstance(forecast.get("timeline"), list):
        raise ForecastIntelligenceInputError("Complete forecast timeline is required.")
    if forecast.get("timeline_truncated") is not False:
        raise ForecastIntelligenceInputError("Analysis input must contain the untruncated timeline.")
    event_count = forecast.get("event_count")
    if isinstance(event_count, bool) or not isinstance(event_count, int):
        raise ForecastIntelligenceInputError("Forecast event count must be an integer.")
    if event_count != len(forecast["timeline"]):
        raise ForecastIntelligenceInputError("Forecast event count does not match the complete timeline.")

    events: list[dict[str, Any]] = []
    previous_key: tuple[date, int, str] | None = None
    priority = {
        "obligation": 0,
        "scheduled_expense": 0,
        "scheduled_giving": 0,
        "scheduled_income": 1,
        "expected_contribution": 1,
    }
    for index, raw in enumerate(forecast["timeline"]):
        if not isinstance(raw, dict):
            raise ForecastIntelligenceInputError(f"timeline[{index}] must be an object.")
        kind = raw.get("kind")
        if kind not in EVENT_KINDS:
            raise ForecastIntelligenceInputError(f"timeline[{index}] has an unknown event kind.")
        source = raw.get("source")
        if source not in EVENT_SOURCES[kind]:
            raise ForecastIntelligenceInputError(f"timeline[{index}] has an invalid source for its kind.")
        event_date = _date(raw.get("date"), f"timeline[{index}].date")
        if event_date < as_of or event_date > horizon_end:
            raise ForecastIntelligenceInputError(f"timeline[{index}] falls outside the forecast horizon.")
        amount = _money(raw.get("amount"), f"timeline[{index}].amount", non_negative=True)
        delta = _money(raw.get("cash_delta"), f"timeline[{index}].cash_delta")
        expected_delta = amount if kind in INFLOW_KINDS else -amount
        if delta != expected_delta:
            raise ForecastIntelligenceInputError(f"timeline[{index}] cash delta conflicts with event kind.")
        cash_after = _money(raw.get("projected_cash_after_event"), f"timeline[{index}].projected_cash_after_event")
        sts_after = _money(raw.get("projected_safe_to_spend_after_event"), f"timeline[{index}].projected_safe_to_spend_after_event")
        spendable_after = _money(raw.get("projected_spendable_after_buffer"), f"timeline[{index}].projected_spendable_after_buffer")
        if not isinstance(raw.get("funding_shortfall"), bool) or not isinstance(raw.get("minimum_buffer_breached"), bool):
            raise ForecastIntelligenceInputError(f"timeline[{index}] risk flags must be boolean.")
        label = raw.get("event_label", raw.get("description", raw.get("label", kind.replace("_", " ").title())))
        if not isinstance(label, str):
            raise ForecastIntelligenceInputError(f"timeline[{index}] label must be text.")
        key = (event_date, priority[kind], label.casefold())
        if previous_key is not None and key < previous_key:
            raise ForecastIntelligenceInputError("Timeline ordering does not match deterministic forecast ordering.")
        previous_key = key
        events.append({
            "date": event_date,
            "kind": kind,
            "source": source,
            "event_label": label[:120],
            "amount": amount,
            "cash_delta": delta,
            "projected_cash_after_event": cash_after,
            "projected_safe_to_spend_after_event": sts_after,
            "projected_spendable_after_buffer": spendable_after,
            "funding_shortfall": raw["funding_shortfall"],
            "minimum_buffer_breached": raw["minimum_buffer_breached"],
            "evidence_ref": _evidence_ref(index, {
                "date": event_date.isoformat(),
                "kind": kind,
                "source": source,
                "amount": str(amount),
                "cash_delta": str(delta),
            }),
        })

    safe_context = forecast.get("safe_to_spend_context")
    if not isinstance(safe_context, dict):
        raise ForecastIntelligenceInputError("Safe-to-Spend context is required.")
    minimum_buffer = _money(
        safe_context.get("minimum_buffer"),
        "safe_to_spend_context.minimum_buffer",
        non_negative=True,
    )
    if normalized["funding_shortfall"] != (normalized["lowest_projected_safe_to_spend"] < 0):
        raise ForecastIntelligenceInputError("Funding-shortfall flag conflicts with projected Safe-to-Spend.")
    if normalized["minimum_buffer_breached"] != (
        normalized["lowest_projected_safe_to_spend"] < minimum_buffer
    ):
        raise ForecastIntelligenceInputError("Minimum-buffer flag conflicts with the configured buffer.")
    for index, event in enumerate(events):
        if event["funding_shortfall"] != (event["projected_safe_to_spend_after_event"] < 0):
            raise ForecastIntelligenceInputError(f"timeline[{index}] funding flag conflicts with its projection.")
        if event["minimum_buffer_breached"] != (
            event["projected_safe_to_spend_after_event"] < minimum_buffer
        ):
            raise ForecastIntelligenceInputError(f"timeline[{index}] buffer flag conflicts with its projection.")
        if event["projected_spendable_after_buffer"] != (
            event["projected_safe_to_spend_after_event"] - minimum_buffer
        ):
            raise ForecastIntelligenceInputError(f"timeline[{index}] after-buffer value is inconsistent.")
    coverage = forecast.get("coverage")
    required_coverage_flags = (
        "recurring_transactions",
        "obligation_occurrences_and_schedules",
        "dated_contribution_agreements",
        "recorded_one_off_future_income",
        "undated_expected_income_remaining_current_period_in_timeline",
        "minimum_buffer_applied_to_raw_safe_to_spend",
        "minimum_buffer_adjusted_series",
    )
    if not isinstance(coverage, dict) or any(
        not isinstance(coverage.get(key), bool) for key in required_coverage_flags
    ):
        raise ForecastIntelligenceInputError("Forecast coverage flags are incomplete.")
    warnings = forecast.get("warnings")
    contributions = forecast.get("contributions")
    if not isinstance(warnings, list) or not all(isinstance(item, str) for item in warnings):
        raise ForecastIntelligenceInputError("Forecast warnings must be a list of text.")
    if not isinstance(contributions, dict) or not isinstance(
        contributions.get("other_currency_outstanding"), dict
    ):
        raise ForecastIntelligenceInputError("Contribution currency exclusions are missing.")
    normalized["timeline"] = events
    normalized["coverage"] = coverage
    normalized["warnings"] = warnings
    normalized["contributions"] = contributions
    normalized["safe_to_spend_context"] = safe_context
    return normalized


def _evidence(
    ref: str,
    *,
    source_field: str,
    value: str,
    currency: str,
    measure: str,
    effective_date: str | None = None,
    evidence_type: str = "forecast_event",
) -> dict[str, Any]:
    return {
        "evidence_ref": ref,
        "source_engine": SOURCE_ENGINE,
        "source_field": source_field,
        "value": value,
        "currency": currency,
        "measure": measure,
        "effective_date": effective_date,
        "evidence_type": evidence_type,
        "projection_status": "projected",
    }


def _risk(
    *,
    rule_code: str,
    category: str,
    severity: str,
    title: str,
    explanation: str,
    currency: str,
    affected_amount: Decimal | None,
    evidence_refs: list[str],
    confidence: str = "high",
    confidence_reasons: list[str] | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict[str, Any]:
    stable_material = "|".join((rule_code, start_date or "", end_date or "", *sorted(evidence_refs)))
    risk_id = f"risk_{hashlib.sha256(stable_material.encode('utf-8')).hexdigest()[:16]}"
    return {
        "risk_ref": risk_id,
        "rule_code": rule_code,
        "category": category,
        "severity": severity,
        "status": "active",
        "title": title,
        "explanation_text": explanation,
        "start_date": start_date,
        "end_date": end_date,
        "affected_amount": f"{affected_amount:.2f}" if affected_amount is not None else None,
        "currency": currency,
        "evidence_refs": sorted(set(evidence_refs)),
        "confidence": confidence,
        "confidence_reasons": confidence_reasons or ["ENGINE_FACT_DIRECT"],
    }



def _build_recommendations(risks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Select conservative, non-executing actions from verified risk/evidence pairs."""
    templates = {
        "FUNDING_SHORTFALL_V1": (
            "timing_review",
            "Consider reviewing discretionary outflows and confirming the amount and timing of expected receipts before the projected shortfall window.",
            "The forecast contains a deterministic negative Safe-to-Spend projection.",
        ),
        "MINIMUM_BUFFER_BREACH_V1": (
            "buffer_protection",
            "Consider reviewing upcoming commitments and whether the configured minimum buffer can be protected.",
            "Projected Safe-to-Spend falls below the household's configured minimum buffer.",
        ),
        "OBLIGATION_CONCENTRATION_V1": (
            "obligation_planning",
            "Consider reviewing the timing and funding plan for obligations due on this date.",
            "Multiple recorded obligations share a due date; no materiality threshold is applied.",
        ),
        "INCOME_TIMING_DEPENDENCY_V1": (
            "receipt_confirmation",
            "Consider confirming the expected receipt date and maintaining a contingency plan until the receipt is verified.",
            "A projected shortfall occurs after an outflow and before a later expected inflow; the inflow is not guaranteed.",
        ),
        "FORECAST_COVERAGE_LIMITATION_V1": (
            "data_quality",
            "Consider completing missing dates or currencies and reviewing possible duplicate records before relying on this forecast.",
            "Known exclusions or unresolved overlap warnings limit the completeness of this forecast.",
        ),
    }
    recommendations = []
    for risk in risks:
        template = templates.get(risk.get("rule_code"))
        if not template or risk.get("confidence") == "low":
            continue
        category, text, rationale = template
        refs = list(risk.get("evidence_refs") or [])
        if not refs:
            continue
        recommendations.append({
            "recommendation_ref": "rec_" + hashlib.sha256(
                (str(risk.get("risk_ref")) + "|" + category).encode("utf-8")
            ).hexdigest()[:16],
            "category": category,
            "recommendation_text": text,
            "rationale_text": rationale,
            "triggered_by_risk_ref": risk["risk_ref"],
            "evidence_refs": refs,
            "confidence": risk.get("confidence", "medium"),
            "requires_user_decision": True,
            "execution_status": "not_executed",
            "read_only": True,
        })
    return recommendations


def analyze_forecast_intelligence(forecast: dict[str, Any]) -> dict[str, Any]:
    """Return deterministic risks, evidence and coverage from a complete forecast."""
    facts = validate_forecast_input(forecast)
    currency = facts["currency"]
    events = facts["timeline"]
    evidence: list[dict[str, Any]] = []
    evidence_by_ref: dict[str, dict[str, Any]] = {}

    def add_event_evidence(event: dict[str, Any], source_field: str, value: Decimal, measure: str) -> str:
        ref = event["evidence_ref"]
        if ref not in evidence_by_ref:
            item = _evidence(
                ref,
                source_field=source_field,
                value=f"{value:.2f}",
                currency=currency,
                measure=measure,
                effective_date=event["date"].isoformat(),
            )
            evidence_by_ref[ref] = item
            evidence.append(item)
        return ref

    coverage_flags = facts["coverage"]
    coverage_limits = [
        key for key, value in coverage_flags.items()
        if key not in {"coverage_note", "minimum_buffer_applied_to_raw_safe_to_spend"} and value is False
    ]
    other_currency = facts["contributions"].get("other_currency_outstanding", {})
    excluded_foreign = {
        str(code): str(amount) for code, amount in other_currency.items()
        if _money(amount, f"other_currency_outstanding.{code}", non_negative=True) > 0
    } if isinstance(other_currency, dict) else {}
    warnings = [item for item in facts["warnings"] if isinstance(item, str)]
    overlap_warnings = [
        item for item in warnings
        if "same real-world payment" in item or "same inflow" in item
    ]
    if excluded_foreign:
        coverage_limits.append("foreign_currency_contributions_excluded")
    if overlap_warnings:
        coverage_limits.append("possible_duplicate_modelling")
    coverage_status = "partial" if coverage_limits else "complete"
    direct_confidence = "medium" if coverage_limits else "high"
    direct_confidence_reasons = (
        ["ENGINE_FLAG_DIRECT", "COVERAGE_LIMITATION_PRESENT"]
        if coverage_limits else ["ENGINE_FLAG_DIRECT", "EVENT_COVERAGE_COMPLETE"]
    )

    risks: list[dict[str, Any]] = []
    opening_ref = "ev_opening_safe_to_spend"
    evidence.append(_evidence(
        opening_ref,
        source_field="opening_safe_to_spend",
        value=f'{facts["opening_safe_to_spend"]:.2f}',
        currency=currency,
        measure="opening_safe_to_spend",
        effective_date=facts["as_of"].isoformat(),
        evidence_type="forecast_summary",
    ))

    if facts["funding_shortfall"]:
        ref = "ev_lowest_projected_safe_to_spend"
        evidence.append(_evidence(
            ref,
            source_field="lowest_projected_safe_to_spend",
            value=f'{facts["lowest_projected_safe_to_spend"]:.2f}',
            currency=currency,
            measure="lowest_projected_safe_to_spend",
            effective_date=None,
            evidence_type="forecast_summary",
        ))
        refs = [ref]
        risks.append(_risk(
            rule_code="FUNDING_SHORTFALL_V1",
            category="funding_shortfall",
            severity="critical",
            title="Projected Safe-to-Spend falls below zero",
            explanation="The deterministic forecast indicates that projected Safe-to-Spend becomes negative within this horizon.",
            currency=currency,
            affected_amount=abs(min(Decimal("0.00"), facts["lowest_projected_safe_to_spend"])),
            evidence_refs=refs,
            confidence=direct_confidence,
            confidence_reasons=direct_confidence_reasons,
            start_date=facts["as_of"].isoformat(),
            end_date=facts["horizon_end"].isoformat(),
        ))

    if facts["minimum_buffer_breached"]:
        ref = "ev_lowest_projected_after_minimum_buffer"
        evidence.append(_evidence(
            ref,
            source_field="lowest_projected_after_minimum_buffer",
            value=f'{facts["lowest_projected_after_minimum_buffer"]:.2f}',
            currency=currency,
            measure="lowest_projected_after_minimum_buffer",
            effective_date=None,
            evidence_type="forecast_summary",
        ))
        risks.append(_risk(
            rule_code="MINIMUM_BUFFER_BREACH_V1",
            category="minimum_buffer_breach",
            severity="high",
            title="Projected Safe-to-Spend falls below the minimum buffer",
            explanation="The forecast indicates that projected Safe-to-Spend falls below the household's configured minimum buffer.",
            currency=currency,
            affected_amount=abs(min(Decimal("0.00"), facts["lowest_projected_after_minimum_buffer"])),
            evidence_refs=[ref],
            confidence=direct_confidence,
            confidence_reasons=direct_confidence_reasons,
            start_date=facts["as_of"].isoformat(),
            end_date=facts["horizon_end"].isoformat(),
        ))

    outflows_by_day: dict[date, list[dict[str, Any]]] = defaultdict(list)
    obligations_by_day: dict[date, list[dict[str, Any]]] = defaultdict(list)
    for event in events:
        if event["kind"] in OUTFLOW_KINDS:
            outflows_by_day[event["date"]].append(event)
        if event["kind"] == "obligation":
            obligations_by_day[event["date"]].append(event)

    for day, day_events in sorted(outflows_by_day.items()):
        if len(day_events) < 2:
            continue
        refs = [
            add_event_evidence(event, "amount", event["amount"], "scheduled_outflow")
            for event in day_events
        ]
        total = sum((event["amount"] for event in day_events), Decimal("0.00"))
        risks.append(_risk(
            rule_code="DATED_OUTFLOW_PRESSURE_V1",
            category="dated_outflow_pressure",
            severity="info",
            title="Multiple scheduled outflows fall on the same date",
            explanation="Multiple dated outflows are scheduled on the same day. This is a descriptive timing observation, not a materiality assessment.",
            currency=currency,
            affected_amount=total,
            evidence_refs=refs,
            confidence="medium" if overlap_warnings else "high",
            confidence_reasons=["SCHEDULED_EVENTS_DIRECT", *(
                ["POTENTIAL_DUPLICATE_SOURCE"] if overlap_warnings else []
            )],
            start_date=day.isoformat(),
            end_date=day.isoformat(),
        ))

    for day, day_events in sorted(obligations_by_day.items()):
        if len(day_events) < 2:
            continue
        refs = [
            add_event_evidence(event, "amount", event["amount"], "scheduled_obligation")
            for event in day_events
        ]
        risks.append(_risk(
            rule_code="OBLIGATION_CONCENTRATION_V1",
            category="obligation_concentration",
            severity="info",
            title="Multiple obligations are due on the same date",
            explanation="Several recorded obligations share this due date. No materiality threshold has been applied.",
            currency=currency,
            affected_amount=sum((event["amount"] for event in day_events), Decimal("0.00")),
            evidence_refs=refs,
            confidence="medium" if overlap_warnings else "high",
            confidence_reasons=["OBLIGATION_EVENTS_DIRECT", *(
                ["POTENTIAL_DUPLICATE_SOURCE"] if overlap_warnings else []
            )],
            start_date=day.isoformat(),
            end_date=day.isoformat(),
        ))

    # Income timing dependency is emitted only when an outflow causes a
    # negative projected spendable amount before a later dated inflow arrives.
    for index, event in enumerate(events):
        if event["kind"] not in OUTFLOW_KINDS or event["projected_safe_to_spend_after_event"] >= 0:
            continue
        later_inflow = next((
            item for item in events[index + 1:]
            if item["kind"] in INFLOW_KINDS and item["date"] >= event["date"]
        ), None)
        if later_inflow is None:
            continue
        refs = [
            add_event_evidence(event, "projected_safe_to_spend_after_event",
                               event["projected_safe_to_spend_after_event"], "projected_safe_to_spend"),
            add_event_evidence(later_inflow, "amount", later_inflow["amount"], "expected_inflow"),
        ]
        risks.append(_risk(
            rule_code="INCOME_TIMING_DEPENDENCY_V1",
            category="income_timing_dependency",
            severity="high",
            title="A scheduled outflow precedes an expected inflow during a projected shortfall",
            explanation="The event sequence shows projected Safe-to-Spend below zero after an outflow and before a later scheduled or expected inflow. The receipt is not guaranteed.",
            currency=currency,
            affected_amount=abs(event["projected_safe_to_spend_after_event"]),
            evidence_refs=refs,
            confidence="medium",
            confidence_reasons=["ENGINE_EVENT_SEQUENCE", "EXPECTED_INFLOW_NOT_GUARANTEED"],
            start_date=event["date"].isoformat(),
            end_date=later_inflow["date"].isoformat(),
        ))
        break

    if coverage_limits:
        risks.append(_risk(
            rule_code="FORECAST_COVERAGE_LIMITATION_V1",
            category="coverage_limitation",
            severity="warning",
            title="Some household cash-flow information is outside this forecast",
            explanation="The forecast excludes or cannot fully represent: " + ", ".join(sorted(set(coverage_limits))) + ". Absence from the timeline must not be interpreted as zero.",
            currency=currency,
            affected_amount=None,
            evidence_refs=[opening_ref],
            confidence="high",
            confidence_reasons=["ENGINE_COVERAGE_FLAGS"],
            start_date=facts["as_of"].isoformat(),
            end_date=facts["horizon_end"].isoformat(),
        ))

    # Stable ordering: severity rank, then rule and risk ID.
    severity_rank = {"critical": 0, "high": 1, "warning": 2, "info": 3, "low": 4}
    risks.sort(key=lambda item: (
        severity_rank.get(item["severity"], 9), item["rule_code"], item["risk_ref"]
    ))
    non_coverage_risks = [risk for risk in risks if risk["rule_code"] != "FORECAST_COVERAGE_LIMITATION_V1"]
    status = (
        "risks_detected" if non_coverage_risks else
        "coverage_limited" if coverage_limits else
        "no_triggered_risks"
    )
    return {
        "schema_version": SCHEMA_VERSION,
        "source_engine": SOURCE_ENGINE,
        "as_of": facts["as_of"].isoformat(),
        "currency": currency,
        "horizon_days": facts["horizon_days"],
        "horizon_end": facts["horizon_end"].isoformat(),
        "summary": {
            "status": status,
            "summary_text": (
                f"{len(non_coverage_risks)} cash-flow risk finding(s) identified across "
                f"{facts['horizon_days']} days."
                if non_coverage_risks else
                "No configured cash-flow risk rule was triggered; coverage limitations remain."
                if coverage_limits else
                f"No configured deterministic risk rule was triggered in this {facts['horizon_days']}-day forecast."
            ),
            "funding_shortfall": facts["funding_shortfall"],
            "minimum_buffer_breached": facts["minimum_buffer_breached"],
            "event_count": len(events),
        },
        "coverage": {
            "status": coverage_status,
            "limitations": sorted(set(coverage_limits)),
            "excluded_foreign_currency_contributions": excluded_foreign,
            "overlap_warnings": overlap_warnings,
            "coverage_note": coverage_flags.get("coverage_note"),
        },
        "risks": risks,
        "trends": [],
        "recommendations": _build_recommendations(risks),
        "evidence": evidence,
        "read_only": True,
        "persisted": False,
    }

from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.business import Business, BusinessTransaction
from app.models.household import Household
from app.money import quantize_money
from app.services.businesses import account_balance


def reporting_period(period_start: date | None, period_end: date | None) -> tuple[date, date]:
    today = date.today()
    end = period_end or today
    start = period_start or end.replace(day=1)
    if start > end:
        raise ValueError("period_start must be on or before period_end.")
    if (end - start).days > 366:
        raise ValueError("Reporting periods cannot exceed 367 days.")
    return start, end


def _sum(rows: list[BusinessTransaction], *types: str) -> Decimal:
    wanted = set(types)
    return quantize_money(sum(
        (Decimal(str(row.amount)) for row in rows if row.type in wanted),
        Decimal("0.00"),
    ))


def business_cash_flow(
    db: Session, business: Business, *, period_start: date, period_end: date
) -> dict:
    rows = (
        db.query(BusinessTransaction)
        .filter(
            BusinessTransaction.household_id == business.household_id,
            BusinessTransaction.business_id == business.id,
            BusinessTransaction.deleted_at.is_(None),
            BusinessTransaction.date >= period_start,
            BusinessTransaction.date <= period_end,
        )
        .order_by(BusinessTransaction.date, BusinessTransaction.created_at)
        .all()
    )
    operating_in = _sum(rows, "revenue")
    operating_out = _sum(rows, "expense", "payroll")
    capital_in = _sum(rows, "capital_contribution")
    owner_out = _sum(rows, "withdrawal")
    operating_net = quantize_money(operating_in - operating_out)
    financing_net = quantize_money(capital_in - owner_out)
    current_cash = account_balance(db, business)
    household = db.get(Household, business.household_id)
    currency = household.base_currency if household else "NGN"
    return {
        "business_id": str(business.id),
        "business_name": business.name,
        "period_start": period_start.isoformat(),
        "period_end": period_end.isoformat(),
        "currency": currency,
        "operating_inflows": str(operating_in),
        "operating_outflows": str(operating_out),
        "operating_net_cash_flow": str(operating_net),
        "capital_contributions": str(capital_in),
        "owner_withdrawals": str(owner_out),
        "financing_net_cash_flow": str(financing_net),
        "net_cash_flow": str(quantize_money(operating_net + financing_net)),
        "current_business_cash": None if current_cash is None else str(current_cash),
        "transaction_count": len(rows),
        "cash_balance_note": (
            "Current balance is a present-day balance, not a historical period-end balance."
        ),
    }


def consolidated_business_report(
    db: Session,
    household_id: UUID,
    businesses: list[Business],
    *,
    period_start: date,
    period_end: date,
) -> dict:
    household = db.get(Household, household_id)
    currency = household.base_currency if household else "NGN"
    reports = [
        business_cash_flow(
            db, business, period_start=period_start, period_end=period_end
        )
        for business in businesses
    ]
    fields = (
        "operating_inflows",
        "operating_outflows",
        "operating_net_cash_flow",
        "capital_contributions",
        "owner_withdrawals",
        "financing_net_cash_flow",
        "net_cash_flow",
    )
    totals = {
        key: str(quantize_money(sum(
            (Decimal(report[key]) for report in reports), Decimal("0.00")
        )))
        for key in fields
    }
    totals["current_business_cash"] = str(quantize_money(sum(
        (Decimal(report["current_business_cash"]) for report in reports
         if report["current_business_cash"] is not None),
        Decimal("0.00"),
    )))
    totals["business_count"] = len(reports)
    totals["currency"] = currency
    return {
        "household_id": str(household_id),
        "period_start": period_start.isoformat(),
        "period_end": period_end.isoformat(),
        "currency": currency,
        "businesses": reports,
        "totals": totals,
        "separation": {
            "household_income_and_expenses_included": False,
            "business_cash_included_in_household_safe_to_spend": False,
            "capital_contributions_are_operating_expenses": False,
            "note": (
                "Business results are consolidated across this household's businesses only. "
                "Household ledger activity remains separate; no business cash is added "
                "to household Safe to Spend."
            ),
        },
    }

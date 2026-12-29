from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import HouseholdContext, get_db, require_roles
from app.schemas.cash_flow import CashFlowDayOut, CashFlowOut
from app.schemas.cash_flow_forecast import CashFlowForecastOut
from app.services.cash_flow import compute_cash_flow
from app.services.cash_flow_forecast import build_cash_flow_forecast, build_cash_flow_forecast_analysis_input
from app.services.forecast_intelligence import analyze_forecast_intelligence
from app.services.privacy_gateway import sanitize_provider_context

router = APIRouter(prefix="/cash-flow", tags=["cash-flow"])


@router.get("", response_model=CashFlowOut)
def get_cash_flow(
    ctx: HouseholdContext = Depends(require_roles("owner", "partner")),
    db: Session = Depends(get_db),
    period_start: date | None = Query(default=None),
    period_end: date | None = Query(default=None),
):
    try:
        payload = compute_cash_flow(
            db,
            ctx.household,
            period_start=period_start,
            period_end=period_end,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return CashFlowOut(
        period_start=payload["period_start"],
        period_end=payload["period_end"],
        opening_cash=payload["opening_cash"],
        closing_cash=payload["closing_cash"],
        income=payload["income"],
        expenses=payload["expenses"],
        giving=payload["giving"],
        transfers_net=payload["transfers_net"],
        surplus=payload["surplus"],
        daily=[CashFlowDayOut(**row) for row in payload["daily"]],
    )



@router.get("/forecast", response_model=CashFlowForecastOut)
def get_cash_flow_forecast(
    ctx: HouseholdContext = Depends(require_roles("owner", "partner")),
    db: Session = Depends(get_db),
    horizon_days: int = Query(default=90, ge=1, le=365),
):
    try:
        payload = build_cash_flow_forecast(
            db,
            ctx.household,
            horizon_days=horizon_days,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return CashFlowForecastOut(**payload)



@router.get("/forecast/intelligence")
def get_cash_flow_forecast_intelligence(
    ctx: HouseholdContext = Depends(require_roles("owner", "partner")),
    db: Session = Depends(get_db),
    horizon_days: Literal[7, 30, 60, 90, 180, 365] = Query(default=90),
):
    """Return on-demand deterministic forecast intelligence; never writes financial records."""
    try:
        forecast = build_cash_flow_forecast_analysis_input(
            db, ctx.household, horizon_days=horizon_days
        )
        result = analyze_forecast_intelligence(forecast)
        return sanitize_provider_context(result)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

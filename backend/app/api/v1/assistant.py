from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import HouseholdContext, get_db, get_household_context
from app.schemas.assistant import AssistantToolExecute, AssistantToolResult
from app.services.assistant_tools import execute_assistant_tool
from app.services.privacy_gateway import PrivacyPolicyError

router = APIRouter(prefix="/assistant", tags=["assistant"])


@router.get("/tools")
def get_assistant_tools(
    ctx: HouseholdContext = Depends(get_household_context),
):
    # Tool metadata contains no household data or provider credentials.
    from app.services.assistant_tools import tool_catalog

    available = tool_catalog()
    if ctx.role not in {"owner", "partner"}:
        available = [
            item for item in available
            if item["name"] not in {
                "get_safe_to_spend", "get_allocation_rules", "preview_allocation"
            }
        ]
    return {"tools": available, "execution_policy": "allowlisted_read_only"}


@router.post("/tools/execute", response_model=AssistantToolResult)
def execute_tool(
    payload: AssistantToolExecute,
    ctx: HouseholdContext = Depends(get_household_context),
    db: Session = Depends(get_db),
):
    try:
        data = execute_assistant_tool(
            db,
            ctx,
            tool_name=payload.tool_name,
            arguments=payload.arguments,
        )
    except PrivacyPolicyError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return AssistantToolResult(
        tool_name=payload.tool_name,
        status="success",
        data=data,
        sources=[
            "IPILE_financial_context_engine"
            if payload.tool_name != "preview_allocation"
            else "IPILE_allocation_engine"
        ],
    )

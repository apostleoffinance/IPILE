from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import HouseholdContext, get_db, get_household_context
from app.core.rate_limit import enforce_rate_limit
from app.schemas.assistant import (
    AssistantMessageRequest,
    AssistantMessageResponse,
    AssistantToolExecute,
    AssistantToolResult,
)
from app.services.ai_providers import AIProviderError
from app.services.assistant_runtime import (
    AssistantRuntimeError,
    AssistantRuntimeUnavailable,
    orchestrate_assistant_message,
)
from app.services.assistant_tools import (
    execute_assistant_tool,
    tool_catalog_for_role,
)
from app.services.privacy_gateway import PrivacyPolicyError

router = APIRouter(prefix="/assistant", tags=["assistant"])


@router.get("/tools")
def get_assistant_tools(
    ctx: HouseholdContext = Depends(get_household_context),
):
    # Tool metadata contains no household data or provider credentials.
    return {
        "tools": tool_catalog_for_role(ctx.role),
        "execution_policy": "allowlisted_read_only",
    }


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


@router.post("/message", response_model=AssistantMessageResponse)
def post_assistant_message(
    payload: AssistantMessageRequest,
    ctx: HouseholdContext = Depends(get_household_context),
    db: Session = Depends(get_db),
):
    """Process one conversational turn using authenticated, read-only tools."""
    enforce_rate_limit(f"assistant_message:{ctx.user.id}", limit=20, window_seconds=60)
    try:
        result = orchestrate_assistant_message(
            db,
            ctx,
            message=payload.message,
            history=payload.history,
        )
    except AssistantRuntimeUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except AIProviderError as exc:
        raise HTTPException(
            status_code=503,
            detail="The assistant provider is temporarily unavailable.",
        ) from exc
    except AssistantRuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except PrivacyPolicyError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return AssistantMessageResponse.model_validate(result)

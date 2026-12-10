from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import HouseholdContext, get_db, require_roles
from app.services.ai_analyst import explain_household
from app.services.ai_providers import AIProviderError

router = APIRouter(tags=["ai"])


@router.post("/ai/explain")
def post_ai_explain(
    ctx: HouseholdContext = Depends(require_roles("owner", "partner")),
    db: Session = Depends(get_db),
):
    try:
        payload = explain_household(db, ctx.household, ctx=ctx)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except AIProviderError as exc:
        # Do not silently return a template answer after a configured provider
        # fails; surface a retryable service error without leaking provider data.
        raise HTTPException(
            status_code=503,
            detail="AI service is temporarily unavailable.",
        ) from exc
    db.commit()
    return payload

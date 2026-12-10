import logging

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from app.api.v1 import api_router
from app.api.v1.health import readiness
from app.core.config import get_settings
from app.core.csrf import CsrfMiddleware
from app.core.db import get_db
from app.core.monitoring import RequestContextMiddleware, initialize_error_reporting


class OAuthCallbackQueryRedactionFilter(logging.Filter):
    """Remove OAuth callback query strings from Uvicorn access logs."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if (
            isinstance(args, tuple)
            and len(args) >= 3
            and isinstance(args[2], str)
            and args[2].split("?", 1)[0].endswith("/api/v1/imports/gmail/callback")
        ):
            record.args = (*args[:2], args[2].split("?", 1)[0], *args[3:])
        return True


# Uvicorn's access log includes the raw request target by default. Google sends
# one-time OAuth codes and state in the callback query string, so redact it.
logging.getLogger("uvicorn.access").addFilter(OAuthCallbackQueryRedactionFilter())

settings = get_settings()
initialize_error_reporting(
    dsn=settings.sentry_dsn,
    environment=settings.environment,
    traces_sample_rate=settings.sentry_traces_sample_rate,
)

app = FastAPI(title=settings.app_name, version="0.1.0")


@app.api_route("/", methods=["GET", "HEAD"], tags=["health"])
def root_health(db: Session = Depends(get_db)) -> dict[str, str]:
    """Render platform probe: require a live database and current migrations."""
    return readiness(db)
app.add_middleware(RequestContextMiddleware)
app.add_middleware(CsrfMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*", "X-CSRF-Token", "X-Household-Id", "Idempotency-Key"],
)
app.include_router(api_router)

from collections.abc import Iterator
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.db import Base, get_db
from app.core.rate_limit import reset_rate_limits
from app.main import app
from app.models import (  # noqa: F401
    Account,
    AccountBalance,
    Alert,
    AllocationLine,
    AllocationRule,
    AllocationRun,
    Asset,
    AuditLog,
    BankConnection,
    BankSyncRun,
    BankWebhookEvent,
    BillingEvent,
    BillingPayment,
    BillingSubscription,
    Budget,
    BudgetCategory,
    Business,
    BusinessEmployee,
    BusinessTransaction,
    Category,
    ContributionAgreement,
    ContributionRecord,
    FinancialScore,
    FinancialSnapshot,
    FundContribution,
    GivingPolicy,
    GivingRecord,
    GmailConnection,
    Goal,
    GoalContribution,
    Household,
    HouseholdInvite,
    HouseholdMember,
    IdempotencyRecord,
    ImportJob,
    IncomeSource,
    Investment,
    InvestmentTransaction,
    InvestmentValuationSnapshot,
    Liability,
    NetWorthSnapshot,
    Notification,
    Obligation,
    ObligationOccurrence,
    ReceiptDocument,
    ReconciliationItem,
    ReconciliationSession,
    RecurringTransaction,
    Report,
    SchedulerTick,
    SessionToken,
    Simulation,
    SimulationRun,
    SinkingFund,
    StatementExtractionTask,
    SupportTicket,
    Transaction,
    User,
)

engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class CsrfTestClient(TestClient):
    """Inject double-submit CSRF header on unsafe methods for cookie auth."""

    def request(self, method: str, url: str, **kwargs):  # type: ignore[override]
        upper = method.upper()
        if upper == "POST" and url.split("?", 1)[0] in {
            "/api/v1/income",
            "/api/v1/income/sources",
            "/api/v1/transactions",
        }:
            headers = dict(kwargs.get("headers") or {})
            if not any(key.lower() == "idempotency-key" for key in headers):
                headers["Idempotency-Key"] = str(uuid4())
            kwargs["headers"] = headers
        if upper in {"POST", "PUT", "PATCH", "DELETE"}:
            headers = dict(kwargs.get("headers") or {})
            lowered = {k.lower() for k in headers}
            if "x-csrf-token" not in lowered:
                token = self.cookies.get("ffos_csrf")
                if not token:
                    super().request("GET", "/api/v1/auth/csrf")
                    token = self.cookies.get("ffos_csrf")
                if token:
                    headers["X-CSRF-Token"] = token
                kwargs["headers"] = headers
        return super().request(method, url, **kwargs)


@pytest.fixture(autouse=True)
def _reset_limits() -> None:
    reset_rate_limits()


@pytest.fixture
def client() -> Iterator[TestClient]:
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with CsrfTestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)


def register(client: TestClient, email: str, name: str = "Owner") -> dict:
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "super-secret-12", "display_name": name},
    )
    assert response.status_code == 201, response.text
    return response.json()


def login(client: TestClient, email: str) -> None:
    response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "super-secret-12"},
    )
    assert response.status_code == 200, response.text


def set_current_migration_version(db: Session) -> None:
    """Mark the test database at the repository's actual Alembic head(s)."""
    from app.api.v1.health import _expected_migration_heads

    db.execute(
        text(
            "CREATE TABLE IF NOT EXISTS alembic_version "
            "(version_num VARCHAR(32) NOT NULL)"
        )
    )
    db.execute(text("DELETE FROM alembic_version"))
    for revision in sorted(_expected_migration_heads()):
        db.execute(
            text("INSERT INTO alembic_version (version_num) VALUES (:revision)"),
            {"revision": revision},
        )
    db.commit()

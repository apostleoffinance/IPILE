from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.core.config import get_settings
from app.core.db import Base
from app.models import (  # noqa: F401
    Account,
    AccountBalance,
    Alert,
    FinancialScore,
    FinancialSnapshot,
    AuditLog,
    BankConnection,
    BankSyncRun,
    BankWebhookEvent,
    BillingEvent,
    BillingPayment,
    BillingSubscription,
    HouseholdInvite,
    ImportJob,
    ImportMailbox,
    StatementExtractionTask,
    Notification,
    Report,
    ReconciliationItem,
    ReconciliationSession,
    SchedulerTick,
    SupportTicket,
    Budget,
    BudgetCategory,
    Category,
    ContributionAgreement,
    ContributionRecord,
    ExchangeRate,
    GmailConnection,
    FundContribution,
    Household,
    HouseholdMember,
    IncomeSource,
    InvestmentValuationSnapshot,
    IdempotencyRecord,
    Obligation,
    ObligationOccurrence,
    RecurringTransaction,
    SessionToken,
    SinkingFund,
    Transaction,
    User,
)

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

settings = get_settings()
migration_database_url = settings.database_migration_url or settings.database_url
config.set_main_option("sqlalchemy.url", migration_database_url)
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(url=migration_database_url, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

"""Add durable idempotency and external transaction de-duplication.

Revision ID: 0029_financial_idempotency
Revises: 0028_gmail_sync_diagnostics
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0029_financial_idempotency"
down_revision: Union[str, None] = "0028_gmail_sync_diagnostics"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    duplicates = bind.execute(
        sa.text(
            """
            SELECT household_id, external_id, COUNT(*) AS record_count
            FROM transactions
            WHERE external_id IS NOT NULL AND deleted_at IS NULL
            GROUP BY household_id, external_id
            HAVING COUNT(*) > 1
            """
        )
    ).mappings().all()
    if duplicates:
        examples = ", ".join(
            f"{row['household_id']}:{row['external_id']} ({row['record_count']})"
            for row in duplicates[:10]
        )
        raise RuntimeError(
            "Cannot enforce transaction import de-duplication; duplicate active "
            f"(household_id, external_id) pairs exist: {examples}. Resolve these "
            "records before applying migration 0029."
        )

    op.create_table(
        "idempotency_records",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("household_id", sa.Uuid(), sa.ForeignKey("households.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("key", sa.String(128), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("method", sa.String(10), nullable=False),
        sa.Column("path", sa.String(200), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="processing"),
        sa.Column("response_status", sa.Integer(), nullable=True),
        sa.Column("response_body", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("household_id", "user_id", "key", name="uq_idempotency_household_user_key"),
    )
    op.create_index("ix_idempotency_records_household_id", "idempotency_records", ["household_id"])
    op.create_index("ix_idempotency_records_user_id", "idempotency_records", ["user_id"])
    op.create_index(
        "uq_transactions_household_external_id",
        "transactions",
        ["household_id", "external_id"],
        unique=True,
        postgresql_where=sa.text("external_id IS NOT NULL AND deleted_at IS NULL"),
        sqlite_where=sa.text("external_id IS NOT NULL AND deleted_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_transactions_household_external_id", table_name="transactions")
    op.drop_index("ix_idempotency_records_user_id", table_name="idempotency_records")
    op.drop_index("ix_idempotency_records_household_id", table_name="idempotency_records")
    op.drop_table("idempotency_records")

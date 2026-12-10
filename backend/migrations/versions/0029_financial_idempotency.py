"""Add durable financial request idempotency.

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
    # Transaction import uniqueness is already enforced by migration 0012's
    # uq_transactions_household_external_id partial unique index.
    op.create_table(
        "idempotency_records",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "household_id",
            sa.Uuid(),
            sa.ForeignKey("households.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("key", sa.String(128), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("method", sa.String(10), nullable=False),
        sa.Column("path", sa.String(200), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="processing"),
        sa.Column("response_status", sa.Integer(), nullable=True),
        sa.Column("response_body", sa.JSON(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint(
            "household_id", "user_id", "key",
            name="uq_idempotency_household_user_key",
        ),
    )
    op.create_index("ix_idempotency_records_household_id", "idempotency_records", ["household_id"])
    op.create_index("ix_idempotency_records_user_id", "idempotency_records", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_idempotency_records_user_id", table_name="idempotency_records")
    op.drop_index("ix_idempotency_records_household_id", table_name="idempotency_records")
    op.drop_table("idempotency_records")

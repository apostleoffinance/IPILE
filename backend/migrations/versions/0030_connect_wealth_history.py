"""Durable bank sync diagnostics and investment valuation history.

Revision ID: 0030_connect_wealth_history
Revises: 0029_financial_idempotency
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0030_connect_wealth_history"
down_revision: Union[str, None] = "0029_financial_idempotency"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "bank_sync_runs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("household_id", sa.Uuid(), sa.ForeignKey("households.id", ondelete="CASCADE"), nullable=False),
        sa.Column("connection_id", sa.Uuid(), sa.ForeignKey("bank_connections.id", ondelete="CASCADE"), nullable=False),
        sa.Column("reconciliation_session_id", sa.Uuid(), sa.ForeignKey("reconciliation_sessions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("retry_of_id", sa.Uuid(), sa.ForeignKey("bank_sync_runs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("trigger_type", sa.String(24), nullable=False, server_default="manual"),
        sa.Column("status", sa.String(24), nullable=False, server_default="running"),
        sa.Column("attempt", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("fetched_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("staged_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("duplicate_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("rejected_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_code", sa.String(64), nullable=True),
        sa.Column("error_message", sa.String(500), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('running', 'succeeded', 'partial', 'failed', 'reauth_required')",
            name="ck_bank_sync_runs_status",
        ),
        sa.CheckConstraint("attempt >= 1 AND attempt <= 3", name="ck_bank_sync_runs_attempt"),
    )
    op.create_index("ix_bank_sync_runs_household_id", "bank_sync_runs", ["household_id"])
    op.create_index("ix_bank_sync_runs_connection_id", "bank_sync_runs", ["connection_id"])
    op.create_index("ix_bank_sync_runs_household_started", "bank_sync_runs", ["household_id", "started_at"])

    op.add_column("reconciliation_sessions", sa.Column("rejected_rows", sa.Integer(), nullable=False, server_default="0"))

    with op.batch_alter_table("receipt_documents") as batch_op:
        batch_op.add_column(sa.Column("document_type", sa.String(20), nullable=False, server_default="receipt"))
        batch_op.add_column(sa.Column("document_reference", sa.String(120), nullable=True))
        batch_op.add_column(sa.Column("due_date", sa.Date(), nullable=True))
        batch_op.add_column(sa.Column("obligation_id", sa.Uuid(), nullable=True))
        batch_op.create_foreign_key(
            "fk_receipt_documents_obligation_id", "obligations",
            ["obligation_id"], ["id"], ondelete="SET NULL",
        )
        batch_op.create_check_constraint(
            "ck_receipt_documents_document_type",
            "document_type IN ('receipt', 'invoice')",
        )

    op.add_column(
        "investment_transactions",
        sa.Column("cost_basis_released", sa.Numeric(18, 2), nullable=False, server_default="0.00"),
    )
    op.add_column(
        "investment_transactions",
        sa.Column("realized_gain", sa.Numeric(18, 2), nullable=False, server_default="0.00"),
    )
    op.create_table(
        "investment_valuation_snapshots",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("household_id", sa.Uuid(), sa.ForeignKey("households.id", ondelete="CASCADE"), nullable=False),
        sa.Column("investment_id", sa.Uuid(), sa.ForeignKey("investments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("as_of", sa.Date(), nullable=False),
        sa.Column("current_value", sa.Numeric(18, 2), nullable=False),
        sa.Column("cost_basis", sa.Numeric(18, 2), nullable=False),
        sa.Column("source", sa.String(24), nullable=False, server_default="manual"),
        sa.Column("note", sa.String(300), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint(
            "household_id", "investment_id", "as_of",
            name="uq_investment_valuation_household_investment_date",
        ),
    )
    op.create_index("ix_investment_valuation_snapshots_household_id", "investment_valuation_snapshots", ["household_id"])
    op.create_index("ix_investment_valuation_snapshots_investment_id", "investment_valuation_snapshots", ["investment_id"])


def downgrade() -> None:
    op.drop_index("ix_investment_valuation_snapshots_investment_id", table_name="investment_valuation_snapshots")
    op.drop_index("ix_investment_valuation_snapshots_household_id", table_name="investment_valuation_snapshots")
    op.drop_table("investment_valuation_snapshots")
    op.drop_column("investment_transactions", "realized_gain")
    op.drop_column("investment_transactions", "cost_basis_released")
    op.drop_column("reconciliation_sessions", "rejected_rows")
    with op.batch_alter_table("receipt_documents") as batch_op:
        batch_op.drop_constraint("ck_receipt_documents_document_type", type_="check")
        batch_op.drop_constraint("fk_receipt_documents_obligation_id", type_="foreignkey")
        batch_op.drop_column("obligation_id")
        batch_op.drop_column("due_date")
        batch_op.drop_column("document_reference")
        batch_op.drop_column("document_type")
    op.drop_index("ix_bank_sync_runs_household_started", table_name="bank_sync_runs")
    op.drop_index("ix_bank_sync_runs_connection_id", table_name="bank_sync_runs")
    op.drop_index("ix_bank_sync_runs_household_id", table_name="bank_sync_runs")
    op.drop_table("bank_sync_runs")

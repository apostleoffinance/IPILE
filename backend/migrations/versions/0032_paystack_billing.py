"""Paystack billing and subscription lifecycle records.

Revision ID: 0032_paystack_billing
Revises: 0031_business_reporting_indexes
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0032_paystack_billing"
down_revision: Union[str, None] = "0031_business_reporting_indexes"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "billing_payments",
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
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("provider", sa.String(24), nullable=False, server_default="paystack"),
        sa.Column("reference", sa.String(100), nullable=False, unique=True),
        sa.Column("provider_transaction_id", sa.String(100), nullable=True),
        sa.Column("subscription_code", sa.String(100), nullable=True),
        sa.Column("plan", sa.String(32), nullable=False),
        sa.Column("amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("authorization_url", sa.String(1000), nullable=True),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'success', 'failed', 'reversed')",
            name="ck_billing_payments_status",
        ),
        sa.UniqueConstraint(
            "provider_transaction_id",
            name="uq_billing_payments_provider_transaction_id",
        ),
    )
    op.create_index("ix_billing_payments_household_id", "billing_payments", ["household_id"])
    op.create_index("ix_billing_payments_user_id", "billing_payments", ["user_id"])
    op.create_index(
        "ix_billing_payments_subscription_code",
        "billing_payments",
        ["subscription_code"],
    )

    op.create_table(
        "billing_subscriptions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "household_id",
            sa.Uuid(),
            sa.ForeignKey("households.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("provider", sa.String(24), nullable=False, server_default="paystack"),
        sa.Column("customer_code", sa.String(100), nullable=True),
        sa.Column("subscription_code", sa.String(100), nullable=True, unique=True),
        sa.Column("plan_code", sa.String(100), nullable=True),
        sa.Column("plan", sa.String(32), nullable=False, server_default="family"),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("email_token_encrypted", sa.Text(), nullable=True),
        sa.Column("next_payment_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("current_period_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancel_at_period_end", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("household_id", name="uq_billing_subscriptions_household"),
        sa.CheckConstraint(
            "status IN ('active', 'past_due', 'canceling', 'canceled', 'expired')",
            name="ck_billing_subscriptions_status",
        ),
    )

    op.create_index(
        "ix_billing_subscriptions_customer_plan",
        "billing_subscriptions",
        ["customer_code", "plan_code"],
    )

    op.create_table(
        "billing_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("provider_event_key", sa.String(128), nullable=False, unique=True),
        sa.Column("event_type", sa.String(100), nullable=False),
        sa.Column("reference", sa.String(100), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="processed"),
        sa.Column(
            "processed_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_billing_events_reference", "billing_events", ["reference"])


def downgrade() -> None:
    op.drop_index("ix_billing_events_reference", table_name="billing_events")
    op.drop_table("billing_events")
    op.drop_index("ix_billing_subscriptions_customer_plan", table_name="billing_subscriptions")
    op.drop_table("billing_subscriptions")
    op.drop_index("ix_billing_payments_subscription_code", table_name="billing_payments")
    op.drop_index("ix_billing_payments_user_id", table_name="billing_payments")
    op.drop_index("ix_billing_payments_household_id", table_name="billing_payments")
    op.drop_table("billing_payments")

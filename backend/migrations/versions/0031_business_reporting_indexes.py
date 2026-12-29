"""Indexes for business reporting and income-source dashboards.

Revision ID: 0031_business_reporting_indexes
Revises: 0030_connect_wealth_history
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0031_business_reporting_indexes"
down_revision: Union[str, None] = "0030_connect_wealth_history"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index(
        "ix_business_tx_household_business_date",
        "business_transactions",
        ["household_id", "business_id", "date"],
    )
    op.create_index(
        "ix_business_tx_household_date",
        "business_transactions",
        ["household_id", "date"],
    )
    op.create_index(
        "ix_income_sources_household_active",
        "income_sources",
        ["household_id", "is_active", "deleted_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_income_sources_household_active", table_name="income_sources")
    op.drop_index("ix_business_tx_household_date", table_name="business_transactions")
    op.drop_index("ix_business_tx_household_business_date", table_name="business_transactions")

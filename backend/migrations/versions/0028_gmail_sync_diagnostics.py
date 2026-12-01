"""Persist the latest Gmail sync diagnostic summary."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0028_gmail_sync_diagnostics"
down_revision: Union[str, None] = "0027_statement_extraction_outbox"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "gmail_connections",
        sa.Column("last_sync_summary", sa.JSON(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("gmail_connections", "last_sync_summary")

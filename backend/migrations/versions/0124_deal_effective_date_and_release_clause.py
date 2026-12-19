"""Add is_release_clause and effective_date to deals (P1.2).

Revision ID: 0124
Revises: 0123
Create Date: 2026-12-19
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0124"
down_revision: Union[str, None] = "0123"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "deals",
        sa.Column("is_release_clause", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column(
        "deals",
        sa.Column("effective_date", sa.Date(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("deals", "effective_date")
    op.drop_column("deals", "is_release_clause")

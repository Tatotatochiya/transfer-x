"""Add fee_undisclosed flag on deals (D1).

Revision ID: 0125
Revises: 0124
Create Date: 2026-12-19
"""

import sqlalchemy as sa
from alembic import op

revision = "0125"
down_revision = "0124"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "deals",
        sa.Column("fee_undisclosed", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )


def downgrade() -> None:
    op.drop_column("deals", "fee_undisclosed")

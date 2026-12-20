"""Default user_preferences.push_hide_amounts to true (P3.3).

Revision ID: 0127
Revises: 0126
Create Date: 2026-12-19
"""

import sqlalchemy as sa
from alembic import op

revision = "0127"
down_revision = "0126"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "user_preferences",
        "push_hide_amounts",
        existing_type=sa.Boolean(),
        server_default=sa.text("true"),
    )


def downgrade() -> None:
    op.alter_column(
        "user_preferences",
        "push_hide_amounts",
        existing_type=sa.Boolean(),
        server_default=sa.text("false"),
    )

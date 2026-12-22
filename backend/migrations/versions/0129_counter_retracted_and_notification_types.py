"""Stage 3 enum values: offereventtype COUNTER_RETRACTED (TX-08);
notificationtype HELD_ACTION_FAILED and PRE_CONTRACT_NOTICE (TX-25).

Revision ID: 0129
Revises: 0128
Create Date: 2026-12-22
"""

from alembic import op

revision = "0129"
down_revision = "0128"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TYPE offereventtype ADD VALUE IF NOT EXISTS 'COUNTER_RETRACTED'")
    op.execute("ALTER TYPE notificationtype ADD VALUE IF NOT EXISTS 'HELD_ACTION_FAILED'")
    op.execute("ALTER TYPE notificationtype ADD VALUE IF NOT EXISTS 'PRE_CONTRACT_NOTICE'")


def downgrade() -> None:
    # Postgres does not support dropping a single enum value cleanly.
    pass

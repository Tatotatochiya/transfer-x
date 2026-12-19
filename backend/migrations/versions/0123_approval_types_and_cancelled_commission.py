"""Add approval action types (COUNTER_OFFER, IMPROVE_OFFER, TRIGGER_RELEASE_CLAUSE)
and CommissionStatus.CANCELLED for collapsed deals.

Revision ID: 0123
Revises: 0122
Create Date: 2026-12-19
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0123"
down_revision: Union[str, None] = "0122"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TYPE approvalactiontype ADD VALUE IF NOT EXISTS 'COUNTER_OFFER'")
    op.execute("ALTER TYPE approvalactiontype ADD VALUE IF NOT EXISTS 'IMPROVE_OFFER'")
    op.execute("ALTER TYPE approvalactiontype ADD VALUE IF NOT EXISTS 'TRIGGER_RELEASE_CLAUSE'")
    op.execute("ALTER TYPE commissionstatus ADD VALUE IF NOT EXISTS 'CANCELLED'")


def downgrade() -> None:
    # Postgres cannot drop enum values; they stay unused.
    pass

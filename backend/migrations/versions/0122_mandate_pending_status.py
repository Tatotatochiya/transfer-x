"""Add PENDING status to mandatestatus enum (TRA-144).

Mandates created by agents start PENDING until confirmed by the player,
the player's club, or TransferX staff.

Revision ID: 0122
Revises: 0121
Create Date: 2026-12-19
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0122"
down_revision: Union[str, None] = "0121"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TYPE mandatestatus ADD VALUE IF NOT EXISTS 'PENDING'")


def downgrade() -> None:
    # Postgres can't drop an enum value; it stays, unused.
    pass

"""Add FINANCE value to staffrole enum (P2.2 / D5).

Revision ID: 0126
Revises: 0125
Create Date: 2026-12-19
"""

from alembic import op

revision = "0126"
down_revision = "0125"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TYPE staffrole ADD VALUE IF NOT EXISTS 'FINANCE'")


def downgrade() -> None:
    # Postgres does not support dropping a single enum value cleanly.
    pass

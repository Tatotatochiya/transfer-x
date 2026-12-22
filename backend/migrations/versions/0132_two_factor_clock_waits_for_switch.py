"""Two-factor isn't required yet: clear the grace periods already started.

Stage 4 started a 14-day clock for owners, approvers and staff at their next
sign-in. Requiring it now waits for TWO_FACTOR_REQUIRED_FOR_APPROVERS, so a
clock started before then would run out early. Anyone who has turned
two-factor on keeps it.

Revision ID: 0132
Revises: 0131
Create Date: 2026-12-22
"""

from alembic import op

revision = "0132"
down_revision = "0131"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("UPDATE users SET two_factor_prompted_at = NULL WHERE totp_enabled_at IS NULL")


def downgrade() -> None:
    # The cleared dates aren't kept; the clock starts again at next sign-in.
    pass

"""Hide amounts in pushes for existing users too (TX-28).

0127 changed only the default for new preference rows, so everyone who
already had a row kept seeing fees on their lock screen. Nothing records who
chose to show them, so everyone is set to hide; they can turn it back off in
Settings.

Revision ID: 0131
Revises: 0130
Create Date: 2026-12-22
"""

from alembic import op

revision = "0131"
down_revision = "0130"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("UPDATE user_preferences SET push_hide_amounts = true WHERE push_hide_amounts = false")


def downgrade() -> None:
    # Which rows were false isn't kept, so there's nothing to put back.
    pass

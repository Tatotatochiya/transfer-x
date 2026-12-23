"""Personal terms agree the day a contract ends, not a number of years.

A length in years made contracts end on the anniversary of completion. Football
contracts end with the season. Terms already on the table or agreed keep their
years: the player consented to those.

Revision ID: 0134
Revises: 0133
Create Date: 2026-12-23
"""

import sqlalchemy as sa
from alembic import op

revision = "0134"
down_revision = "0133"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("personal_terms", sa.Column("contract_end_date", sa.Date(), nullable=True))
    op.add_column("deals", sa.Column("contract_end_date", sa.Date(), nullable=True))


def downgrade() -> None:
    op.drop_column("deals", "contract_end_date")
    op.drop_column("personal_terms", "contract_end_date")

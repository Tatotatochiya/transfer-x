"""What bidders see about other offers is the seller's choice, per listing.

`sales.bidder_visibility`: NOTHING, INTEREST or RANKING. Listings already open
become NOTHING: their sellers were never asked, and showing a lone bidder that
it's alone is what this stops. The seller can change it on the listing.

Revision ID: 0135
Revises: 0134
Create Date: 2026-12-23
"""

import sqlalchemy as sa
from alembic import op

revision = "0135"
down_revision = "0134"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("sales", sa.Column("bidder_visibility", sa.String(20), nullable=False, server_default="NOTHING"))


def downgrade() -> None:
    op.drop_column("sales", "bidder_visibility")

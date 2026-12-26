"""Conversation reads: anonymous and named messages are read separately

A buyer's anonymous messages are kept out of its named conversation with the
same club about the same player (conversation/service.resolve), so reading one
must not mark the other as read. Existing rows covered both, so each is copied.

Revision ID: 0136
Revises: 0135
Create Date: 2026-12-26
"""

import sqlalchemy as sa
from alembic import op

revision = "0136"
down_revision = "0135"
branch_labels = None
depends_on = None

_KEY = ["user_id", "player_id", "buyer_club_id"]


def upgrade() -> None:
    op.add_column("conversation_reads", sa.Column("anonymous", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.drop_constraint("conversation_reads_pkey", "conversation_reads", type_="primary")
    op.create_primary_key("conversation_reads_pkey", "conversation_reads", [*_KEY, "anonymous"])
    op.execute(
        "INSERT INTO conversation_reads (user_id, player_id, buyer_club_id, anonymous, read_at) "
        "SELECT user_id, player_id, buyer_club_id, true, read_at FROM conversation_reads WHERE NOT anonymous"
    )


def downgrade() -> None:
    op.execute("DELETE FROM conversation_reads WHERE anonymous")
    op.drop_constraint("conversation_reads_pkey", "conversation_reads", type_="primary")
    op.create_primary_key("conversation_reads_pkey", "conversation_reads", _KEY)
    op.drop_column("conversation_reads", "anonymous")

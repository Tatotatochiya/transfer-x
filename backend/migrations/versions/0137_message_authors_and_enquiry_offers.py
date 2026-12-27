"""Who wrote each message, the offer an enquiry became, and deal notes as messages

- enquiry_messages and offer_messages record the person, not only the club.
- deal_comments records the club written for, so a message keeps its side when
  its author leaves, and a note (which only had a club) can become a message.
- enquiries.offer_id: the offer that followed and closed the enquiry. Open
  enquiries whose offer or deal is already under way are closed the same way.
- deal_notes are copied into deal_comments, for everyone on the deal, as they
  were. The old table is left as it was, unused, so this can be undone.

Revision ID: 0137
Revises: 0136
Create Date: 2026-12-26
"""

import sqlalchemy as sa
from alembic import op

revision = "0137"
down_revision = "0136"
branch_labels = None
depends_on = None

_COLUMNS = [
    ("enquiry_messages", "sender_user_id", "users"),
    ("offer_messages", "sender_user_id", "users"),
    ("deal_comments", "author_club_id", "clubs"),
    ("enquiries", "offer_id", "offers"),
]


def upgrade() -> None:
    for table, column, target in _COLUMNS:
        op.add_column(table, sa.Column(column, sa.Uuid(), nullable=True))
        op.create_foreign_key(f"fk_{table}_{column}", table, target, [column], ["id"], ondelete="SET NULL")

    op.execute(
        "INSERT INTO deal_comments (id, deal_id, author_club_id, body, mentioned_user_ids, audience, created_at) "
        "SELECT id, deal_id, author_club_id, body, '[]', 'SHARED', created_at FROM deal_notes"
    )
    # Never by an anonymous offer on a named enquiry, or the other way round:
    # that would tell the seller who the hidden club is (enquiries/service.close_for_offer).
    op.execute(
        "UPDATE enquiries SET status = 'CLOSED', offer_id = o.id FROM offers o "
        "WHERE enquiries.status = 'OPEN' AND o.player_id = enquiries.player_id "
        "AND o.from_club_id = enquiries.from_club_id AND o.to_club_id = enquiries.to_club_id "
        "AND ((o.status IN ('SENT', 'COUNTERED') AND o.is_anonymous = enquiries.is_anonymous) "
        "     OR EXISTS (SELECT 1 FROM deals d WHERE d.offer_id = o.id "
        "                AND d.status IN ('IN_PROGRESS', 'PENDING_COMPLETION')))"
    )


def downgrade() -> None:
    op.execute("DELETE FROM deal_comments WHERE id IN (SELECT id FROM deal_notes)")
    for table, column, _ in reversed(_COLUMNS):
        op.drop_constraint(f"fk_{table}_{column}", table, type_="foreignkey")
        op.drop_column(table, column)

"""Questions between colleagues that can be answered, and enquiries a selling club starts

- team_questions, team_question_people, team_question_messages: a question
  from Lite's Ask buttons used to be only an alert, with no way to reply.
- enquiries.started_by_owner: the player's own club wrote first, to ask
  whether the other club wants him.

Revision ID: 0138
Revises: 0137
Create Date: 2026-12-27
"""

import sqlalchemy as sa
from alembic import op

revision = "0138"
down_revision = "0137"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("enquiries", sa.Column("started_by_owner", sa.Boolean(), nullable=False, server_default="false"))
    op.create_table(
        "team_questions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("club_id", sa.Uuid(), sa.ForeignKey("clubs.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("asker_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("subject_type", sa.String(10), nullable=False),
        sa.Column("subject_id", sa.Uuid(), nullable=True),
        sa.Column("player_id", sa.Uuid(), sa.ForeignKey("players.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        "team_question_people",
        sa.Column("question_id", sa.Uuid(), sa.ForeignKey("team_questions.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "team_question_messages",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("question_id", sa.Uuid(), sa.ForeignKey("team_questions.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("sender_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("team_question_messages")
    op.drop_table("team_question_people")
    op.drop_table("team_questions")
    op.drop_column("enquiries", "started_by_owner")

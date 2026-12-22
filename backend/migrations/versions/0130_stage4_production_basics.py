"""Stage 4 (2026-12-21 review): production basics.

- rate_limit_hits: sign-in and password-reset limits in Postgres (TX-05, TX-24).
- users: two-factor sign-in columns (TX-05).
- stored_files: deal documents in Postgres instead of the container's disk (TX-06).
- deals: one open deal per player past personal terms (TX-13); a pending
  mutual cancellation (TX-17).
- notificationtype DEAL_CANCELLATION_REQUESTED (TX-17).

Revision ID: 0130
Revises: 0129
Create Date: 2026-12-22
"""

import sqlalchemy as sa
from alembic import op

revision = "0130"
down_revision = "0129"
branch_labels = None
depends_on = None

_ONE_COMMITTED_WHERE = (
    "(status = 'IN_PROGRESS' AND stage IN ('PAPERWORK', 'CONFIRMED')) OR status = 'PENDING_COMPLETION'"
)


def upgrade() -> None:
    op.create_table(
        "rate_limit_hits",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("key", sa.String(320), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_rate_limit_hits_key_at", "rate_limit_hits", ["key", "created_at"])

    op.create_table(
        "stored_files",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("path", sa.String(500), nullable=False, unique=True),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.add_column("users", sa.Column("totp_secret_enc", sa.String(255), nullable=True))
    op.add_column("users", sa.Column("totp_pending_enc", sa.String(255), nullable=True))
    op.add_column("users", sa.Column("totp_enabled_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("totp_last_step", sa.Integer(), nullable=True))
    op.add_column("users", sa.Column("totp_recovery_hashes", sa.JSON(), nullable=True))
    op.add_column("users", sa.Column("two_factor_prompted_at", sa.DateTime(timezone=True), nullable=True))

    op.add_column("deals", sa.Column("cancellation_requested_by_club_id", sa.Uuid(), nullable=True))
    op.create_foreign_key("fk_deals_cancellation_club", "deals", "clubs",
                          ["cancellation_requested_by_club_id"], ["id"], ondelete="SET NULL")
    op.add_column("deals", sa.Column("cancellation_reason", sa.String(500), nullable=True))
    op.add_column("deals", sa.Column("cancellation_requested_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("uq_deals_one_committed_per_player", "deals", ["player_id"], unique=True,
                    postgresql_where=sa.text(_ONE_COMMITTED_WHERE))

    op.execute("ALTER TYPE notificationtype ADD VALUE IF NOT EXISTS 'DEAL_CANCELLATION_REQUESTED'")


def downgrade() -> None:
    op.drop_index("uq_deals_one_committed_per_player", table_name="deals")
    op.drop_column("deals", "cancellation_requested_at")
    op.drop_column("deals", "cancellation_reason")
    op.drop_constraint("fk_deals_cancellation_club", "deals", type_="foreignkey")
    op.drop_column("deals", "cancellation_requested_by_club_id")
    for col in ("two_factor_prompted_at", "totp_recovery_hashes", "totp_last_step", "totp_enabled_at",
                "totp_pending_enc", "totp_secret_enc"):
        op.drop_column("users", col)
    op.drop_table("stored_files")
    op.drop_index("ix_rate_limit_hits_key_at", table_name="rate_limit_hits")
    op.drop_table("rate_limit_hits")
    # notificationtype keeps DEAL_CANCELLATION_REQUESTED: Postgres can't drop one enum value.

"""When each person last read a transfer's conversation (migration 0110), and
questions between colleagues (migration 0138)."""
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class ConversationRead(Base):
    """One row per person per transfer conversation: the player and the
    buying club identify it (ADR 0008: one conversation per transfer, across
    its enquiry, offers and deal). Messages from others after `read_at` are
    unread for that person. Per person, not per club: a colleague reading it
    doesn't mean you have. The buyer's anonymous messages (`anonymous`) have
    their own row: until a deal they're a separate conversation."""
    __tablename__ = "conversation_reads"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    player_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("players.id", ondelete="CASCADE"), primary_key=True
    )
    buyer_club_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("clubs.id", ondelete="CASCADE"), primary_key=True
    )
    anonymous: Mapped[bool] = mapped_column(Boolean, primary_key=True, default=False, server_default="false")
    read_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class TeamQuestion(Base):
    """A question to colleagues, from Lite's "Ask Sam" buttons (lite/team.py).
    Its messages are only for the people on it, while they're at the club."""
    __tablename__ = "team_questions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    club_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("clubs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    asker_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    # What it's about: "player", "offer", "deal" or "general".
    subject_type: Mapped[str] = mapped_column(String(10), nullable=False)
    subject_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    player_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("players.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    player: Mapped["app.players.models.Player | None"] = relationship("Player")  # type: ignore[name-defined]
    people: Mapped[list["TeamQuestionPerson"]] = relationship("TeamQuestionPerson", cascade="all, delete-orphan")
    messages: Mapped[list["TeamQuestionMessage"]] = relationship(
        "TeamQuestionMessage", order_by="TeamQuestionMessage.created_at", cascade="all, delete-orphan"
    )


class TeamQuestionPerson(Base):
    """Someone on a question: who asked and who was asked, and what they've read."""
    __tablename__ = "team_question_people"

    question_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("team_questions.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["app.auth.models.User"] = relationship("User")  # type: ignore[name-defined]


class TeamQuestionMessage(Base):
    __tablename__ = "team_question_messages"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    question_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("team_questions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sender_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    sender: Mapped["app.auth.models.User | None"] = relationship("User")  # type: ignore[name-defined]

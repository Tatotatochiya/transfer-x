import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.auth.models import User
from app.clubs import service as clubs_service
from app.conversation import questions, representatives, service
from app.conversation.models import TeamQuestion
from app.database import get_db

router = APIRouter(tags=["conversation"])

# The last four: an agent's or a player's (representatives.py), and a question's (questions.py).
Audience = Literal["both_clubs", "deal_everyone", "our_club", "with_agent",
                   "with_club", "with_player", "with_my_agent", "colleagues"]


class ConversationMessage(BaseModel):
    id: uuid.UUID
    source: Literal["enquiry", "offer", "deal", "agent", "question"]
    audience: Audience
    audience_label: str
    author: str
    mine: bool  # this person wrote it
    ours: bool = False  # their club did
    body: str
    created_at: datetime
    context: str


class AudienceOption(BaseModel):
    key: Audience
    label: str


class LiveItems(BaseModel):
    """What a new message would attach to now, so the page can offer the
    right AI draft (an offer note, an enquiry reply, a deal message)."""
    offer_id: uuid.UUID | None = None
    enquiry_id: uuid.UUID | None = None
    deal_id: uuid.UUID | None = None


class ConversationResponse(BaseModel):
    messages: list[ConversationMessage]
    can_post_to: list[AudienceOption]
    live: LiveItems = LiveItems()
    # Messages from others since this person last marked it read (POST
    # /conversation/read). Reading it here doesn't mark it.
    unread: int = 0


class ConversationPost(BaseModel):
    offer_id: uuid.UUID | None = None
    deal_id: uuid.UUID | None = None
    enquiry_id: uuid.UUID | None = None
    question_id: uuid.UUID | None = None
    audience: Audience
    body: str = Field(min_length=1, max_length=4000)
    # Deal messages everyone can read only: people on the deal to notify.
    mentioned_user_ids: list[uuid.UUID] = []


class ConversationRow(BaseModel):
    """One conversation on the Messages page: a transfer, or a question
    between colleagues."""
    kind: Literal["enquiry", "offer", "deal", "question"]
    entity_id: uuid.UUID
    link: str | None  # its own page; a question's is what it's about, if anything
    refs: list[str]  # "offer/{id}"…: everything this conversation covers
    side: Literal["BUYING", "SELLING"] | None = None  # null for an agent, a player or a question
    parties: str | None = None  # then, who it's between: "Leeds to Liverpool", "You and Sam"
    is_loan: bool = False
    player_id: uuid.UUID | None = None
    player_name: str
    player_photo_url: str | None = None
    club_id: uuid.UUID | None = None  # with the name, masked while a buyer is hidden
    club_name: str | None = None
    club_crest_url: str | None = None
    anonymous: bool = False
    status: str
    unread: int = 0
    last_author: str
    last_mine: bool
    last_at: datetime
    last_body: str
    last_audience_label: str | None = None  # only when not everyone could read it


class ConversationList(BaseModel):
    total: int
    items: list[ConversationRow]


class UnreadConversations(BaseModel):
    count: int


@dataclass
class Context:
    """What the request names, for the person asking: a transfer or a question."""
    offer_id: uuid.UUID | None = None
    deal_id: uuid.UUID | None = None
    enquiry_id: uuid.UUID | None = None
    question_id: uuid.UUID | None = None


async def _load(db, user, ctx: Context):
    """(their club or None, the transfer or question)."""
    try:
        if representatives.is_representative(user):
            return None, await representatives.resolve(db, user, ctx.deal_id)
        club, _ = await clubs_service.get_club_and_role_for_user(db, user.id)
        if club is None:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No club profile")
        if ctx.question_id is not None:
            found = await questions.for_person(db, user, club.id, ctx.question_id)
            if not found:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Question not found")
            return club, found[0]
        return club, await service.resolve(db, club.id, offer_id=ctx.offer_id, deal_id=ctx.deal_id, enquiry_id=ctx.enquiry_id)
    except service.ConversationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)


async def _response(db, t, user) -> ConversationResponse:
    if isinstance(t, TeamQuestion):
        return ConversationResponse(
            messages=[ConversationMessage(**m) for m in questions.messages(t, user)], unread=questions.unread(t, user),
            can_post_to=[AudienceOption(key=questions.AUDIENCE, label=questions.audience_label(t, user))],
        )
    msgs = await service.messages(db, t, user)
    club = t.viewer == "club"
    return ConversationResponse(
        messages=[ConversationMessage(**m) for m in msgs],
        unread=await service.unread_count(db, t, user, msgs),
        can_post_to=[AudienceOption(key=k, label=service.AUDIENCE_LABEL[k] if club else representatives.label(t, k))
                     for k in await service.post_options(db, t)],
        live=LiveItems(
            offer_id=t.open_offer.id if t.open_offer else None,
            enquiry_id=t.open_enquiry.id if t.open_enquiry else None,
            deal_id=t.live_deal.id if t.live_deal else None,
        ),
    )


@router.get("/conversation", response_model=ConversationResponse)
async def get_conversation(
    ctx: Context = Depends(),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ConversationResponse:
    """Everything said about one transfer (enquiry, offers, deal and the agent
    thread) that this person can see, in order (product ADR 0008); or a
    question between colleagues."""
    _club, t = await _load(db, current_user, ctx)
    return await _response(db, t, current_user)


@router.post("/conversation/read", status_code=status.HTTP_204_NO_CONTENT)
async def mark_conversation_read(
    ctx: Context = Depends(),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """The person has seen this conversation as it is now."""
    _club, t = await _load(db, current_user, ctx)
    await (questions if isinstance(t, TeamQuestion) else service).mark_read(db, t, current_user)
    await db.commit()


@router.post("/conversation", response_model=ConversationResponse)
async def post_to_conversation(
    body: ConversationPost,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ConversationResponse:
    ctx = Context(body.offer_id, body.deal_id, body.enquiry_id, body.question_id)
    club, t = await _load(db, current_user, ctx)
    if isinstance(t, TeamQuestion):
        if not body.body.strip():
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Write a message first")
        await questions.reply(db, t, current_user, body.body.strip())
    else:
        try:
            await service.post(db, t, current_user, club, audience=body.audience, body=body.body,
                               mentioned_user_ids=body.mentioned_user_ids)
        except service.ConversationError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail)
    _club, t = await _load(db, current_user, ctx)
    return await _response(db, t, current_user)


async def _club_id(db: AsyncSession, user: User) -> uuid.UUID | None:
    """Their club's id, or None for an agent or a player."""
    if representatives.is_representative(user):
        return None
    club, _ = await clubs_service.get_club_and_role_for_user(db, user.id)
    if club is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No club profile")
    return club.id


@router.get("/conversations", response_model=ConversationList)
async def list_conversations(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ConversationList:
    """Every conversation the person's club, or an agent or player, is in,
    newest first (the Messages page)."""
    return ConversationList(**await service.list_conversations(db, await _club_id(db, current_user), current_user))


@router.get("/conversations/unread-count", response_model=UnreadConversations)
async def unread_conversations(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UnreadConversations:
    """How many conversations have something new for this person."""
    return UnreadConversations(count=await service.unread_conversations(db, await _club_id(db, current_user), current_user))

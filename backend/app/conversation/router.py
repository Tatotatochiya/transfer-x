import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.auth.models import User
from app.clubs import service as clubs_service
from app.conversation import service
from app.database import get_db

router = APIRouter(tags=["conversation"])

Audience = Literal["both_clubs", "deal_everyone", "our_club", "with_agent"]


class ConversationMessage(BaseModel):
    id: uuid.UUID
    source: Literal["enquiry", "offer", "deal", "agent"]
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
    audience: Audience
    body: str = Field(min_length=1, max_length=4000)
    # Deal messages everyone can read only: people on the deal to notify.
    mentioned_user_ids: list[uuid.UUID] = []


class ConversationRow(BaseModel):
    """One conversation on the Messages page."""
    kind: Literal["enquiry", "offer", "deal"]
    entity_id: uuid.UUID
    link: str
    refs: list[str]  # "offer/{id}"…: everything this conversation covers
    side: Literal["BUYING", "SELLING"]
    is_loan: bool = False
    player_id: uuid.UUID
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


async def _load(db, user, offer_id, deal_id, enquiry_id):
    club, _ = await clubs_service.get_club_and_role_for_user(db, user.id)
    if club is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No club profile")
    try:
        t = await service.resolve(db, club.id, offer_id=offer_id, deal_id=deal_id, enquiry_id=enquiry_id)
    except service.ConversationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)
    return club, t


async def _response(db, t, user) -> ConversationResponse:
    msgs = await service.messages(db, t, user)
    return ConversationResponse(
        messages=[ConversationMessage(**m) for m in msgs],
        unread=await service.unread_count(db, t, user, msgs),
        can_post_to=[AudienceOption(key=k, label=service.AUDIENCE_LABEL[k]) for k in await service.post_options(db, t)],
        live=LiveItems(
            offer_id=t.open_offer.id if t.open_offer else None,
            enquiry_id=t.open_enquiry.id if t.open_enquiry else None,
            deal_id=t.live_deal.id if t.live_deal else None,
        ),
    )


@router.get("/conversation", response_model=ConversationResponse)
async def get_conversation(
    offer_id: uuid.UUID | None = None,
    deal_id: uuid.UUID | None = None,
    enquiry_id: uuid.UUID | None = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ConversationResponse:
    """Everything said about one transfer (enquiry, offers, deal and the agent
    thread) that this club can see, in order (product ADR 0008)."""
    _club, t = await _load(db, current_user, offer_id, deal_id, enquiry_id)
    return await _response(db, t, current_user)


@router.post("/conversation/read", status_code=status.HTTP_204_NO_CONTENT)
async def mark_conversation_read(
    offer_id: uuid.UUID | None = None,
    deal_id: uuid.UUID | None = None,
    enquiry_id: uuid.UUID | None = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """The person has seen this transfer's conversation as it is now."""
    _club, t = await _load(db, current_user, offer_id, deal_id, enquiry_id)
    await service.mark_read(db, t, current_user)
    await db.commit()


@router.post("/conversation", response_model=ConversationResponse)
async def post_to_conversation(
    body: ConversationPost,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ConversationResponse:
    club, t = await _load(db, current_user, body.offer_id, body.deal_id, body.enquiry_id)
    try:
        await service.post(db, t, current_user, club, audience=body.audience, body=body.body,
                           mentioned_user_ids=body.mentioned_user_ids)
    except service.ConversationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)
    _club, t = await _load(db, current_user, body.offer_id, body.deal_id, body.enquiry_id)
    return await _response(db, t, current_user)


async def _club_id(db: AsyncSession, user: User) -> uuid.UUID:
    club, _ = await clubs_service.get_club_and_role_for_user(db, user.id)
    if club is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No club profile")
    return club.id


@router.get("/conversations", response_model=ConversationList)
async def list_conversations(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ConversationList:
    """Every conversation the club is in, newest first (the Messages page)."""
    return ConversationList(**await service.list_conversations(db, await _club_id(db, current_user), current_user))


@router.get("/conversations/unread-count", response_model=UnreadConversations)
async def unread_conversations(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UnreadConversations:
    """How many conversations have something new for this person."""
    return UnreadConversations(count=await service.unread_conversations(db, await _club_id(db, current_user), current_user))

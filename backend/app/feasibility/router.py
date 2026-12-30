"""GET /players/{id}/feasibility and its batch: how realistic a signing is
for the viewer's club. Club members only: the answer uses the club's budget."""
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.clubs import facts as club_facts
from app.clubs.facts import PlayerClubFacts
from app.clubs.models import Club
from app.clubs.service import get_club_for_user
from app.database import get_db
from app.deps import get_current_user
from app.feasibility import service
from app.feasibility.schemas import BatchRequest, BatchResponse, Feasibility
from app.players.models import Player
from app.players.service import get_owning_club_id

router = APIRouter(tags=["feasibility"])


async def _viewer_club(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    club = await get_club_for_user(db, user.id)
    if club is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only a club's own staff can see this.")
    return club


@router.get("/{player_id}/feasibility", response_model=Feasibility | None)
async def player_feasibility(
    player_id: uuid.UUID, club=Depends(_viewer_club), user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Feasibility | None:
    """Null when there's nothing to say: the club's own player, one it's
    already signing, or one at a club that isn't on TransferEx."""
    player = await db.get(Player, player_id)
    if player is None or not service.is_visible(player, user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Player not found")
    return (await service.for_club(db, club, [player], user_id=user.id)).get(player_id)


@router.get("/{player_id}/club-facts", response_model=PlayerClubFacts | None)
async def player_club_facts(
    player_id: uuid.UUID, club=Depends(_viewer_club), user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PlayerClubFacts | None:
    """Up to two lines about his club that bear on signing him. Null for our
    own player, or one with no club on TransferEx."""
    player = await db.get(Player, player_id)
    if player is None or not service.is_visible(player, user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Player not found")
    owner_id = await get_owning_club_id(db, player)
    if owner_id is None or owner_id == club.id:
        return None
    owner = await db.get(Club, owner_id)
    return PlayerClubFacts(club_name=owner.name, lines=await club_facts.for_player(db, owner, player))


@router.post("/feasibility/batch", response_model=BatchResponse)
async def batch_feasibility(
    body: BatchRequest, club=Depends(_viewer_club), user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> BatchResponse:
    players = list((await db.execute(select(Player).where(Player.id.in_(body.player_ids)))).scalars())
    return BatchResponse(results=await service.for_club(db, club, players, user_id=user.id))

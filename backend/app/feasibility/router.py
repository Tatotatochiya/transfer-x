"""GET /players/{id}/feasibility and its batch: how realistic a signing is
for the viewer's club. Club members only: the answer uses the club's budget."""
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.clubs.service import get_club_for_user
from app.database import get_db
from app.deps import get_current_user
from app.feasibility import service
from app.feasibility.schemas import BatchRequest, BatchResponse, Feasibility
from app.players.models import Player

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


@router.post("/feasibility/batch", response_model=BatchResponse)
async def batch_feasibility(
    body: BatchRequest, club=Depends(_viewer_club), user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> BatchResponse:
    players = list((await db.execute(select(Player).where(Player.id.in_(body.player_ids)))).scalars())
    return BatchResponse(results=await service.for_club(db, club, players, user_id=user.id))

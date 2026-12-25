import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents import service
from app.agents.models import AgentCommission
from app.agents.schemas import (
    AgentCommissionsResponse,
    AgentCommissionResponse,
    AgentPipelineResponse,
    AgentProfileResponse,
    AgentUpdateRequest,
    CommissionStatusUpdate,
    DealSummary,
    InvitationResponse,
    RepresentedPlayerItem,
    RosterImportRequest,
    RosterImportResult,
    RosterPreviewResponse,
)
from app.auth.models import AgentProfile, User
from app.database import get_db
from app.deps import get_current_agent_profile, get_current_user
from app.mandates import alerts_service
from app.mandates.schemas import ClientAlertResponse
from app.clubs.schemas import PlayerAccountStatusResponse, PlayerInvitationCreateRequest, PlayerInvitationResponse

router = APIRouter(tags=["agents"])


@router.get("/me", response_model=AgentProfileResponse)
async def get_agent_profile(
    profile: AgentProfile = Depends(get_current_agent_profile),
) -> AgentProfileResponse:
    return AgentProfileResponse.model_validate(profile)


@router.patch("/me", response_model=AgentProfileResponse)
async def update_agent_profile(
    body: AgentUpdateRequest,
    profile: AgentProfile = Depends(get_current_agent_profile),
    db: AsyncSession = Depends(get_db),
) -> AgentProfileResponse:
    updates = body.model_dump(exclude_none=True)
    if updates:
        await service.update_profile(db, profile, **updates)
        await db.commit()
    return AgentProfileResponse.model_validate(profile)


@router.get("/me/players", response_model=list[RepresentedPlayerItem])
async def list_represented_players(
    profile: AgentProfile = Depends(get_current_agent_profile),
    db: AsyncSession = Depends(get_db),
) -> list[RepresentedPlayerItem]:
    rows = await service.list_represented_players(db, profile.id)
    return [
        RepresentedPlayerItem(
            mandate_id=mandate.id,
            player_id=player.id,
            player_name=player.name,
            player_position=getattr(player.position, "value", player.position) if player.position else None,
            exclusive=mandate.exclusive,
            start_date=mandate.start_date,
            end_date=mandate.end_date,
            status=mandate.status,
            client_status=mandate.client_status,
        )
        for mandate, player in rows
    ]


_MAX_ROSTER_CSV_BYTES = 1 * 1024 * 1024  # 1 MB


@router.post("/me/roster/preview", response_model=RosterPreviewResponse)
async def preview_roster_import(
    file: UploadFile,
    request: Request,
    profile: AgentProfile = Depends(get_current_agent_profile),
    db: AsyncSession = Depends(get_db),
) -> RosterPreviewResponse:
    from app.common.uploads import read_upload_with_limit

    content = await read_upload_with_limit(
        file,
        max_bytes=_MAX_ROSTER_CSV_BYTES,
        content_length=request.headers.get("content-length"),
    )
    return await service.parse_csv_roster(db, content)


@router.post("/me/roster/import", response_model=RosterImportResult)
async def import_roster(
    body: RosterImportRequest,
    profile: AgentProfile = Depends(get_current_agent_profile),
    db: AsyncSession = Depends(get_db),
) -> RosterImportResult:
    result = await service.import_roster(db, profile.id, body)
    await db.commit()
    return result


@router.get("/me/pipeline", response_model=AgentPipelineResponse)
async def get_pipeline(
    profile: AgentProfile = Depends(get_current_agent_profile),
    db: AsyncSession = Depends(get_db),
) -> AgentPipelineResponse:
    return await service.get_agent_pipeline(db, profile.id, agent_user_id=profile.user_id)


@router.get("/me/invitations", response_model=list[InvitationResponse])
async def list_invitations(
    profile: AgentProfile = Depends(get_current_agent_profile),
    db: AsyncSession = Depends(get_db),
) -> list[InvitationResponse]:
    invitations = await service.list_invitations(db, profile.id)
    return [
        InvitationResponse(
            id=inv.id,
            deal_id=inv.deal_id,
            status=inv.status,
            created_at=inv.created_at,
            deal=DealSummary(
                id=inv.deal.id,
                agreed_fee=inv.deal.agreed_fee,
                buyer_club_name=inv.deal.buyer_club.name if inv.deal.buyer_club else None,
                seller_club_name=inv.deal.seller_club.name if inv.deal.seller_club else None,
                player_name=inv.deal.player.name if inv.deal.player else None,
                player_id=inv.deal.player_id,
                buyer_club_id=inv.deal.buyer_club_id,
                seller_club_id=inv.deal.seller_club_id,
                buyer_club_crest=inv.deal.buyer_club.crest_url if inv.deal.buyer_club else None,
                seller_club_crest=inv.deal.seller_club.crest_url if inv.deal.seller_club else None,
            ) if inv.deal else None,
        )
        for inv in invitations
    ]


# ── TRA-132: Commission endpoints ─────────────────────────────────────────────

def _commission_response(commission: AgentCommission, deal=None) -> AgentCommissionResponse:
    resp = AgentCommissionResponse.model_validate(commission)
    if deal is not None:
        resp.player_name = deal.player.name if deal.player else None
        resp.buyer_club_name = deal.buyer_club.name if deal.buyer_club else None
        resp.seller_club_name = deal.seller_club.name if deal.seller_club else None
    return resp


@router.get("/me/commissions", response_model=AgentCommissionsResponse)
async def get_commissions(
    profile: AgentProfile = Depends(get_current_agent_profile),
    db: AsyncSession = Depends(get_db),
) -> AgentCommissionsResponse:
    data = await service.get_agent_commissions(db, profile.id)
    deals = data.get("deals", {})
    return AgentCommissionsResponse(
        summary=data["summary"],
        commissions=[_commission_response(c, deals.get(c.deal_id)) for c in data["commissions"]],
    )


@router.patch("/me/commissions/{commission_id}/status", response_model=AgentCommissionResponse)
async def update_commission_status(
    commission_id: uuid.UUID,
    body: CommissionStatusUpdate,
    profile: AgentProfile = Depends(get_current_agent_profile),
    db: AsyncSession = Depends(get_db),
) -> AgentCommissionResponse:
    result = await db.execute(
        select(AgentCommission).where(
            AgentCommission.id == commission_id,
            AgentCommission.agent_id == profile.id,
        )
    )
    commission = result.scalar_one_or_none()
    if not commission:
        raise HTTPException(status_code=404, detail="Commission not found")
    try:
        commission = await service.update_commission_status(
            db, commission, new_status=body.status, allow_mark_paid=False
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    await db.commit()
    return _commission_response(commission)


@router.patch("/commissions/{commission_id}/paid", response_model=AgentCommissionResponse)
async def mark_commission_paid(
    commission_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AgentCommissionResponse:
    """P2.3: only the paying club (DEAL_WRITE or FINANCE_WRITE) or TransferEx
    staff can confirm an invoiced agent commission as PAID."""
    from app.agents.models import CommissionStatus
    from app.audit import service as audit_service
    from app.clubs import service as clubs_service
    from app.clubs.capabilities import Capability, ensure_any_club_capability
    from app.deals import service as deals_service

    commission = await db.get(AgentCommission, commission_id)
    if commission is None:
        raise HTTPException(status_code=404, detail="Commission not found")
    deal = await deals_service.get_deal_by_id(db, commission.deal_id)
    if deal is None:
        raise HTTPException(status_code=404, detail="Deal not found")

    if not current_user.is_superuser:
        await ensure_any_club_capability(db, current_user, (Capability.DEAL_WRITE, Capability.FINANCE_WRITE))
        club = await clubs_service.get_club_for_user(db, current_user.id)
        if club is None or club.id != deal.buyer_club_id:
            raise HTTPException(status_code=403, detail="Only the paying club can mark this commission paid")

    try:
        commission = await service.update_commission_status(
            db, commission, new_status=CommissionStatus.PAID, allow_mark_paid=True
        )
        await audit_service.emit(
            db,
            entity_type="DEAL",
            entity_id=deal.id,
            action="AGENT_COMMISSION_PAID",
            actor_user_id=current_user.id,
            payload={"commission_id": str(commission.id), "amount": str(commission.amount)},
            description="Agent commission marked paid",
        )
        await db.commit()
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=400, detail=str(exc))
    return _commission_response(commission, deal)


# ── TRA-134: client-roster alerts ─────────────────────────────────────────────

@router.get("/me/alerts", response_model=list[ClientAlertResponse])
async def list_my_alerts(
    profile: AgentProfile = Depends(get_current_agent_profile),
    db: AsyncSession = Depends(get_db),
) -> list[ClientAlertResponse]:
    from app.valuation.service import get_latest_valuations

    rows = await alerts_service.list_alerts_for_agent(db, profile.id)
    values = await get_latest_valuations(db, list({player.id for _, player in rows}))
    return [
        ClientAlertResponse.model_validate(alert).model_copy(update={
            "player_name": player.name,
            "player_position": player.position.value if player.position else None,
            "player_photo_url": player.photo_url,
            "contract_expiry": player.contract_expiry,
            "value": values[player.id].fair_value if player.id in values else player.market_value,
        })
        for alert, player in rows
    ]


@router.post("/me/alerts/{alert_id}/read", response_model=ClientAlertResponse)
async def mark_alert_read(
    alert_id: uuid.UUID,
    profile: AgentProfile = Depends(get_current_agent_profile),
    db: AsyncSession = Depends(get_db),
) -> ClientAlertResponse:
    alert = await alerts_service.mark_alert_read(db, alert_id, profile.id)
    if alert is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    await db.commit()
    return ClientAlertResponse.model_validate(alert)


# ── Player invitations for free-agent clients (migration 0083) ───────────────
# A free agent has no club to invite him, so his mandated agent can. A client
# at a club is his club's to invite (clubs/router.py).


@router.get("/me/players/{player_id}/account", response_model=PlayerAccountStatusResponse)
async def client_account_status(
    player_id: uuid.UUID,
    profile: AgentProfile = Depends(get_current_agent_profile),
    db: AsyncSession = Depends(get_db),
):
    from app.clubs import service as clubs_service
    from app.mandates.models import Mandate, MandateStatus
    from app.players import service as players_service

    mandate = (await db.execute(
        select(Mandate.id).where(
            Mandate.agent_id == profile.id, Mandate.player_id == player_id, Mandate.status == MandateStatus.ACTIVE,
        )
    )).first()
    if mandate is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Player not found")
    invitations = await clubs_service.list_player_invitations(db, agent_id=profile.id, player_id=player_id)
    return PlayerAccountStatusResponse(
        has_account=await players_service.player_has_account(db, player_id),
        invitation=PlayerInvitationResponse.model_validate(invitations[0]) if invitations else None,
    )


@router.post("/me/player-invitations", response_model=PlayerInvitationResponse, status_code=status.HTTP_201_CREATED)
async def invite_client(
    body: PlayerInvitationCreateRequest,
    profile: AgentProfile = Depends(get_current_agent_profile),
    db: AsyncSession = Depends(get_db),
):
    """Invite a free-agent client to create his account."""
    from app.audit import service as audit_service
    from app.clubs import service as clubs_service

    try:
        inv, raw_token = await clubs_service.create_player_invitation(
            db, player_id=body.player_id, email=body.email, invited_by_user_id=profile.user_id, agent_id=profile.id,
        )
        await audit_service.emit(
            db, entity_type="PLAYER", entity_id=inv.player_id, action="PLAYER_INVITED",
            actor_user_id=profile.user_id, payload={"email": inv.email, "by": "AGENT"},
            description=f"{profile.display_name} invited his client to TransferEx",
        )
        await db.commit()
    except LookupError:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Player not found")
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    resp = PlayerInvitationResponse.model_validate(inv)
    resp.accept_url = await clubs_service.send_player_invitation(db, inv, raw_token)
    return resp


@router.post("/me/player-invitations/{invitation_id}/revoke", response_model=PlayerInvitationResponse)
async def revoke_client_invitation(
    invitation_id: uuid.UUID,
    profile: AgentProfile = Depends(get_current_agent_profile),
    db: AsyncSession = Depends(get_db),
):
    from app.clubs import service as clubs_service

    try:
        inv = await clubs_service.revoke_player_invitation(db, invitation_id=invitation_id, agent_id=profile.id)
        await db.commit()
    except LookupError:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invitation not found")
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return PlayerInvitationResponse.model_validate(inv)

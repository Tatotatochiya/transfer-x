"""B2 — Dashboard aggregate: waiting-on-you items across offers, deals, sales
and approvals in one ranked response, replacing DashboardPage.tsx's 5-query
client-side concat. Reuses each module's own service-layer read functions
(offers/deals/sales/approvals) rather than querying their models directly —
cross-module needs go through the service layer, not model internals.
"""

import uuid
from collections.abc import Iterable
from datetime import datetime

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.approvals import service as approvals_service
from app.approvals.models import ApprovalStatus
from app.auth.models import User
from app.clubs.capabilities import Capability, ensure_club_capability
from app.clubs.models import Club
from app.common.schemas import WhoseMove
from app.dashboard.schemas import DashboardItem, DashboardResponse
from app.deals import service as deals_service
from app.deals.models import Deal, DealStage, DealType
from app.offers import service as offers_service
from app.offers.models import Offer, OfferStatus

# Bounds each per-entity candidate fetch — a club's simultaneously-open offers/
# deals/sales realistically stays well under this; if it ever doesn't, the fix
# is a real "non-terminal only" query, not raising this number.
_CANDIDATE_PAGE_SIZE = 200


async def _approval_items(
    db: AsyncSession, club_id: uuid.UUID, current_user: User
) -> list[tuple[datetime, DashboardItem]]:
    # Only an approver has approvals waiting on them. A member without
    # APPROVE_ACTIONS sees their own pending requests on the approvals page
    # (and a line on the Dashboard), but those wait on someone else: counting
    # them here put them on the badge, Lite and the digest as the member's move.
    try:
        await ensure_club_capability(db, current_user, Capability.APPROVE_ACTIONS)
    except HTTPException:
        return []

    approvals = await approvals_service.list_approvals(db, club_id, status=ApprovalStatus.PENDING)
    return [
        (
            a.created_at,
            DashboardItem(
                kind="approval",
                id=a.id,
                amount=a.amount,
                reason=a.summary or "Approval pending your decision",
                link=f"/club/approvals?id={a.id}",
                deadline=a.expires_at,
            ),
        )
        for a in approvals
    ]


def _offer_reason(offer: Offer) -> str:
    return "Countered: your reply needed" if offer.status == OfferStatus.COUNTERED else "New offer to answer"


async def _offer_items(db: AsyncSession, club_id: uuid.UUID) -> list[tuple[datetime, DashboardItem]]:
    offers, _ = await offers_service.list_offers(
        db, club_id=club_id, direction="all", page=1, page_size=_CANDIDATE_PAGE_SIZE
    )
    out = []
    for o in offers:
        if offers_service.compute_offer_whose_move(o, club_id) != WhoseMove.YOUR:
            continue
        counterparty = o.to_club if o.from_club_id == club_id else o.from_club
        # An anonymous buyer stays hidden from the seller until acceptance —
        # here too: this list also feeds the digest email and the AI briefing.
        hidden = o.is_anonymous and o.from_club_id != club_id and o.status != OfferStatus.ACCEPTED
        if hidden:
            league = o.from_club.masking_league if o.from_club else None
            counterparty_name = f"A {league} club" if league else "An undisclosed club"
        else:
            counterparty_name = counterparty.name if counterparty else None
        out.append((
            o.last_action_at,
            DashboardItem(
                kind="offer",
                id=o.id,
                player_name=o.player.name if o.player else None,
                player_id=o.player_id, player_photo_url=o.player.photo_url if o.player else None,
                club_name=counterparty_name,
                amount=o.fee_amount,
                reason=_offer_reason(o),
                link=f"/offers/{o.id}",
                side="BUYING" if o.from_club_id == club_id else "SELLING",
                is_loan=o.deal_type == DealType.LOAN,
                club_hidden=hidden,
                deadline=o.expires_at,
            ),
        ))
    return out


_PAPERWORK_REASON = {
    "agreement_buyer": "Sign the transfer agreement",
    "agreement_seller": "Sign the transfer agreement",
    "medical": "Record the medical",
    "registration": "Submit the registration",
}


def _deal_reason(deal: Deal, club_id: uuid.UUID | None = None) -> str:
    """What the club has to do, for the stages where it's its move
    (deals_service.compute_deal_whose_move already returned YOUR)."""
    if deal.stage == DealStage.CONFIRMED:
        return "Complete the transfer"
    if deal.stage == DealStage.PAPERWORK:
        outstanding = deals_service.outstanding_paperwork_for(deal, club_id)
        if outstanding:
            return _PAPERWORK_REASON[outstanding[0]]
    if deal.stage == DealStage.AGENT_NEGOTIATION:
        neg = deal.agent_negotiation
        if neg is not None and getattr(neg.club_agreement, "value", neg.club_agreement) == "AGREED":
            return "Commission agreed: move on to personal terms"
        return "Agent commission to answer"
    if deal.stage == DealStage.PERSONAL_TERMS:
        pt = deal.personal_terms
        if pt is None:
            return "Propose personal terms"
        if getattr(pt.player_consent, "value", pt.player_consent) == "AGREED":
            return "Terms agreed: move on to paperwork"
        if pt.proposed_by == "PLAYER":
            return "Answer the player's personal terms"
        return "Record the player's answer on personal terms"
    return "Your move"


async def _deal_items(db: AsyncSession, club_id: uuid.UUID) -> list[tuple[datetime, DashboardItem]]:
    deals, _ = await deals_service.list_deals(db, club_id=club_id, page=1, page_size=_CANDIDATE_PAGE_SIZE)
    out = []
    holds = await deals_service.completion_holds(db, deals)
    for d in deals:
        if deals_service.compute_deal_whose_move(d, club_id, held=d.id in holds) != WhoseMove.YOUR:
            continue
        counterparty = d.seller_club if d.buyer_club_id == club_id else d.buyer_club
        out.append((
            d.updated_at,
            DashboardItem(
                kind="deal",
                id=d.id,
                player_name=d.player.name if d.player else None,
                player_id=d.player_id, player_photo_url=d.player.photo_url if d.player else None,
                club_name=counterparty.name if counterparty else None,
                amount=d.agreed_fee,
                reason=_deal_reason(d, club_id),
                link=f"/deals/{d.id}",
                side="BUYING" if d.buyer_club_id == club_id else "SELLING",
                is_loan=d.deal_type == DealType.LOAN,
                deadline=d.expires_at,
            ),
        ))
    return out


async def _enquiry_items(db: AsyncSession, club_id: uuid.UUID) -> list[tuple[datetime, DashboardItem]]:
    """Open enquiries where the other club wrote last — someone is waiting for
    an answer from this club."""
    from app.enquiries import service as enquiries_service

    out = []
    for e in await enquiries_service.list_enquiries(db, club_id):
        if enquiries_service.whose_move(e, club_id) != WhoseMove.YOUR:
            continue
        resp = enquiries_service.to_response(e, club_id, with_messages=False)
        other = resp.asking_club if resp.role == "owning" else resp.owning_club
        out.append((
            e.updated_at,
            DashboardItem(
                kind="enquiry",
                id=e.id,
                player_name=resp.player_name,
                player_id=e.player_id, player_photo_url=e.player.photo_url if e.player else None,
                club_name=other.name,
                reason=(("They replied about your player" if resp.role == "owning" else "Asking if you want him") if e.started_by_owner
                        else "Enquiry to answer" if resp.role == "owning" else "They replied to your enquiry"),
                link=f"/enquiries/{e.id}",
                side="SELLING" if resp.role == "owning" else "BUYING",
            ),
        ))
    return out


def rows_waiting(items: Iterable[tuple[str, str | None, uuid.UUID | None]]) -> int:
    """How many things there are to do, from each item's (kind, side, player):
    several offers for one of the club's own players are one decision. The
    same rule as the Dashboard's rows (`groupWaiting` in the frontend); the
    app icon and the Transfers page count with it, so all of them agree."""
    grouped = set()
    count = 0
    for kind, side, player_id in items:
        if kind == "offer" and side == "SELLING" and player_id is not None:
            grouped.add(player_id)
        else:
            count += 1
    return count + len(grouped)


async def get_dashboard(db: AsyncSession, *, club: Club, current_user: User) -> DashboardResponse:
    approval_pairs = await _approval_items(db, club.id, current_user)
    offer_pairs = await _offer_items(db, club.id)
    deal_pairs = await _deal_items(db, club.id)
    enquiry_pairs = await _enquiry_items(db, club.id)

    # Priority order: approvals and confirmed deals block the single most
    # concrete next step; offers are still mid-negotiation. Within a kind,
    # oldest-waiting first.
    waiting_on_you = (
        [item for _, item in sorted(approval_pairs, key=lambda p: p[0])]
        + [item for _, item in sorted(deal_pairs, key=lambda p: p[0])]
        + [item for _, item in sorted(offer_pairs, key=lambda p: p[0])]
        + [item for _, item in sorted(enquiry_pairs, key=lambda p: p[0])]
    )
    return DashboardResponse(waiting_on_you=waiting_on_you)

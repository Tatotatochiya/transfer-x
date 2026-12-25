"""TRA-134 — client-roster alert generation (contract expiry, valuation change, club interest)."""

import uuid
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.mandates.models import AlertSeverity, AlertType, ClientAlert, Mandate, MandateStatus

_DEDUP_WINDOW_DAYS = 30
# A valuation change is news for this long on the agent's home.
_VALUATION_NEWS_DAYS = 90
# More clients than this in one scan share a single notification.
_MAX_SEPARATE_CONTRACT_NOTICES = 3


# ── Reads ─────────────────────────────────────────────────────────────────────


async def list_alerts_for_agent(db: AsyncSession, agent_id: uuid.UUID) -> list[tuple[ClientAlert, object]]:
    """The agent's home: (alert, player), only what still holds (review R-16).

    Each active client's newest alert of each kind. The scan repeats a contract
    alert every month, so the plain list was the same clients many times over,
    and its cap could drop the most pressing one. A contract alert goes once he
    has renewed, or the agent has narrowed or turned off that client's alerts.
    Contracts first, soonest end first, then the newest valuation changes.
    Club interest is left out: it names a club that scouted him in confidence."""
    from app.players.models import Player

    newest = select(
        ClientAlert.id,
        func.row_number().over(
            partition_by=(ClientAlert.mandate_id, ClientAlert.alert_type), order_by=ClientAlert.created_at.desc(),
        ).label("rn"),
    ).where(ClientAlert.agent_id == agent_id).subquery()
    rows = (await db.execute(
        select(ClientAlert, Mandate, Player)
        .join(newest, newest.c.id == ClientAlert.id)
        .join(Mandate, Mandate.id == ClientAlert.mandate_id)
        .join(Player, Player.id == ClientAlert.player_id)
        .where(newest.c.rn == 1, Mandate.status == MandateStatus.ACTIVE)
        .order_by(ClientAlert.created_at.desc())
    )).all()

    since = date.today() - timedelta(days=_VALUATION_NEWS_DAYS)
    contracts, changes = [], []
    for alert, mandate, player in rows:
        if alert.alert_type == AlertType.CONTRACT_EXPIRY:
            if _contract_months_left(mandate, player) is not None:
                contracts.append((alert, player))
        elif (alert.alert_type == AlertType.VALUATION_CHANGE and mandate.alert_valuation_change_enabled
              and alert.created_at.date() >= since):
            changes.append((alert, player))
    contracts.sort(key=lambda row: row[1].contract_expiry)
    return contracts + changes


async def list_alerts_for_mandate(db: AsyncSession, mandate_id: uuid.UUID) -> list[ClientAlert]:
    result = await db.execute(
        select(ClientAlert).where(ClientAlert.mandate_id == mandate_id).order_by(ClientAlert.created_at.desc())
    )
    return list(result.scalars())


async def mark_alert_read(db: AsyncSession, alert_id: uuid.UUID, agent_id: uuid.UUID) -> ClientAlert | None:
    result = await db.execute(select(ClientAlert).where(ClientAlert.id == alert_id, ClientAlert.agent_id == agent_id))
    alert = result.scalar_one_or_none()
    if alert is not None:
        alert.is_read = True
        await db.flush()
    return alert


# ── Alert creation ────────────────────────────────────────────────────────────


async def _create_alert(
    db: AsyncSession, mandate: Mandate, *, alert_type: AlertType, severity: AlertSeverity, message: str, context: dict,
    notify: bool = True,
) -> ClientAlert:
    alert = ClientAlert(
        mandate_id=mandate.id,
        agent_id=mandate.agent_id,
        player_id=mandate.player_id,
        alert_type=alert_type,
        severity=severity,
        message=message,
        context=context,
    )
    db.add(alert)
    await db.flush()
    if notify:
        await _notify_agent(db, alert.agent_id, message, f"/agent/clients/{mandate.id}", player_id=mandate.player_id)
    return alert


async def _notify_agent(
    db: AsyncSession, agent_id: uuid.UUID, message: str, link: str, player_id: uuid.UUID | None = None
) -> None:
    from app.auth.models import AgentProfile
    from app.notifications import service as notif_service
    from app.notifications.models import NotificationType

    agent = await db.get(AgentProfile, agent_id)
    if agent is not None:
        await notif_service.create_notification(
            db, recipient_user_id=agent.user_id, type=NotificationType.CLIENT_ALERT,
            message=message, link=link, related_player_id=player_id,
        )


async def _notify_contracts(db: AsyncSession, agent_id: uuid.UUID, alerts: list[ClientAlert]) -> None:
    """One notification each for a few clients, one between them for many: a
    roster of 100 otherwise got 100 notifications, emails and pushes at once."""
    if len(alerts) <= _MAX_SEPARATE_CONTRACT_NOTICES:
        for a in alerts:
            await _notify_agent(db, agent_id, a.message, f"/agent/clients/{a.mandate_id}", player_id=a.player_id)
        return
    soon = sum(1 for a in alerts if a.context["months_remaining"] <= 3)
    message = f"{len(alerts)} of your clients' contracts are running down"
    if soon:
        message += f". {soon} {'ends' if soon == 1 else 'end'} within 3 months"
    await _notify_agent(db, agent_id, message + ".", "/agent/dashboard")


async def _has_recent_alert(db: AsyncSession, mandate_id: uuid.UUID, alert_type: AlertType, since: datetime) -> bool:
    result = await db.execute(
        select(ClientAlert.id)
        .where(
            ClientAlert.mandate_id == mandate_id,
            ClientAlert.alert_type == alert_type,
            ClientAlert.created_at >= since,
        )
        .limit(1)
    )
    return result.scalar_one_or_none() is not None


def _contract_months_left(mandate: Mandate, player) -> float | None:
    """Months left on his contract when the agent wants to hear about it: the
    alert is on, he has a contract, and it ends within the agent's window."""
    if not mandate.alert_contract_expiry_enabled or player.contract_expiry is None:
        return None
    days = (player.contract_expiry - date.today()).days
    months = days / 30.44
    return months if days >= 0 and months <= mandate.alert_contract_expiry_months else None


async def _check_contract_expiry(db: AsyncSession, mandate: Mandate, player) -> ClientAlert | None:
    """The alert, without its notification: check_and_create_alerts sends those together."""
    months_remaining = _contract_months_left(mandate, player)
    if months_remaining is None:
        return None

    since = datetime.now(timezone.utc) - timedelta(days=_DEDUP_WINDOW_DAYS)
    if await _has_recent_alert(db, mandate.id, AlertType.CONTRACT_EXPIRY, since):
        return None

    severity = AlertSeverity.RED if months_remaining < 6 else AlertSeverity.AMBER
    end = player.contract_expiry
    return await _create_alert(
        db, mandate,
        alert_type=AlertType.CONTRACT_EXPIRY,
        severity=severity,
        message=f"{player.name}'s contract ends on {end.day} {end:%b %Y}",
        context={"months_remaining": round(months_remaining, 1), "contract_expiry": end.isoformat()},
        notify=False,
    )


async def _check_valuation_change(db: AsyncSession, mandate: Mandate, player) -> bool:
    if not mandate.alert_valuation_change_enabled or player.market_value is None:
        return False

    if mandate.last_seen_market_value is None:
        # First time we've seen a valuation for this client — set the baseline, no alert yet.
        mandate.last_seen_market_value = player.market_value
        await db.flush()
        return False

    baseline = mandate.last_seen_market_value
    if baseline == 0:
        return False

    pct_change = (player.market_value - baseline) / baseline
    threshold = mandate.alert_valuation_change_pct
    if abs(pct_change) < threshold:
        return False

    if pct_change <= -2 * threshold:
        severity = AlertSeverity.RED
    elif pct_change < 0:
        severity = AlertSeverity.AMBER
    else:
        severity = AlertSeverity.GREEN

    direction = "risen" if pct_change > 0 else "dropped"
    await _create_alert(
        db, mandate,
        alert_type=AlertType.VALUATION_CHANGE,
        severity=severity,
        message=f"{player.name}'s valuation has {direction} {abs(pct_change) * 100:.0f}% since last check",
        context={
            "previous_value": str(baseline),
            "current_value": str(player.market_value),
            "pct_change": round(float(pct_change) * 100, 1),
        },
    )
    mandate.last_seen_market_value = player.market_value
    await db.flush()
    return True


async def _check_club_interest(db: AsyncSession, mandate: Mandate, player) -> int:
    """Private club shortlists and scouting interest are strictly confidential
    to the scouting club and must never be disclosed to agents (especially by
    club name). Keep this hook as a no-op until an explicit, club-consented
    interest signal exists."""
    return 0


async def check_and_create_alerts(db: AsyncSession) -> int:
    """Background job entrypoint — scans all active mandates, returns count of alerts created."""
    from app.players.models import Player

    result = await db.execute(
        select(Mandate, Player).join(Player, Player.id == Mandate.player_id).where(Mandate.status == MandateStatus.ACTIVE)
    )
    rows = result.all()

    total = 0
    contracts: dict[uuid.UUID, list[ClientAlert]] = {}
    for mandate, player in rows:
        if (alert := await _check_contract_expiry(db, mandate, player)) is not None:
            contracts.setdefault(mandate.agent_id, []).append(alert)
            total += 1
        if await _check_valuation_change(db, mandate, player):
            total += 1
        total += await _check_club_interest(db, mandate, player)
    for agent_id, alerts in contracts.items():
        await _notify_contracts(db, agent_id, alerts)
    return total

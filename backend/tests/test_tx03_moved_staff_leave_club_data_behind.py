"""TX-03: staff can be removed from one club and join another (P2.2) on the
same account. What the old club sent them, kept on their user rather than
the club, mustn't follow them: removal clears their notifications, push
devices and deliveries, unused email decisions, Lite actions waiting to be
sent and Lite's resume link. Their own settings stay."""
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.notifications.models import NotificationType
from tests.conftest import _auth_headers, _register
from tests.test_p2_2_roles_governance import _token_from

pytestmark = pytest.mark.asyncio


async def _join(client, club, email, password, role="SCOUT") -> dict:
    inv = await client.post("/clubs/me/staff/invitations", json={"email": email, "role": role},
                            headers=_auth_headers(club))
    assert inv.status_code == 201, inv.text
    r = await client.post(f"/auth/invitations/{_token_from(inv.json()['accept_url'])}/accept",
                          json={"password": password})
    assert r.status_code in (200, 201), r.text
    return r.json()


async def test_a_rival_club_never_sees_what_the_old_club_sent_them(client: AsyncClient, db):
    from app.auth.models import User
    from app.lite.models import ActionToken, HeldAction, HeldActionStatus, UserPreference
    from app.notifications import service as notif_service
    from app.notifications.models import (
        Notification, NotificationPreference, PushDelivery, PushDeliveryStatus, PushPlatform, PushSubscription,
    )

    old = await _register(client, "tx03_old@test.com", club_name="Old Club FC")
    rival = await _register(client, "tx03_rival@test.com", club_name="Rival Club FC")
    alex = await _join(client, old, "alex.tx03@test.com", "password123")
    me = (await db.execute(select(User).where(User.email == "alex.tx03@test.com"))).scalar_one()
    me_id = me.id
    old_club = (await client.get("/clubs/me", headers=_auth_headers(old))).json()["id"]

    # What working at the old club left on Alex's account.
    note = await notif_service.create_notification(
        db, recipient_user_id=me.id, type=NotificationType.OFFER_RECEIVED,
        message="Rival bid £30m for your striker", link="/offers/secret")
    db.add(PushDelivery(user_id=me.id, type=NotificationType.OFFER_RECEIVED, group_key="offer:secret", status=PushDeliveryStatus.SENT,
                        notification_id=getattr(note, "id", None)))
    db.add(PushSubscription(user_id=me.id, endpoint="https://push.example/alex", p256dh="p", auth="a",
                            platform=PushPlatform.ANDROID))
    now = datetime.now(timezone.utc)
    db.add(ActionToken(token_hash="x" * 64, user_id=me.id, subject_kind="offer", subject_id=uuid.uuid4(),
                       allowed_actions=["accept"], expires_at=now + timedelta(hours=24)))
    db.add(HeldAction(user_id=me.id, club_id=uuid.UUID(old_club), kind="accept", payload_json={"offer_id": "x"},
                      execute_at=now + timedelta(seconds=10)))
    db.add(UserPreference(user_id=me.id, lite_resume_json={"title": "Striker sale", "href": "/offers/secret"},
                          timezone="Europe/London"))
    db.add(NotificationPreference(user_id=me.id, type=NotificationType.DAILY_DIGEST, enabled=False))
    await db.commit()
    assert (await client.get("/notifications", headers=_auth_headers(alex))).json()["total"] == 1

    staff_id = (await client.get("/clubs/me/staff", headers=_auth_headers(old))).json()["staff"][0]["id"]
    assert (await client.delete(f"/clubs/me/staff/{staff_id}", headers=_auth_headers(old))).status_code == 204
    alex_at_rival = await _join(client, rival, "alex.tx03@test.com", "newpassword123")

    assert (await client.get("/notifications", headers=_auth_headers(alex_at_rival))).json()["total"] == 0
    db.expire_all()

    async def rows(model, *where):
        return (await db.execute(select(model).where(*where))).scalars().all()

    assert await rows(Notification, Notification.recipient_user_id == me_id) == []
    assert await rows(PushDelivery, PushDelivery.user_id == me_id) == []
    assert await rows(PushSubscription, PushSubscription.user_id == me_id) == []
    assert await rows(ActionToken, ActionToken.user_id == me_id) == []
    [held] = await rows(HeldAction, HeldAction.user_id == me_id)
    assert held.status == HeldActionStatus.CANCELLED
    [prefs] = await rows(UserPreference, UserPreference.user_id == me_id)
    assert prefs.lite_resume_json is None and prefs.timezone == "Europe/London"  # their settings stay
    assert len(await rows(NotificationPreference, NotificationPreference.user_id == me_id)) == 1

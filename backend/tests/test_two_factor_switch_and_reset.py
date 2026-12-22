"""Two-factor: the production switch, and the staff reset.

- With TWO_FACTOR_REQUIRED_FOR_APPROVERS off (the default), no one is asked
  for two-factor or held at set-up, but anyone can still turn it on.
- Staff can reset someone's two-factor (lost phone and recovery codes): with a
  reason, audited, signing them out everywhere, never their own.
"""

from datetime import datetime, timedelta, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.config import settings
from tests.conftest import _auth_headers, _register
from tests.test_stage4_production_basics import _login, _turn_on_two_factor, _user

pytestmark = pytest.mark.asyncio


async def _staff(client, db, email):
    tokens = await _register(client, email)
    u = await _user(db, email)
    u.is_superuser = True
    await db.commit()
    return tokens


async def test_with_the_switch_off_no_one_is_asked_or_held(client: AsyncClient, db):
    assert settings.two_factor_required_for_approvers is False
    owner = await _register(client, "tfs_owner@test.com", club_name="TFS Owners")
    me = (await client.get("/auth/me", headers=_auth_headers(owner))).json()
    assert me["two_factor_needed"] is False and me["two_factor_required"] is False
    u = await _user(db, "tfs_owner@test.com")
    assert u.two_factor_prompted_at is None  # no clock started

    # Even a clock started earlier (before the switch) doesn't hold them.
    u.two_factor_prompted_at = datetime.now(timezone.utc) - timedelta(days=30)
    await db.commit()
    assert (await client.get("/clubs/me", headers=_auth_headers(owner))).status_code == 200

    # It's still there for anyone who wants it, and they can turn it off again.
    secret, _ = await _turn_on_two_factor(client, owner)
    from app.auth import two_factor
    import time

    code = two_factor.code_at(secret, int(time.time() // 30) + 1)
    r = await client.post("/auth/2fa/disable", json={"password": "password123", "code": code},
                          headers=_auth_headers(owner))
    assert r.status_code == 204, r.text


async def test_staff_reset_someones_two_factor(client: AsyncClient, db):
    from app.admin.audit import ADMIN_PREFIX
    from app.audit.models import AuditEvent

    staff = await _staff(client, db, "tfs_staff@test.com")
    owner = await _register(client, "tfs_lost@test.com", club_name="TFS Lost Phone")
    owner_id = (await _user(db, "tfs_lost@test.com")).id
    url = f"/admin/users/{owner_id}/two-factor/reset"

    # Nothing to reset yet.
    r = await client.post(url, json={"reason": "Lost their phone"}, headers=_auth_headers(staff))
    assert r.status_code == 400

    await _turn_on_two_factor(client, owner)
    listed = (await client.get("/admin/users", params={"search": "tfs_lost"}, headers=_auth_headers(staff))).json()
    assert listed["items"][0]["two_factor_enabled"] is True

    # A reason is required, and the owner can't do it, nor staff to themselves.
    assert (await client.post(url, json={}, headers=_auth_headers(staff))).status_code == 422
    assert (await client.post(url, json={"reason": "Lost their phone"}, headers=_auth_headers(owner))).status_code == 403
    staff_id = (await _user(db, "tfs_staff@test.com")).id
    r = await client.post(f"/admin/users/{staff_id}/two-factor/reset", json={"reason": "Lost my phone"},
                          headers=_auth_headers(staff))
    assert r.status_code == 403 and "another member" in r.json()["detail"]

    r = await client.post(url, json={"reason": "Lost their phone, checked by video call"}, headers=_auth_headers(staff))
    assert r.status_code == 200, r.text
    assert r.json()["two_factor_enabled"] is False

    u = await _user(db, "tfs_lost@test.com")
    assert u.totp_secret_enc is None and u.totp_recovery_hashes is None and u.totp_enabled_at is None
    # Signed out everywhere: the old session no longer works.
    assert (await client.get("/auth/me", headers=_auth_headers(owner))).status_code == 401
    # They sign in with the password alone, no code asked.
    r = await _login(client, "tfs_lost@test.com")
    assert r.status_code == 200 and "access_token" in r.json()

    log = (await db.execute(select(AuditEvent).where(
        AuditEvent.action == ADMIN_PREFIX + "user.two_factor_reset", AuditEvent.entity_id == owner_id))).scalar_one()
    assert log.payload_json["reason"] == "Lost their phone, checked by video call"


async def test_after_a_reset_the_grace_period_starts_again(client: AsyncClient, db, monkeypatch):
    monkeypatch.setattr(settings, "two_factor_required_for_approvers", True)
    staff = await _staff(client, db, "tfs_staff2@test.com")
    owner = await _register(client, "tfs_again@test.com", club_name="TFS Again")
    await _turn_on_two_factor(client, owner)
    u = await _user(db, "tfs_again@test.com")
    # Asked long ago: without a fresh start they'd be held the moment they sign in.
    u.two_factor_prompted_at = datetime.now(timezone.utc) - timedelta(days=60)
    await db.commit()

    r = await client.post(f"/admin/users/{u.id}/two-factor/reset", json={"reason": "Lost their phone"},
                          headers=_auth_headers(staff))
    assert r.status_code == 200, r.text
    tokens = (await _login(client, "tfs_again@test.com")).json()
    me = (await client.get("/auth/me", headers=_auth_headers(tokens))).json()
    assert me["two_factor_needed"] is True and me["two_factor_required"] is False
    assert me["two_factor_required_from"] is not None
    assert (await client.get("/clubs/me", headers=_auth_headers(tokens))).status_code == 200
